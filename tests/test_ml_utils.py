"""Tests for ML evaluation metrics, spatial-block splits, and baseline adapter metadata."""

from __future__ import annotations

import numpy as np
import pytest

from ml.evaluate.metrics import compute_binary_segmentation_metrics, not_evaluated_metrics
from ml.infer.base import SpectralBaselineAdapter
from ml.splits.spatial import SiteRecord, assign_spatial_splits


def test_binary_metrics_and_empty_masks():
    pred = np.array([[True, True], [False, False]])
    ref = np.array([[True, False], [True, False]])
    valid = np.ones((2, 2), dtype=bool)
    m = compute_binary_segmentation_metrics(pred, ref, valid, pixel_area_m2=400.0)
    assert m["tp"] == 1 and m["fp"] == 1 and m["fn"] == 1 and m["tn"] == 1
    assert m["precision"] == pytest.approx(0.5)
    assert m["recall"] == pytest.approx(0.5)
    assert m["f1"] == pytest.approx(0.5)
    assert m["iou"] == pytest.approx(1 / 3, abs=1e-3)
    assert m["area_error_ha"] == pytest.approx(0.0)

    empty = np.zeros((2, 2), dtype=bool)
    me = compute_binary_segmentation_metrics(empty, empty, valid, pixel_area_m2=400.0)
    assert me["iou"] == pytest.approx(1.0)
    assert me["dice"] == pytest.approx(1.0)

    ne = not_evaluated_metrics("No Indian holdout labels")
    assert ne["evaluated"] is False and ne["f1"] is None


def test_spatial_splits_prevent_block_leakage_and_isolate_india_holdout():
    records = [
        SiteRecord(site_id="s1", region="r1", block_key="b1", country="Brazil"),
        SiteRecord(site_id="s2", region="r1", block_key="b1", country="Brazil"),
        SiteRecord(site_id="s3", region="r2", block_key="b2", country="Australia"),
        SiteRecord(site_id="s4", region="in1", block_key="b3", country="India"),
    ]
    splits = assign_spatial_splits(records, holdout_countries={"India"})
    assert [r.site_id for r in splits["india_holdout"]] == ["s4"]
    b1_splits = {
        name for name, items in splits.items() if any(r.block_key == "b1" for r in items)
    }
    assert len(b1_splits) == 1


def test_spectral_baseline_adapter_is_truthfully_untrained():
    adapter = SpectralBaselineAdapter({}, version="baseline-v1")
    bands_b = {k: np.full((2, 2), v, dtype=np.float32) for k, v in {
        "B02": 0.05, "B03": 0.08, "B04": 0.06, "B08": 0.42, "B11": 0.18, "B12": 0.12
    }.items()}
    bands_a = {k: np.full((2, 2), v, dtype=np.float32) for k, v in {
        "B02": 0.12, "B03": 0.15, "B04": 0.22, "B08": 0.17, "B11": 0.30, "B12": 0.28
    }.items()}
    out = adapter.predict(bands_b, np.ones((2, 2), dtype=bool), bands_a, np.ones((2, 2), dtype=bool))
    assert out.is_trained_model is False
    assert out.calibrated is False
    assert out.probability is None
    assert bool(out.mask.all()) is True
