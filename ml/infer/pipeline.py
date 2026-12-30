"""Unified inference pipeline with full provenance, quality gates, and UTM vectorization."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from pyproj import CRS
from rasterio.transform import Affine

from geospatial.indices.spectral import compute_valid_coverage_fraction
from geospatial.vectorize.polygons import (
    VectorizedChange,
    extract_individual_polygons,
    polygonize_and_measure,
)
from ml.infer.base import (
    ForestBaselineAdapter,
    ForestDisturbanceDetector,
    MineSegmentation,
    PredictionOutput,
    SpectralBaselineAdapter,
)

NATIVE_BAND_RESOLUTION_M = {"B02": 10, "B03": 10, "B04": 10, "B08": 10, "B11": 20, "B12": 20}


@dataclass
class InferenceResult:
    task: str
    data_origin: str
    prediction: PredictionOutput
    vectorized: VectorizedChange | None
    individual_parts: list[dict[str, Any]]
    valid_coverage_fraction: float
    insufficient_coverage: bool
    effective_grid_resolution_m: float
    runtime_ms: float
    warnings: list[str] = field(default_factory=list)

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "data_origin": self.data_origin,
            "model_id": self.prediction.model_id,
            "model_version": self.prediction.model_version,
            "is_trained_model": self.prediction.is_trained_model,
            "calibrated": self.prediction.calibrated,
            "checkpoint_sha256": self.prediction.checkpoint_sha256,
            "threshold_used": self.prediction.threshold_used,
            "preprocessing_contract": self.prediction.preprocessing_contract,
            "effective_grid_resolution_m": self.effective_grid_resolution_m,
            "native_band_resolution_m": NATIVE_BAND_RESOLUTION_M,
            "valid_coverage_fraction": round(self.valid_coverage_fraction, 4),
            "insufficient_coverage": self.insufficient_coverage,
            "changed_area_ha": round(self.vectorized.area_ha, 4) if self.vectorized else None,
            "geodesic_area_ha": round(self.vectorized.geodesic_area_ha, 4) if self.vectorized else None,
            "component_count": self.vectorized.component_count if self.vectorized else 0,
            "persistence": self.prediction.persistence,
            "runtime_ms": round(self.runtime_ms, 2),
            "uncertainty_note": self.prediction.uncertainty_note,
            "warnings": self.warnings,
            "disclaimer": (
                "Predicted disturbance candidates require human review; NOT proof of crime."
            ),
        }


class InferencePipeline:
    """Orchestrates mine & forest screening, coverage gating, and projected polygonization."""

    def __init__(
        self,
        *,
        mine_adapter: MineSegmentation | None = None,
        forest_adapter: ForestDisturbanceDetector | None = None,
        min_valid_coverage: float = 0.50,
        min_component_pixels: int = 4,
    ) -> None:
        self.mine_adapter = mine_adapter or SpectralBaselineAdapter({})
        self.forest_adapter = forest_adapter or ForestBaselineAdapter({})
        self.min_valid_coverage = float(min_valid_coverage)
        self.min_component_pixels = int(min_component_pixels)

    def run_mine_screening(
        self,
        *,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        transform: Affine,
        crs: CRS,
        data_origin: str = "unknown",
        effective_grid_resolution_m: float = 20.0,
    ) -> InferenceResult:
        t0 = time.perf_counter()
        pred = self.mine_adapter.predict(before_bands, before_valid, after_bands, after_valid)
        cov = compute_valid_coverage_fraction(pred.valid_mask)
        warnings: list[str] = []
        if not pred.is_trained_model:
            warnings.append("Using threshold-only spectral baseline (NOT a trained neural model).")
        if data_origin == "synthetic_demo":
            warnings.append("Input origin is synthetic_demo — illustrative fixture only.")

        if cov < self.min_valid_coverage:
            warnings.append(
                f"INSUFFICIENT_COVERAGE: {cov * 100:.1f}% < {self.min_valid_coverage * 100:.0f}%. "
                "Missing pixels are NOT classified as no change."
            )
            return InferenceResult(
                task="mine_candidate",
                data_origin=data_origin,
                prediction=pred,
                vectorized=None,
                individual_parts=[],
                valid_coverage_fraction=cov,
                insufficient_coverage=True,
                effective_grid_resolution_m=effective_grid_resolution_m,
                runtime_ms=(time.perf_counter() - t0) * 1000.0,
                warnings=warnings,
            )

        vec = polygonize_and_measure(
            pred.mask, pred.valid_mask, transform, crs, min_component_pixels=self.min_component_pixels
        )
        parts = extract_individual_polygons(vec)
        return InferenceResult(
            task="mine_candidate",
            data_origin=data_origin,
            prediction=pred,
            vectorized=vec,
            individual_parts=parts,
            valid_coverage_fraction=cov,
            insufficient_coverage=False,
            effective_grid_resolution_m=effective_grid_resolution_m,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            warnings=warnings,
        )

    def run_forest_screening(
        self,
        *,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        transform: Affine,
        crs: CRS,
        prior_forest_mask: np.ndarray | None = None,
        followup_epochs: list[tuple[dict[str, np.ndarray], np.ndarray]] | None = None,
        data_origin: str = "unknown",
        effective_grid_resolution_m: float = 20.0,
    ) -> InferenceResult:
        t0 = time.perf_counter()
        pred = self.forest_adapter.predict(
            before_bands,
            before_valid,
            after_bands,
            after_valid,
            prior_forest_mask=prior_forest_mask,
            followup_epochs=followup_epochs,
        )
        cov = compute_valid_coverage_fraction(pred.valid_mask)
        warnings: list[str] = []
        if not pred.is_trained_model:
            warnings.append("Using spectral vegetation-decline baseline (NOT a trained Siamese model).")
        if data_origin == "synthetic_demo":
            warnings.append("Input origin is synthetic_demo — illustrative fixture only.")

        if cov < self.min_valid_coverage:
            warnings.append(
                f"INSUFFICIENT_COVERAGE: {cov * 100:.1f}% < {self.min_valid_coverage * 100:.0f}%."
            )
            return InferenceResult(
                task="forest_disturbance",
                data_origin=data_origin,
                prediction=pred,
                vectorized=None,
                individual_parts=[],
                valid_coverage_fraction=cov,
                insufficient_coverage=True,
                effective_grid_resolution_m=effective_grid_resolution_m,
                runtime_ms=(time.perf_counter() - t0) * 1000.0,
                warnings=warnings,
            )

        vec = polygonize_and_measure(
            pred.mask, pred.valid_mask, transform, crs, min_component_pixels=self.min_component_pixels
        )
        parts = extract_individual_polygons(vec)
        return InferenceResult(
            task="forest_disturbance",
            data_origin=data_origin,
            prediction=pred,
            vectorized=vec,
            individual_parts=parts,
            valid_coverage_fraction=cov,
            insufficient_coverage=False,
            effective_grid_resolution_m=effective_grid_resolution_m,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            warnings=warnings,
        )
