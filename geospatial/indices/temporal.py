"""Multi-epoch temporal persistence and seasonal-comparability checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np

from geospatial.indices.spectral import SpectralIndices


@dataclass
class PersistenceResult:
    status: str  # single_pair_unavailable | insufficient_coverage | persistent_disturbance | transient_or_recovered | no_candidate
    persistent_mask: np.ndarray
    transient_mask: np.ndarray
    evaluated_valid_mask: np.ndarray
    followup_coverage_fraction: float | None
    persistent_pixel_count: int
    transient_pixel_count: int
    note: str


def check_same_season_compatibility(
    windows: list[tuple[date, date]],
    *,
    max_day_of_year_diff: int = 45,
) -> tuple[bool, int | None, str]:
    """Check whether epoch windows fall in a comparable calendar season."""
    if len(windows) < 2:
        return True, 0, "Single window provided."
    doys = []
    for start, end in windows:
        mid = start + (end - start) // 2
        doys.append(mid.timetuple().tm_yday)
    max_diff = 0
    for i in range(len(doys)):
        for j in range(i + 1, len(doys)):
            raw = abs(doys[i] - doys[j])
            circ = min(raw, 365 - raw)
            max_diff = max(max_diff, circ)
    compatible = max_diff <= max_day_of_year_diff
    note = (
        f"Matched-season check passed (max circular day-of-year gap = {max_diff} d)."
        if compatible
        else (
            f"MISMATCHED SEASON WARNING: circular day-of-year gap ({max_diff} d) exceeds "
            f"{max_day_of_year_diff} d. Phenology and monsoon water shifts may confound deltas."
        )
    )
    return compatible, max_diff, note


def evaluate_temporal_persistence(
    initial_candidate_mask: np.ndarray,
    baseline_indices: SpectralIndices,
    followup_epochs: list[SpectralIndices],
    *,
    ndvi_drop_threshold: float = -0.15,
    nbr_drop_threshold: float = -0.12,
    min_followup_coverage: float = 0.50,
    min_persistence_fraction: float = 0.50,
) -> PersistenceResult:
    """Confirm whether candidate pixels remain disturbed across follow-up observations.

    Distinguishes persistent forest/land disturbance from transient events (e.g., harvest/fallow).
    Never claims persistence when no follow-up acquisition exists.
    """
    cand = np.asarray(initial_candidate_mask, dtype=bool)
    empty = np.zeros_like(cand, dtype=bool)

    if not followup_epochs:
        return PersistenceResult(
            status="single_pair_unavailable",
            persistent_mask=empty,
            transient_mask=empty,
            evaluated_valid_mask=empty,
            followup_coverage_fraction=None,
            persistent_pixel_count=0,
            transient_pixel_count=0,
            note="No follow-up acquisition provided; temporal persistence confirmation unavailable.",
        )

    cand_count = int(np.sum(cand))
    if cand_count == 0:
        return PersistenceResult(
            status="no_candidate",
            persistent_mask=empty,
            transient_mask=empty,
            evaluated_valid_mask=empty,
            followup_coverage_fraction=None,
            persistent_pixel_count=0,
            transient_pixel_count=0,
            note="Zero initial candidate pixels to evaluate for temporal persistence.",
        )

    # Require every follow-up epoch to stay declined relative to baseline on valid intersection
    eval_valid = cand & np.asarray(baseline_indices.valid_mask, dtype=bool)
    still_disturbed = np.ones_like(cand, dtype=bool)

    for ep in followup_epochs:
        ep_ok = (
            np.asarray(ep.valid_mask, dtype=bool)
            & np.isfinite(ep.ndvi)
            & np.isfinite(ep.nbr)
            & np.isfinite(baseline_indices.ndvi)
            & np.isfinite(baseline_indices.nbr)
        )
        eval_valid &= ep_ok
        with np.errstate(invalid="ignore"):
            d_ndvi = ep.ndvi - baseline_indices.ndvi
            d_nbr = ep.nbr - baseline_indices.nbr
            declined = (d_ndvi <= ndvi_drop_threshold) & (d_nbr <= nbr_drop_threshold)
        still_disturbed &= np.where(ep_ok, declined, False)

    coverage = float(np.sum(eval_valid)) / float(cand_count)
    if coverage < min_followup_coverage:
        return PersistenceResult(
            status="insufficient_coverage",
            persistent_mask=empty,
            transient_mask=empty,
            evaluated_valid_mask=eval_valid,
            followup_coverage_fraction=round(coverage, 4),
            persistent_pixel_count=0,
            transient_pixel_count=0,
            note=(
                f"Follow-up valid coverage over candidate ({coverage * 100:.1f}%) is below "
                f"{min_followup_coverage * 100:.0f}%; persistence remains unverified."
            ),
        )

    persistent = eval_valid & still_disturbed
    transient = eval_valid & ~still_disturbed
    pers_cnt = int(np.sum(persistent))
    tran_cnt = int(np.sum(transient))
    eval_cnt = int(np.sum(eval_valid))
    pers_frac = float(pers_cnt) / float(eval_cnt) if eval_cnt > 0 else 0.0

    if pers_frac >= min_persistence_fraction:
        status = "persistent_disturbance"
        note = (
            f"Persistent decline confirmed across {len(followup_epochs)} follow-up epoch(s) "
            f"({pers_cnt}/{eval_cnt} valid candidate pixels remained declined)."
        )
    else:
        status = "transient_or_recovered"
        note = (
            f"Candidate appears transient or recovered ({tran_cnt}/{eval_cnt} valid candidate "
            "pixels rebounded above threshold; review for harvest, drought, or seasonality)."
        )

    return PersistenceResult(
        status=status,
        persistent_mask=persistent,
        transient_mask=transient,
        evaluated_valid_mask=eval_valid,
        followup_coverage_fraction=round(coverage, 4),
        persistent_pixel_count=pers_cnt,
        transient_pixel_count=tran_cnt,
        note=note,
    )


def persistence_to_dict(res: PersistenceResult) -> dict[str, Any]:
    return {
        "status": res.status,
        "followup_coverage_fraction": res.followup_coverage_fraction,
        "persistent_pixel_count": res.persistent_pixel_count,
        "transient_pixel_count": res.transient_pixel_count,
        "note": res.note,
    }
