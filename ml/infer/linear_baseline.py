"""Safe pure-NumPy regularized logistic baseline classifier (zero extra deps, zero pickle)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from geospatial.indices.spectral import compute_spectral_indices
from ml.datasets.loader import (
    CANONICAL_BAND_ORDER,
    PREPROCESSING_CONTRACT,
    apply_channel_normalization,
    stack_bands_array,
)
from ml.infer.base import (
    MineSegmentation,
    PredictionOutput,
    load_verified_checkpoint_manifest,
)


def extract_pixel_features(
    bands: dict[str, np.ndarray],
    valid_mask: np.ndarray,
    norm_stats: dict[str, list[float]] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Build 11-channel pixel feature matrix (6 scaled bands + NDVI/NBR/NDMI/MNDWI/BSI)."""
    stack = stack_bands_array(bands)
    if norm_stats is not None:
        stack_feat = apply_channel_normalization(stack, norm_stats)
    else:
        stack_feat = stack
    idx = compute_spectral_indices(bands, valid_mask)
    idx_stack = np.stack([idx.ndvi, idx.nbr, idx.ndmi, idx.mndwi, idx.bsi], axis=0)
    feats = np.concatenate([stack_feat, idx_stack], axis=0)  # (11, H, W)
    ok = np.asarray(valid_mask, dtype=bool) & np.all(np.isfinite(feats), axis=0)
    return feats, ok


def _sigmoid(z: np.ndarray) -> np.ndarray:
    clipped = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-clipped))


class NumpyLogisticMineAdapter(MineSegmentation):
    """Lightweight deterministic linear baseline loaded strictly from SHA-256 verified .npz weights.

    Does NOT represent a deep neural network and MUST NOT be claimed calibrated unless
    calibration metrics were measured on an independent validation split.
    """

    def __init__(
        self,
        weights: np.ndarray,
        bias: float,
        norm_stats: dict[str, list[float]],
        *,
        threshold: float = 0.5,
        model_id: str = "numpy-logistic-mine-baseline",
        model_version: str = "linear-v1",
        checkpoint_sha256: str | None = None,
        calibrated: bool = False,
        training_origin: str = "unknown",
    ) -> None:
        self.weights = np.asarray(weights, dtype=np.float32).ravel()
        self.bias = float(bias)
        self.norm_stats = norm_stats
        self.threshold = float(threshold)
        self.model_id = model_id
        self.model_version = model_version
        self.checkpoint_sha256 = checkpoint_sha256
        self.calibrated = bool(calibrated)
        self.training_origin = training_origin

    @classmethod
    def from_checkpoint(
        cls, manifest_path: Path, weights_npz_path: Path
    ) -> NumpyLogisticMineAdapter:
        manifest = load_verified_checkpoint_manifest(manifest_path, weights_npz_path)
        with np.load(weights_npz_path, allow_pickle=False) as data:
            weights = data["weights"].astype(np.float32)
            bias = float(data["bias"].item())
        norm_stats = manifest.get("normalization")
        if not norm_stats or list(norm_stats.get("bands", [])) != list(CANONICAL_BAND_ORDER):
            raise ValueError("Linear baseline manifest missing canonical normalization statistics.")
        return cls(
            weights=weights,
            bias=bias,
            norm_stats=norm_stats,
            threshold=float(manifest.get("threshold", 0.5)),
            model_id=str(manifest["model_id"]),
            model_version=str(manifest["version"]),
            checkpoint_sha256=str(manifest["checkpoint_sha256"]),
            calibrated=bool(manifest.get("calibrated", False)),
            training_origin=str(manifest.get("training_data_origin", "unknown")),
        )

    def predict_epoch_proba(
        self, bands: dict[str, np.ndarray], valid_mask: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        feats, ok = extract_pixel_features(bands, valid_mask, self.norm_stats)
        _, h, w = feats.shape
        probs = np.full((h, w), np.nan, dtype=np.float32)
        if np.any(ok):
            x = feats[:, ok].T  # (N_valid, 11)
            if x.shape[1] != self.weights.shape[0]:
                raise ValueError(
                    f"Feature count mismatch: got {x.shape[1]}, expected {self.weights.shape[0]}."
                )
            probs[ok] = _sigmoid(x @ self.weights + self.bias).astype(np.float32)
        return probs, ok

    def predict(
        self,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        metadata: dict[str, Any] | None = None,
    ) -> PredictionOutput:
        p_b, ok_b = self.predict_epoch_proba(before_bands, before_valid)
        p_a, ok_a = self.predict_epoch_proba(after_bands, after_valid)
        both_valid = ok_b & ok_a
        b_mask = both_valid & (p_b >= self.threshold)
        a_mask = both_valid & (p_a >= self.threshold)
        new_mask = a_mask & ~b_mask & both_valid
        contract_mask = b_mask & ~a_mask & both_valid
        return PredictionOutput(
            mask=new_mask,
            probability=np.where(both_valid, p_a, np.nan).astype(np.float32),
            valid_mask=both_valid,
            model_id=self.model_id,
            model_version=self.model_version,
            is_trained_model=True,
            calibrated=self.calibrated,
            preprocessing_contract=PREPROCESSING_CONTRACT,
            checkpoint_sha256=self.checkpoint_sha256,
            threshold_used=self.threshold,
            before_mask=b_mask,
            after_mask=a_mask,
            contraction_mask=contract_mask,
            uncertainty_note=(
                f"Linear logistic baseline trained on origin='{self.training_origin}'. "
                "Probability represents model-scored surface class only, NOT crime probability."
            ),
        )


def save_linear_manifest(
    path: Path, payload: dict[str, Any]
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
