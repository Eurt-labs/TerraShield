"""Physics-based spectral indices and transparent change-screening baseline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class SpectralIndices:
    ndvi: np.ndarray
    nbr: np.ndarray
    ndmi: np.ndarray
    mndwi: np.ndarray
    bsi: np.ndarray
    valid_mask: np.ndarray


def safe_normalized_diff(
    a: np.ndarray,
    b: np.ndarray,
    valid_mask: np.ndarray | None = None,
    eps: float = 1e-6,
) -> np.ndarray:
    """Compute (a - b) / (a + b) safely, propagating NaN for invalid or zero-denom cells."""
    af = np.asarray(a, dtype=np.float32)
    bf = np.asarray(b, dtype=np.float32)
    denom = af + bf
    ok = np.isfinite(af) & np.isfinite(bf) & (np.abs(denom) > eps)
    if valid_mask is not None:
        ok &= np.asarray(valid_mask, dtype=bool)
    out = np.full(af.shape, np.nan, dtype=np.float32)
    out[ok] = (af[ok] - bf[ok]) / denom[ok]
    return np.clip(out, -1.0, 1.0, out=out, where=ok)


def compute_bsi(
    blue: np.ndarray,
    red: np.ndarray,
    nir: np.ndarray,
    swir1: np.ndarray,
    valid_mask: np.ndarray | None = None,
    eps: float = 1e-6,
) -> np.ndarray:
    """Bare Soil Index: ((SWIR1 + Red) - (NIR + Blue)) / ((SWIR1 + Red) + (NIR + Blue))."""
    b = np.asarray(blue, dtype=np.float32)
    r = np.asarray(red, dtype=np.float32)
    n = np.asarray(nir, dtype=np.float32)
    s1 = np.asarray(swir1, dtype=np.float32)
    num = (s1 + r) - (n + b)
    den = (s1 + r) + (n + b)
    ok = np.isfinite(b) & np.isfinite(r) & np.isfinite(n) & np.isfinite(s1) & (np.abs(den) > eps)
    if valid_mask is not None:
        ok &= np.asarray(valid_mask, dtype=bool)
    out = np.full(b.shape, np.nan, dtype=np.float32)
    out[ok] = num[ok] / den[ok]
    return np.clip(out, -1.0, 1.0, out=out, where=ok)


def compute_spectral_indices(
    bands: dict[str, np.ndarray], valid_mask: np.ndarray
) -> SpectralIndices:
    """Compute NDVI, NBR, NDMI, MNDWI, and BSI on a single aligned epoch stack."""
    vm = np.asarray(valid_mask, dtype=bool)
    blue = bands["B02"]
    green = bands["B03"]
    red = bands["B04"]
    nir = bands["B08"]
    swir1 = bands["B11"]
    swir2 = bands["B12"]
    return SpectralIndices(
        ndvi=safe_normalized_diff(nir, red, vm),
        nbr=safe_normalized_diff(nir, swir2, vm),
        ndmi=safe_normalized_diff(nir, swir1, vm),
        mndwi=safe_normalized_diff(green, swir1, vm),
        bsi=compute_bsi(blue, red, nir, swir1, vm),
        valid_mask=vm,
    )


def compute_index_deltas(
    before: SpectralIndices, after: SpectralIndices
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Compute after - before deltas strictly over the both-epochs-valid intersection."""
    both_valid = np.asarray(before.valid_mask, dtype=bool) & np.asarray(
        after.valid_mask, dtype=bool
    )
    deltas: dict[str, np.ndarray] = {}
    for name in ("ndvi", "nbr", "ndmi", "mndwi", "bsi"):
        b_arr = getattr(before, name)
        a_arr = getattr(after, name)
        ok = both_valid & np.isfinite(b_arr) & np.isfinite(a_arr)
        d = np.full(both_valid.shape, np.nan, dtype=np.float32)
        d[ok] = a_arr[ok] - b_arr[ok]
        deltas[name] = d
    return deltas, both_valid


def summarize_index_stats(arr: np.ndarray, mask: np.ndarray | None = None) -> dict[str, float | int | None]:
    """Compute safe summary statistics without NaN-slice warnings."""
    data = np.asarray(arr, dtype=np.float32)
    ok = np.isfinite(data)
    if mask is not None:
        ok &= np.asarray(mask, dtype=bool)
    vals = data[ok]
    if vals.size == 0:
        return {"count": 0, "mean": None, "median": None, "std": None, "p10": None, "p90": None}
    return {
        "count": int(vals.size),
        "mean": round(float(np.mean(vals)), 4),
        "median": round(float(np.median(vals)), 4),
        "std": round(float(np.std(vals)), 4),
        "p10": round(float(np.percentile(vals, 10)), 4),
        "p90": round(float(np.percentile(vals, 90)), 4),
    }


def save_index_rasters(
    indices_before: SpectralIndices,
    indices_after: SpectralIndices,
    deltas: dict[str, np.ndarray],
    grid: Any,
    output_dir: Path,
) -> dict[str, Path]:
    """Write float32 index and delta GeoTIFFs for transparent audit and GIS inspection."""
    from geospatial.preprocess.alignment import write_geotiff_cog

    output_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, Path] = {}
    for name in ("ndvi", "nbr", "ndmi", "mndwi", "bsi"):
        saved[f"before_{name}"] = write_geotiff_cog(
            output_dir / f"before_{name}.tif",
            getattr(indices_before, name).astype(np.float32),
            crs=grid.crs,
            transform=grid.transform,
            nodata=np.nan,
            tags={"index": name, "epoch": "before"},
        )
        saved[f"after_{name}"] = write_geotiff_cog(
            output_dir / f"after_{name}.tif",
            getattr(indices_after, name).astype(np.float32),
            crs=grid.crs,
            transform=grid.transform,
            nodata=np.nan,
            tags={"index": name, "epoch": "after"},
        )
        saved[f"delta_{name}"] = write_geotiff_cog(
            output_dir / f"delta_{name}.tif",
            deltas[name].astype(np.float32),
            crs=grid.crs,
            transform=grid.transform,
            nodata=np.nan,
            tags={"index": f"delta_{name}", "formula": "after - before"},
        )
    return saved


def screen_mine_candidate(
    before: SpectralIndices,
    after: SpectralIndices,
    deltas: dict[str, np.ndarray],
    both_valid: np.ndarray,
    cfg: dict[str, Any],
) -> np.ndarray:
    """Physics-based exposed-soil / mine-expansion candidate mask (NOT a trained AI classifier)."""
    ndvi_max = float(cfg.get("ndvi_delta_max", -0.15))
    nbr_max = float(cfg.get("nbr_delta_max", -0.12))
    bsi_d_min = float(cfg.get("bsi_delta_min", 0.08))
    after_bsi_min = float(cfg.get("after_bsi_min", 0.05))
    after_mndwi_max = float(cfg.get("after_mndwi_max", 0.10))

    d_ndvi = deltas["ndvi"]
    d_nbr = deltas["nbr"]
    d_bsi = deltas["bsi"]
    with np.errstate(invalid="ignore"):
        mask = (
            both_valid
            & np.isfinite(d_ndvi)
            & np.isfinite(d_nbr)
            & np.isfinite(d_bsi)
            & np.isfinite(after.bsi)
            & np.isfinite(after.mndwi)
            & (d_ndvi <= ndvi_max)
            & (d_nbr <= nbr_max)
            & (d_bsi >= bsi_d_min)
            & (after.bsi >= after_bsi_min)
            & (after.mndwi <= after_mndwi_max)
        )
    return mask.astype(bool)


def screen_forest_disturbance(
    before: SpectralIndices,
    after: SpectralIndices,
    deltas: dict[str, np.ndarray],
    both_valid: np.ndarray,
    cfg: dict[str, Any],
    prior_forest_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Screen persistent vegetation loss candidates against prior vegetation baseline."""
    before_ndvi_min = float(cfg.get("before_ndvi_min", 0.45))
    ndvi_max = float(cfg.get("ndvi_delta_max", -0.20))
    nbr_max = float(cfg.get("nbr_delta_max", -0.15))
    after_mndwi_max = float(cfg.get("after_mndwi_max", 0.10))

    d_ndvi = deltas["ndvi"]
    d_nbr = deltas["nbr"]
    with np.errstate(invalid="ignore"):
        base_veg = (
            np.asarray(prior_forest_mask, dtype=bool)
            if prior_forest_mask is not None
            else (np.isfinite(before.ndvi) & (before.ndvi >= before_ndvi_min))
        )
        mask = (
            both_valid
            & base_veg
            & np.isfinite(d_ndvi)
            & np.isfinite(d_nbr)
            & np.isfinite(after.mndwi)
            & (d_ndvi <= ndvi_max)
            & (d_nbr <= nbr_max)
            & (after.mndwi <= after_mndwi_max)
        )
    return mask.astype(bool)


def compute_valid_coverage_fraction(
    both_valid: np.ndarray, aoi_mask: np.ndarray | None = None
) -> float:
    """Return fraction of AOI pixels supported by valid observations in both epochs."""
    if aoi_mask is not None:
        denom = int(np.sum(aoi_mask))
        if denom == 0:
            return 0.0
        return float(np.sum(both_valid & aoi_mask)) / float(denom)
    denom = int(both_valid.size)
    if denom == 0:
        return 0.0
    return float(np.sum(both_valid)) / float(denom)


def compute_review_priority(
    area_ha: float | None,
    valid_coverage_fraction: float | None,
    persistence_confirmed: bool | None,
    receptor_sensitivity_norm: float | None,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compute a transparent, illustrative review-priority heuristic (NOT a crime score).

    Missing inputs remain explicitly marked unknown rather than silently set to 0.
    """
    weights = cfg.get(
        "weights",
        {
            "area_ha_norm": 0.35,
            "persistence_norm": 0.20,
            "receptor_sensitivity_norm": 0.25,
            "observation_quality_norm": 0.20,
        },
    )
    sat_ha = float(cfg.get("area_saturation_ha", 50.0))
    levels = cfg.get("levels", {})
    high_min = float(levels.get("high_review_priority_min", 0.70))
    elevated_min = float(levels.get("elevated_review_priority_min", 0.45))

    raw_specs: list[tuple[str, float | None, str | None, float | None, str]] = [
        (
            "area_ha_norm",
            area_ha,
            "ha",
            min(1.0, max(0.0, area_ha / sat_ha)) if (area_ha is not None and sat_ha > 0) else None,
            f"Normalized linearly against {sat_ha:.1f} ha saturation constant (illustrative).",
        ),
        (
            "persistence_norm",
            (1.0 if persistence_confirmed else 0.0) if persistence_confirmed is not None else None,
            "flag",
            (1.0 if persistence_confirmed else 0.3) if persistence_confirmed is not None else None,
            "Unavailable when only a single before/after epoch pair exists.",
        ),
        (
            "receptor_sensitivity_norm",
            receptor_sensitivity_norm,
            "score_0_1",
            (
                min(1.0, max(0.0, receptor_sensitivity_norm))
                if receptor_sensitivity_norm is not None
                else None
            ),
            "Requires verified context layer (water/protected habitat); unknown if absent.",
        ),
        (
            "observation_quality_norm",
            valid_coverage_fraction,
            "fraction",
            (
                min(1.0, max(0.0, valid_coverage_fraction))
                if valid_coverage_fraction is not None
                else None
            ),
            "Fraction of AOI supported by cloud-free valid pixels in both epochs.",
        ),
    ]

    components: list[dict[str, Any]] = []
    missing: list[str] = []
    weighted_sum = 0.0
    available_weight = 0.0

    for name, raw_val, unit, norm_val, note in raw_specs:
        w = float(weights.get(name, 0.0))
        if norm_val is None:
            missing.append(name)
            components.append(
                {
                    "name": name,
                    "raw_value": raw_val,
                    "unit": unit,
                    "normalized": None,
                    "weight": w,
                    "contribution": None,
                    "status": "unknown",
                    "note": note,
                }
            )
        else:
            contrib = w * norm_val
            weighted_sum += contrib
            available_weight += w
            components.append(
                {
                    "name": name,
                    "raw_value": round(raw_val, 4) if raw_val is not None else None,
                    "unit": unit,
                    "normalized": round(norm_val, 4),
                    "weight": w,
                    "contribution": round(contrib, 4),
                    "status": "known",
                    "note": note,
                }
            )

    total_weight = sum(float(weights.get(n, 0.0)) for n, *_ in raw_specs)
    coverage = (available_weight / total_weight) if total_weight > 0 else 0.0
    if available_weight <= 0.0:
        score = None
        level = "not_evaluated"
    else:
        score = round(weighted_sum / available_weight, 4)
        if score >= high_min:
            level = "high_review"
        elif score >= elevated_min:
            level = "elevated_review"
        else:
            level = "low_review"

    return {
        "value": score,
        "level": level,
        "method": str(cfg.get("method", "weighted-heuristic-v1")),
        "feature_coverage_fraction": round(coverage, 4),
        "components": components,
        "missing_features": missing,
        "disclaimer": (
            "Illustrative review-priority heuristic over available features only; "
            "not a probability of illegality or crime. Missing features are not treated as zero."
        ),
    }
