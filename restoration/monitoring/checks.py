"""Monitoring observation comparability checks and recurrence flagging."""

from __future__ import annotations

from typing import Any


def evaluate_monitoring_observation(
    indicator: dict[str, Any],
    *,
    unit: str,
    method: str,
    value: float | None,
    valid_coverage_fraction: float | None,
    data_origin: str,
    ndvi_delta_vs_baseline: float | None = None,
    min_coverage: float = 0.50,
    recurrence_ndvi_drop_threshold: float = -0.10,
) -> tuple[str, bool, str]:
    """Return (comparability_status, recurrence_flagged, rationale_note).

    Never auto-closes a monitoring plan even if NDVI improves.
    """
    if data_origin == "synthetic_demo":
        recurrence = (
            ndvi_delta_vs_baseline is not None
            and ndvi_delta_vs_baseline <= recurrence_ndvi_drop_threshold
        )
        note = "Synthetic fixture observation — clearly labeled illustrative only."
        if recurrence:
            note += " Recurrence threshold triggered; route to authorized reviewer."
        return "synthetic_fixture", recurrence, note

    if valid_coverage_fraction is not None and valid_coverage_fraction < min_coverage:
        return (
            "insufficient_coverage",
            False,
            f"Valid coverage {valid_coverage_fraction:.2f} < {min_coverage:.2f}; no valid trend inferred.",
        )

    ind_unit = str(indicator.get("unit", "")).strip().lower()
    ind_method = str(indicator.get("method", "")).strip().lower()
    if unit.strip().lower() != ind_unit:
        return (
            "non_comparable",
            False,
            f"Unit mismatch: observation '{unit}' vs indicator '{indicator.get('unit')}'.",
        )
    if value is None:
        return ("unknown", False, "No numeric measurement recorded.")

    # Loose prefix/token check so minor date annotations don't break real Sentinel-2 comparisons
    if ind_method and method.strip().lower()[:18] != ind_method[:18]:
        return (
            "non_comparable",
            False,
            "Measurement method differs from indicator baseline; trend line suppressed.",
        )

    recurrence = False
    if ndvi_delta_vs_baseline is not None and ndvi_delta_vs_baseline <= recurrence_ndvi_drop_threshold:
        recurrence = True
        return (
            "comparable",
            True,
            f"Possible recurrence flagged (delta NDVI {ndvi_delta_vs_baseline:+.3f} vs baseline); "
            "human reviewer verification required before reopening.",
        )

    return (
        "comparable",
        False,
        "Observation is comparable in unit, method, and coverage. Greenness alone does not verify recovery.",
    )
