"""Monitoring observation comparability checks, target checks, recurrence & summary helpers."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

_METHOD_CONFLICTS: tuple[tuple[str, str], ...] = (
    ("sentinel-2", "landsat"),
    ("sentinel-2", "drone"),
    ("sentinel-2", "field"),
    ("l2a", "l1c"),
    ("dry", "wet"),
    ("dry", "monsoon"),
    ("matched-season", "unmatched"),
    ("matched-season", "wet-season"),
    ("matched-season", "monsoon"),
    ("scl masked", "unmasked"),
    ("median", "single-scene"),
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _extract_method_tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


def _parse_date(raw: str | date | datetime | None) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    txt = str(raw).strip()
    if not txt:
        return None
    try:
        return date.fromisoformat(txt[:10])
    except ValueError:
        return None


def _day_of_year_gap(d1: date, d2: date) -> int:
    diff = abs(d1.timetuple().tm_yday - d2.timetuple().tm_yday)
    return min(diff, 366 - diff)


def _check_method_compatibility(baseline_method: str, obs_method: str) -> tuple[bool, str]:
    base_l = (baseline_method or "").strip().lower()
    obs_l = (obs_method or "").strip().lower()
    if not base_l:
        return True, ""
    if not obs_l:
        return False, "Observation method is missing; cannot verify comparability."

    # Explicit incompatibility pairs catch mismatches even when prefixes coincide.
    for a, b in _METHOD_CONFLICTS:
        if (a in base_l and b in obs_l) or (b in base_l and a in obs_l):
            return False, f"Method mismatch ({a} vs {b}); trend line suppressed."

    base_res = set(re.findall(r"\b(\d{2,3})\s*m\b", base_l))
    obs_res = set(re.findall(r"\b(\d{2,3})\s*m\b", obs_l))
    if base_res and obs_res and base_res != obs_res:
        return False, f"Spatial grid resolution mismatch ({sorted(base_res)} m vs {sorted(obs_res)} m)."

    # Strip parenthetical annotations from baseline when comparing core semantic tokens.
    core_base = re.sub(r"\([^)]*\)", " ", base_l)
    core_tokens = {t for t in _extract_method_tokens(core_base) if len(t) >= 3}
    obs_tokens = _extract_method_tokens(obs_l)
    if core_tokens:
        overlap = len(core_tokens & obs_tokens) / len(core_tokens)
        if overlap < 0.60:
            return False, "Measurement method differs materially from indicator baseline; trend line suppressed."
    return True, ""


def evaluate_target_status(
    indicator: dict[str, Any],
    *,
    value: float | None,
    comparability: str,
    recurrence_flagged: bool,
) -> tuple[bool | None, str]:
    """Compare a comparable observation against a specialist-approved target (never auto-closes)."""
    if recurrence_flagged:
        return False, "recurrence_flagged"
    target = indicator.get("target_value")
    if target is None:
        return None, "target_not_set"
    if comparability not in {"comparable", "synthetic_fixture"} or value is None:
        return None, "not_comparable"

    unit = str(indicator.get("unit", "")).lower()
    cat = str(indicator.get("category", "")).lower()
    # Higher is better for vegetation/NDVI/coverage; lower is better for exposed/changed area or BSI.
    lower_is_better = unit == "ha" or "bsi" in str(indicator.get("name", "")).lower() or (
        "soil" in cat and "ndvi" not in str(indicator.get("name", "")).lower()
    )
    met = float(value) <= float(target) if lower_is_better else float(value) >= float(target)
    return met, ("meets_target" if met else "lagging_target")


def evaluate_monitoring_observation(
    indicator: dict[str, Any],
    *,
    unit: str,
    method: str,
    value: float | None,
    valid_coverage_fraction: float | None,
    data_origin: str,
    ndvi_delta_vs_baseline: float | None = None,
    observed_at: str | date | datetime | None = None,
    min_coverage: float = 0.50,
    recurrence_ndvi_drop_threshold: float = -0.10,
    max_season_gap_days: int = 45,
) -> tuple[str, bool, str]:
    """Return (comparability_status, recurrence_flagged, rationale_note).

    Never auto-closes a monitoring plan even if NDVI improves or target is met.
    """
    notes: list[str] = []
    diag_status = "comparable"

    ind_unit = str(indicator.get("unit", "")).strip().lower()
    ind_method = str(indicator.get("method", "")).strip()
    obs_date = _parse_date(observed_at)
    base_date = _parse_date(indicator.get("baseline_date"))

    if valid_coverage_fraction is not None and valid_coverage_fraction < min_coverage:
        diag_status = "insufficient_coverage"
        notes.append(
            f"Valid coverage {valid_coverage_fraction:.2f} < {min_coverage:.2f}; no valid trend inferred."
        )
    elif unit.strip().lower() != ind_unit:
        diag_status = "non_comparable"
        notes.append(f"Unit mismatch: observation '{unit}' vs indicator '{indicator.get('unit')}'.")
    elif value is None:
        diag_status = "unknown"
        notes.append("No numeric measurement recorded.")
    else:
        method_ok, method_note = _check_method_compatibility(ind_method, method)
        if not method_ok:
            diag_status = "non_comparable"
            notes.append(method_note)
        elif obs_date is not None and base_date is not None:
            gap = _day_of_year_gap(obs_date, base_date)
            if gap > max_season_gap_days:
                diag_status = "non_comparable"
                notes.append(
                    f"Cross-season gap ({gap} days day-of-year difference > {max_season_gap_days}d); "
                    "seasonal phenology may confound trend."
                )

    recurrence = (
        ndvi_delta_vs_baseline is not None
        and ndvi_delta_vs_baseline <= recurrence_ndvi_drop_threshold
    )

    if data_origin == "synthetic_demo":
        parts = ["Synthetic fixture observation — clearly labeled illustrative only."]
        if diag_status != "comparable":
            parts.append(f"Comparability check would return '{diag_status}': {' '.join(notes)}")
        if recurrence:
            parts.append("Recurrence threshold triggered; route to authorized reviewer.")
        return "synthetic_fixture", recurrence, " ".join(parts)

    if diag_status != "comparable":
        return diag_status, False, " ".join(notes)

    if recurrence:
        return (
            "comparable",
            True,
            f"Possible recurrence flagged (delta NDVI {ndvi_delta_vs_baseline:+.3f} vs baseline); "
            "human reviewer verification required before reopening.",
        )

    _, target_status = evaluate_target_status(
        indicator, value=value, comparability="comparable", recurrence_flagged=False
    )
    target_txt = (
        "Target not yet set by specialist."
        if target_status == "target_not_set"
        else f"Target comparison: {target_status} (requires human verification to close)."
    )
    return (
        "comparable",
        False,
        f"Observation is comparable in unit, method, season, and coverage. {target_txt} "
        "Greenness alone does not verify recovery.",
    )


def should_suppress_duplicate_recurrence(
    existing_observations: list[dict[str, Any]],
    *,
    indicator_id: str,
    observed_at: str | date | datetime,
    window_days: int = 30,
) -> bool:
    """Return True if a recurrence alert already exists within window_days for the indicator."""
    obs_dt = _parse_date(observed_at)
    if obs_dt is None:
        return False
    for prev in existing_observations:
        if prev.get("indicator_id") != indicator_id:
            continue
        prev_notes = str(prev.get("notes", "")).lower()
        if "recurrence" not in prev_notes and not prev.get("recurrence_flagged"):
            continue
        prev_dt = _parse_date(prev.get("observed_at"))
        if prev_dt is not None and abs((obs_dt - prev_dt).days) <= window_days:
            return True
    return False


def evaluate_plan_monitoring_summary(
    plan: dict[str, Any],
    *,
    today: date | None = None,
) -> dict[str, Any]:
    """Summarize monitoring readiness, overdue reviews, target gaps, and recurrence alerts."""
    ref_today = today or datetime.now(UTC).date()
    next_rev = _parse_date(plan.get("next_review_date"))
    overdue = bool(next_rev is not None and next_rev < ref_today and plan.get("monitoring_status") != "completed")
    indicators = list(plan.get("indicators") or [])

    with_targets = 0
    pending_targets = 0
    recurrence_indicators: list[str] = []
    non_comparable_count = 0
    comparable_count = 0
    targets_met = 0
    targets_lagging = 0

    for ind in indicators:
        if ind.get("target_value") is None:
            pending_targets += 1
        else:
            with_targets += 1
        if ind.get("recurrence_flagged"):
            recurrence_indicators.append(str(ind.get("indicator_id")))
        for obs in ind.get("observations") or []:
            comp = str(obs.get("comparability", "unknown"))
            if comp == "comparable":
                comparable_count += 1
            elif comp in {"non_comparable", "insufficient_coverage"}:
                non_comparable_count += 1
        latest = ind.get("latest_observation")
        if latest:
            met, t_status = evaluate_target_status(
                ind,
                value=latest.get("value"),
                comparability=str(latest.get("comparability", "unknown")),
                recurrence_flagged=bool(ind.get("recurrence_flagged")),
            )
            if t_status == "meets_target" and met is True:
                targets_met += 1
            elif t_status == "lagging_target" and met is False:
                targets_lagging += 1

    return {
        "plan_id": plan.get("plan_id"),
        "monitoring_status": plan.get("monitoring_status"),
        "next_review_date": plan.get("next_review_date"),
        "review_overdue": overdue,
        "indicator_count": len(indicators),
        "indicators_with_targets": with_targets,
        "indicators_pending_target": pending_targets,
        "comparable_observation_count": comparable_count,
        "non_comparable_observation_count": non_comparable_count,
        "targets_met_count": targets_met,
        "targets_lagging_count": targets_lagging,
        "recurrence_indicator_ids": recurrence_indicators,
        "needs_reviewer_attention": bool(overdue or recurrence_indicators or targets_lagging),
        "can_auto_close": False,
        "closure_note": (
            "Monitoring plans NEVER auto-close on spectral greenness or targets alone; "
            "authorized specialist verification is required."
        ),
    }
