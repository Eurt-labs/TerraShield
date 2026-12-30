"""Model interfaces, baseline adapters, and SHA-256 checkpoint manifest verification."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from geospatial.indices.spectral import (
    compute_index_deltas,
    compute_spectral_indices,
    screen_forest_disturbance,
    screen_mine_candidate,
)
from geospatial.indices.temporal import (
    evaluate_temporal_persistence,
    persistence_to_dict,
)
from ml.datasets.loader import CANONICAL_BAND_ORDER, PREPROCESSING_CONTRACT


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
    checkpoint_sha256: str | None = None
    threshold_used: float | None = None
    before_mask: np.ndarray | None = None
    after_mask: np.ndarray | None = None
    contraction_mask: np.ndarray | None = None
    persistence: dict[str, Any] = field(default_factory=dict)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65_536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_verified_checkpoint_manifest(
    manifest_path: Path,
    checkpoint_path: Path | None = None,
    *,
    expected_contract: str = PREPROCESSING_CONTRACT,
) -> dict[str, Any]:
    """Validate checkpoint manifest schema, band order, contract, and SHA-256 before loading."""
    mp = Path(manifest_path).resolve()
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    required = ("model_id", "version", "input_bands", "preprocessing_contract", "checkpoint_sha256")
    for key in required:
        if key not in manifest:
            raise ValueError(f"Checkpoint manifest missing required key: {key!r}")
    if tuple(manifest["input_bands"]) != CANONICAL_BAND_ORDER:
        raise ValueError(
            f"Incompatible input_bands {manifest['input_bands']}; expected {list(CANONICAL_BAND_ORDER)}."
        )
    if manifest["preprocessing_contract"] != expected_contract:
        raise ValueError(
            f"Incompatible preprocessing_contract {manifest['preprocessing_contract']!r}; "
            f"expected {expected_contract!r}."
        )
    recorded_sha = manifest.get("checkpoint_sha256")
    if not recorded_sha:
        raise ValueError("Checkpoint manifest has empty/null checkpoint_sha256.")

    if checkpoint_path is not None:
        cp = Path(checkpoint_path).resolve()
        if not cp.exists():
            raise FileNotFoundError(f"Checkpoint file missing: {cp}")
        actual_sha = _sha256_file(cp)
        if actual_sha != recorded_sha:
            raise ValueError(
                f"Checkpoint SHA-256 mismatch for {cp.name}: "
                f"expected {recorded_sha}, got {actual_sha}."
            )
    return manifest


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


class ForestDisturbanceDetector(ABC):
    """Standard interface for forest/vegetation disturbance screening models."""

    @abstractmethod
    def predict(
        self,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        *,
        prior_forest_mask: np.ndarray | None = None,
        followup_epochs: list[tuple[dict[str, np.ndarray], np.ndarray]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> PredictionOutput:
        """Return disturbance mask, optional temporal persistence, and truthful metadata."""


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
            preprocessing_contract=PREPROCESSING_CONTRACT,
            uncertainty_note=(
                "Uncalibrated spectral threshold baseline (NDVI/NBR drop + BSI increase, "
                "high-MNDWI water excluded). Bare soil, harvest, construction, and quarries "
                "can trigger false positives. Not a trained U-Net model and not proof of mining "
                "or illegality."
            ),
        )


class ForestBaselineAdapter(ForestDisturbanceDetector):
    """Transparent NDVI/NBR vegetation-loss baseline with optional persistence confirmation."""

    def __init__(self, threshold_cfg: dict[str, Any], version: str = "forest-baseline-v1") -> None:
        self.threshold_cfg = threshold_cfg
        self.version = version

    def predict(
        self,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        *,
        prior_forest_mask: np.ndarray | None = None,
        followup_epochs: list[tuple[dict[str, np.ndarray], np.ndarray]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> PredictionOutput:
        idx_b = compute_spectral_indices(before_bands, before_valid)
        idx_a = compute_spectral_indices(after_bands, after_valid)
        deltas, both_valid = compute_index_deltas(idx_b, idx_a)
        mask = screen_forest_disturbance(
            idx_b,
            idx_a,
            deltas,
            both_valid,
            self.threshold_cfg,
            prior_forest_mask=prior_forest_mask,
        )

        followup_indices = [
            compute_spectral_indices(fb, fv) for fb, fv in (followup_epochs or [])
        ]
        pers = evaluate_temporal_persistence(
            mask,
            idx_b,
            followup_indices,
            ndvi_drop_threshold=float(self.threshold_cfg.get("persistence_ndvi_drop", -0.15)),
            nbr_drop_threshold=float(self.threshold_cfg.get("persistence_nbr_drop", -0.12)),
        )
        return PredictionOutput(
            mask=mask,
            probability=None,
            valid_mask=both_valid,
            model_id="spectral-forest-baseline",
            model_version=self.version,
            is_trained_model=False,
            calibrated=False,
            preprocessing_contract=PREPROCESSING_CONTRACT,
            uncertainty_note=(
                "Uncalibrated vegetation-index decline baseline (NOT a trained Siamese model). "
                "Harvest, plantation cycle, drought, fire, or construction may cause NDVI/NBR loss. "
                "Field review required."
            ),
            persistence=persistence_to_dict(pers),
        )
