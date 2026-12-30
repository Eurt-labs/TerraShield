"""Multi-criteria restoration option ranking (hard gates must pass first)."""

from __future__ import annotations

from typing import Any


def validate_ranking_config(cfg: dict[str, Any]) -> tuple[dict[str, float], float, float, str]:
    """Validate weights sum to 1.0 and bounds are well-formed."""
    weights_raw = cfg.get("weights", {})
    if not weights_raw:
        raise ValueError("Ranking config must define non-empty weights.")
    weights = {str(k): float(v) for k, v in weights_raw.items()}
    if any(w < 0 for w in weights.values()):
        raise ValueError("Ranking weights must be non-negative.")
    wsum = sum(weights.values())
    if abs(wsum - 1.0) > 1e-6:
        raise ValueError(f"Ranking weights must sum to 1.0 (got {wsum:.6f}).")
    smin = float(cfg.get("scale_min", 0.0))
    smax = float(cfg.get("scale_max", 5.0))
    if smax <= smin:
        raise ValueError("scale_max must exceed scale_min.")
    return weights, smin, smax, str(cfg.get("version", "ranking-v1"))


def score_option(
    criteria_values: dict[str, float | None],
    cfg: dict[str, Any],
    data_origin: str = "synthetic_demo",
    gate_passed: bool = True,
) -> dict[str, Any]:
    """Compute weighted MCDA score out of scale_max without silently filling missing values."""
    weights, smin, smax, version = validate_ranking_config(cfg)
    missing = [k for k in weights if criteria_values.get(k) is None]
    out_values: dict[str, float | None] = {}

    for k in weights:
        val = criteria_values.get(k)
        if val is None:
            out_values[k] = None
            continue
        fv = float(val)
        if not (smin <= fv <= smax):
            raise ValueError(f"Criterion {k}={fv} outside allowed domain [{smin}, {smax}].")
        out_values[k] = fv

    if not gate_passed:
        return {
            "config_version": version,
            "score_out_of_5": None,
            "weights": weights,
            "criteria_values": out_values,
            "data_origin": data_origin,
            "missing_criteria": missing,
            "note": "Hard eligibility gate blocked option; high score cannot override gates.",
        }

    if missing:
        return {
            "config_version": version,
            "score_out_of_5": None,
            "weights": weights,
            "criteria_values": out_values,
            "data_origin": data_origin,
            "missing_criteria": missing,
            "note": "Ranking unavailable because one or more rubric criteria are missing.",
        }

    weighted_total = sum(weights[k] * float(out_values[k]) for k in weights)
    return {
        "config_version": version,
        "score_out_of_5": round(weighted_total, 2),
        "weights": weights,
        "criteria_values": out_values,
        "data_origin": data_origin,
        "missing_criteria": [],
        "note": (
            "Illustrative multi-criteria score (NOT predicted ecological success or legality). "
            f"Origin: {data_origin}."
        ),
    }


def rank_options(options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort eligible scored options descending, placing unscored items last; preserve ties."""
    return sorted(
        options,
        key=lambda item: (
            item.get("option_score") is not None
            and item["option_score"].get("score_out_of_5") is not None,
            (item.get("option_score") or {}).get("score_out_of_5") or -1.0,
            str(item.get("action_id", "")),
        ),
        reverse=True,
    )
