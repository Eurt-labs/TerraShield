"""Reproducible pure-NumPy linear baseline trainer (zero pickle, zero extra deps).

Splits by spatial block BEFORE fitting normalization or model weights, calibrates
threshold strictly on validation split, writes SHA-256 checksummed .npz + manifest JSON,
and never reports test/India-holdout metrics as part of training.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from ml.datasets.loader import (
    CANONICAL_BAND_ORDER,
    PREPROCESSING_CONTRACT,
    ChipSample,
    chips_to_site_records,
    fit_channel_normalization,
    load_chip_manifest,
)
from ml.evaluate.metrics import calibrate_threshold_on_val
from ml.infer.linear_baseline import _sigmoid, extract_pixel_features, save_linear_manifest
from ml.splits.spatial import assign_spatial_splits, verify_no_spatial_leakage


def _samples_to_matrix(
    samples: list[ChipSample], norm_stats: dict[str, list[float]]
) -> tuple[np.ndarray, np.ndarray]:
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    for s in samples:
        bands = {b: s.stack[i] for i, b in enumerate(CANONICAL_BAND_ORDER)}
        feats, ok = extract_pixel_features(bands, s.valid_mask, norm_stats)
        if not np.any(ok):
            continue
        xs.append(feats[:, ok].T.astype(np.float64))
        ys.append(s.label_mask[ok].astype(np.float64))
    if not xs:
        raise ValueError("No valid labeled pixels found in split.")
    return np.concatenate(xs, axis=0), np.concatenate(ys, axis=0)


def train_numpy_logistic(
    samples: list[ChipSample],
    output_dir: Path,
    *,
    dataset_meta: dict[str, Any],
    seed: int = 42,
    epochs: int = 200,
    lr: float = 0.25,
    l2: float = 1e-3,
    holdout_countries: set[str] | None = None,
) -> dict[str, Any]:
    """Train deterministic L2-regularized logistic classifier on spatial-split train set."""
    rng = np.random.default_rng(seed)
    site_recs = chips_to_site_records(samples)
    splits = assign_spatial_splits(
        site_recs, holdout_countries=holdout_countries or {"India"}, seed=f"linear-{seed}"
    )
    verify_no_spatial_leakage(splits)

    by_key: dict[str, list[ChipSample]] = {k: [] for k in splits}
    site_to_split = {
        (r.site_id, r.block_key): name for name, recs in splits.items() for r in recs
    }
    for s in samples:
        by_key[site_to_split[(s.site_id, s.block_key)]].append(s)

    if not by_key["train"]:
        raise ValueError("Training split is empty after spatial block assignment.")

    norm_stats = fit_channel_normalization(by_key["train"])
    x_tr, y_tr = _samples_to_matrix(by_key["train"], norm_stats)

    n, d = x_tr.shape
    pos = float(np.sum(y_tr))
    neg = float(n - pos)
    pos_weight = (neg / pos) if pos > 0 else 1.0
    sample_w = np.where(y_tr > 0.5, min(pos_weight, 10.0), 1.0)

    w = rng.normal(0.0, 0.01, size=d)
    b = 0.0
    for _ in range(epochs):
        logits = x_tr @ w + b
        preds = _sigmoid(logits)
        err = (preds - y_tr) * sample_w
        grad_w = (x_tr.T @ err) / max(np.sum(sample_w), 1.0) + l2 * w
        grad_b = float(np.sum(err) / max(np.sum(sample_w), 1.0))
        w -= lr * grad_w
        b -= lr * grad_b

    threshold = 0.5
    val_calib: dict[str, Any] | None = None
    if by_key["val"]:
        x_val, y_val = _samples_to_matrix(by_key["val"], norm_stats)
        p_val = _sigmoid(x_val @ w + b).astype(np.float32)
        val_calib = calibrate_threshold_on_val(
            p_val, y_val.astype(bool), np.ones_like(y_val, dtype=bool), metric="f1"
        )
        threshold = float(val_calib["threshold"])

    output_dir.mkdir(parents=True, exist_ok=True)
    weights_path = output_dir / "linear_baseline_weights.npz"
    np.savez_compressed(weights_path, weights=w.astype(np.float32), bias=np.array([b], dtype=np.float32))
    sha = hashlib.sha256(weights_path.read_bytes()).hexdigest()

    manifest = {
        "model_id": "numpy-logistic-mine-baseline",
        "version": f"linear-seed{seed}",
        "status": "trained_linear_baseline",
        "architecture": "l2-logistic-11feat (6 bands + 5 indices)",
        "input_bands": list(CANONICAL_BAND_ORDER),
        "preprocessing_contract": PREPROCESSING_CONTRACT,
        "normalization": norm_stats,
        "threshold": round(threshold, 4),
        "validation_calibration": val_calib,
        "calibrated": False,  # ECE calibration not claimed until verified on holdout
        "training_data_origin": dataset_meta.get("data_origin", "unknown"),
        "training_dataset_id": dataset_meta.get("dataset_id"),
        "license": dataset_meta.get("license"),
        "seed": seed,
        "hyperparameters": {"epochs": epochs, "lr": lr, "l2": l2},
        "split_counts": {k: len(v) for k, v in by_key.items()},
        "india_holdout_evaluated": False,
        "checkpoint_file": weights_path.name,
        "checkpoint_sha256": sha,
    }
    manifest_path = save_linear_manifest(output_dir / "manifest.json", manifest)
    return {"manifest_path": str(manifest_path), "weights_path": str(weights_path), "manifest": manifest}


def main(manifest_path: Path, output_dir: Path, seed: int = 42) -> None:
    samples, meta = load_chip_manifest(manifest_path)
    result = train_numpy_logistic(samples, output_dir, dataset_meta=meta, seed=seed)
    print(json.dumps(result["manifest"], indent=2))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Train safe pure-NumPy linear baseline.")
    parser.add_argument("manifest_json", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    main(args.manifest_json, args.output_dir, args.seed)
