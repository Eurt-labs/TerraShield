"""Tests for ML dataset catalog/loader, spatial leakage checks, adapters, training, calibration, and benchmark."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from pyproj import CRS
from rasterio.transform import from_origin

from ml.datasets.catalog import get_dataset, list_researched_datasets
from ml.datasets.loader import (
    CANONICAL_BAND_ORDER,
    PREPROCESSING_CONTRACT,
    ChipSample,
    fit_channel_normalization,
    load_chip_manifest,
    load_synthetic_benchmark_pairs,
)
from ml.evaluate.metrics import (
    calibrate_threshold_on_val,
    compute_expected_calibration_error,
)
from ml.evaluate.run_benchmark import run_synthetic_verification
from ml.infer.base import (
    ForestBaselineAdapter,
    load_verified_checkpoint_manifest,
)
from ml.infer.linear_baseline import NumpyLogisticMineAdapter
from ml.infer.mine_unet import (
    TORCH_AVAILABLE,
    build_compact_unet_6band,
    sliding_window_blend_2d,
)
from ml.infer.pipeline import InferencePipeline
from ml.splits.spatial import SiteRecord, save_split_manifest, verify_no_spatial_leakage
from ml.train.losses import numpy_masked_bce_loss, numpy_masked_dice_loss
from ml.train.train_linear_baseline import train_numpy_logistic

ROOT = Path(__file__).resolve().parents[1]
DEMO_MANIFEST = ROOT / "data" / "demo" / "manifest.json"


def test_researched_dataset_catalog_never_conflates_footprints_with_leases():
    ds_list = list_researched_datasets()
    assert len(ds_list) >= 8
    for ds in ds_list:
        assert ds["is_legal_boundary"] is False
        assert ds["downloaded"] is False
    dw = get_dataset("DYNAMIC-WORLD-V1")
    assert dw is not None and dw.suitable_as_independent_holdout is False
    jas = get_dataset("JASANSKY-2024")
    assert jas is not None and jas.suitable_as_independent_holdout is True


def test_spatial_leakage_verifier_and_deterministic_manifest(tmp_path: Path):
    good = {
        "train": [SiteRecord("s1", "r1", "b1", "Brazil", (0.0, 0.0, 1.0, 1.0))],
        "val": [SiteRecord("s2", "r2", "b2", "Chile", (2.0, 2.0, 3.0, 3.0))],
        "india_holdout": [SiteRecord("s3", "in1", "b3", "India", (82.0, 24.0, 83.0, 25.0))],
    }
    m1 = save_split_manifest(good, tmp_path / "split1.json", seed="s1")
    m2 = save_split_manifest(good, tmp_path / "split2.json", seed="s1")
    assert m1["split_sha256"] == m2["split_sha256"]

    # Shared block_key must fail
    with pytest.raises(ValueError, match="Spatial block leakage"):
        verify_no_spatial_leakage({
            "train": [SiteRecord("s1", "r1", "b1")],
            "test": [SiteRecord("s2", "r1", "b1")],
        })
    # Shared site_id must fail
    with pytest.raises(ValueError, match="Site ID leakage"):
        verify_no_spatial_leakage({
            "train": [SiteRecord("s1", "r1", "b1")],
            "test": [SiteRecord("s1", "r2", "b2")],
        })
    # Overlapping bbox must fail
    with pytest.raises(ValueError, match="Bounding-box overlap"):
        verify_no_spatial_leakage({
            "train": [SiteRecord("s1", "r1", "b1", bbox=(0.0, 0.0, 2.0, 2.0))],
            "test": [SiteRecord("s2", "r2", "b2", bbox=(1.0, 1.0, 3.0, 3.0))],
        })


def test_train_only_normalization_and_checkpoint_manifest_verification(tmp_path: Path):
    s_tr = ChipSample(
        sample_id="tr1", site_id="s1", block_key="b1", country="Brazil",
        stack=np.full((6, 4, 4), 0.2, dtype=np.float32),
        label_mask=np.zeros((4, 4), dtype=bool),
        valid_mask=np.ones((4, 4), dtype=bool),
        data_origin="synthetic_demo", pixel_area_m2=400.0,
    )
    stats = fit_channel_normalization([s_tr])
    assert stats["bands"] == list(CANONICAL_BAND_ORDER)
    assert stats["mean"][0] == pytest.approx(0.2)

    ckpt = tmp_path / "dummy.npz"
    ckpt.write_bytes(b"abc123")
    import hashlib

    sha = hashlib.sha256(b"abc123").hexdigest()
    m_path = tmp_path / "manifest.json"
    m_path.write_text(json.dumps({
        "model_id": "test-m",
        "version": "v1",
        "input_bands": list(CANONICAL_BAND_ORDER),
        "preprocessing_contract": PREPROCESSING_CONTRACT,
        "checkpoint_sha256": sha,
    }))
    assert load_verified_checkpoint_manifest(m_path, ckpt)["model_id"] == "test-m"

    # Tampered checkpoint must fail verification
    ckpt.write_bytes(b"TAMPERED")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_verified_checkpoint_manifest(m_path, ckpt)


def test_linear_baseline_training_reload_and_safe_chip_manifest(tmp_path: Path):
    # Create deterministic 12-block synthetic chip dataset on disk (no pickle)
    rng = np.random.default_rng(7)
    entries = []
    for i in range(12):
        # Vegetation = low B04, high B08; Exposed soil = high B04/B11/B12, low B08
        stack = np.zeros((6, 8, 8), dtype=np.float32)
        for ch, val in enumerate((0.05, 0.08, 0.06, 0.42, 0.18, 0.12)):
            stack[ch] = val
        label = np.zeros((8, 8), dtype=bool)
        # Positive patch in top-left 4x4
        for ch, val in enumerate((0.12, 0.15, 0.22, 0.17, 0.30, 0.28)):
            stack[ch, :4, :4] = val
        label[:4, :4] = True
        stack += rng.normal(0.0, 0.005, size=stack.shape).astype(np.float32)
        valid = np.ones((8, 8), dtype=bool)
        npz_name = f"chip_{i}.npz"
        np.savez_compressed(tmp_path / npz_name, stack=stack, label_mask=label, valid_mask=valid)
        entries.append({
            "sample_id": f"c{i}", "site_id": f"site_{i}", "block_key": f"blk_{i}",
            "country": "India" if i == 11 else "Brazil",
            "npz_path": npz_name,
        })

    cm_path = tmp_path / "chips.json"
    cm_path.write_text(json.dumps({
        "dataset_id": "SYNTH-UNIT-TEST",
        "license": "synthetic unit test",
        "data_origin": "synthetic_demo",
        "preprocessing_contract": PREPROCESSING_CONTRACT,
        "samples": entries,
    }))
    samples, meta = load_chip_manifest(cm_path)
    assert len(samples) == 12

    out = train_numpy_logistic(samples, tmp_path / "out", dataset_meta=meta, seed=42, epochs=120)
    assert out["manifest"]["india_holdout_evaluated"] is False
    assert out["manifest"]["calibrated"] is False
    assert out["manifest"]["split_counts"]["india_holdout"] == 1

    adapter = NumpyLogisticMineAdapter.from_checkpoint(
        Path(out["manifest_path"]), Path(out["weights_path"])
    )
    # Feed veg before -> bare soil after
    veg = {b: np.full((6, 6), v, dtype=np.float32) for b, v in zip(CANONICAL_BAND_ORDER, [0.05, 0.08, 0.06, 0.42, 0.18, 0.12], strict=True)}
    bare = {b: np.full((6, 6), v, dtype=np.float32) for b, v in zip(CANONICAL_BAND_ORDER, [0.12, 0.15, 0.22, 0.17, 0.30, 0.28], strict=True)}
    pred = adapter.predict(veg, np.ones((6, 6), dtype=bool), bare, np.ones((6, 6), dtype=bool))
    assert pred.is_trained_model is True
    assert pred.calibrated is False
    assert bool(pred.mask.all()) is True


def test_unet_sliding_window_blend_and_torch_guard():
    stack = np.ones((6, 300, 290), dtype=np.float32)
    out = sliding_window_blend_2d(stack, lambda p: np.full((p.shape[1], p.shape[2]), 0.42, dtype=np.float32), chip_size=128, overlap=32)
    assert out.shape == (300, 290)
    assert np.allclose(out, 0.42, atol=1e-4)

    if not TORCH_AVAILABLE:
        with pytest.raises(RuntimeError, match="PyTorch is not installed"):
            build_compact_unet_6band()


def test_inference_pipeline_calibration_losses_and_benchmark():
    pairs = load_synthetic_benchmark_pairs(DEMO_MANIFEST)
    assert len(pairs) == 3

    pipe = InferencePipeline(min_valid_coverage=0.50, min_component_pixels=4)
    crs = CRS.from_epsg(32644)
    tf = from_origin(650000, 2660400, 20, 20)

    toy = next(p for p in pairs if p.pair_id == "toy-grid-demo")
    res_mine = pipe.run_mine_screening(
        before_bands=toy.before_bands, before_valid=toy.before_valid,
        after_bands=toy.after_bands, after_valid=toy.after_valid,
        transform=tf, crs=crs, data_origin="synthetic_demo",
    )
    assert res_mine.insufficient_coverage is False
    assert res_mine.vectorized is not None and res_mine.vectorized.area_ha == pytest.approx(0.16)
    meta = res_mine.to_metadata_dict()
    assert meta["is_trained_model"] is False and meta["calibrated"] is False

    # Coverage < 50% must return insufficient_coverage=True
    low_valid = np.zeros_like(toy.after_valid)
    low_valid[:2, :2] = True
    res_low = pipe.run_mine_screening(
        before_bands=toy.before_bands, before_valid=toy.before_valid,
        after_bands=toy.after_bands, after_valid=low_valid,
        transform=tf, crs=crs, data_origin="synthetic_demo",
    )
    assert res_low.insufficient_coverage is True and res_low.vectorized is None

    # Forest adapter persistence check
    forest = next(p for p in pairs if p.pair_id == "synth-forest-persistence-demo")
    f_res = ForestBaselineAdapter({}).predict(
        forest.before_bands, forest.before_valid,
        forest.after_bands, forest.after_valid,
        prior_forest_mask=forest.prior_forest_mask,
        followup_epochs=[(forest.followup_bands, forest.followup_valid)],
    )
    assert f_res.persistence["status"] == "persistent_disturbance"
    assert f_res.persistence["persistent_pixel_count"] == 9
    assert f_res.persistence["transient_pixel_count"] == 4

    # Losses & ECE calibration helpers
    probs = np.array([0.9, 0.8, 0.2, 0.1], dtype=np.float32)
    ref = np.array([True, True, False, False])
    vm = np.ones(4, dtype=bool)
    assert numpy_masked_bce_loss(probs, ref, vm) < 0.25
    assert numpy_masked_dice_loss(probs, ref, vm) < 0.25
    ece = compute_expected_calibration_error(probs, ref, vm, n_bins=5)
    assert ece["evaluated"] is True and ece["ece"] < 0.20
    cal = calibrate_threshold_on_val(probs, ref, vm, metric="f1")
    assert cal["validation_score"] == pytest.approx(1.0)

    # Full synthetic benchmark MUST explicitly disclose real_world_accuracy_evaluated=False
    bench = run_synthetic_verification()
    assert bench["evaluation_kind"] == "synthetic_code_verification_only"
    assert bench["real_world_accuracy_evaluated"] is False
    assert bench["india_holdout"]["evaluated"] is False
