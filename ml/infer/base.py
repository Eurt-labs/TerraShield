"""MineSegmentation interface and transparent physics-based baseline adapter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np

from geospatial.indices.spectral import (
    compute_index_deltas,
    compute_spectral_indices,
    screen_mine_candidate,
)


@dataclass
class PredictionOutput:
    mask: np.ndarray  # bool (H, W)
    probability: np.ndarray | None  # float32 (H, W) or None if non-probabilistic baseline
    valid_mask: np.ndarray  # bool (H, W)
    model_id: str
    model_version: str
    is_trained_model: bool
    calibrated: bool
    preprocessing_contract: str
    uncertainty_note: str


class MineSegmentation(ABC):
    """Standard interface for mine footprint segmentation / screening models."""

    @abstractmethod
    def predict(
        self,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        metadata: dict[str, Any] | None = None,
    ) -> PredictionOutput:
        """Return candidate mask and truthful metadata over valid intersection."""


class SpectralBaselineAdapter(MineSegmentation):
    """Deterministic spectral-index baseline (NOT a trained neural classifier)."""

    def __init__(self, threshold_cfg: dict[str, Any], version: str = "baseline-v1") -> None:
        self.threshold_cfg = threshold_cfg
        self.version = version

    def predict(
        self,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        metadata: dict[str, Any] | None = None,
    ) -> PredictionOutput:
        idx_b = compute_spectral_indices(before_bands, before_valid)
        idx_a = compute_spectral_indices(after_bands, after_valid)
        deltas, both_valid = compute_index_deltas(idx_b, idx_a)
        mask = screen_mine_candidate(idx_b, idx_a, deltas, both_valid, self.threshold_cfg)
        return PredictionOutput(
            mask=mask,
            probability=None,
            valid_mask=both_valid,
            model_id="spectral-baseline-screen",
            model_version=self.version,
            is_trained_model=False,
            calibrated=False,
            preprocessing_contract="sentinel2-l2a-6band-scaled-reflectance-20m",
            uncertainty_note=(
                "Uncalibrated spectral threshold baseline (NDVI/NBR drop + BSI increase). "
                "Bare soil, harvest, construction, and quarries can trigger false positives. "
                "Not a trained U-Net model and not proof of mining or illegality."
            ),
        )
