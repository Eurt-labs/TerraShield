"""Multi-criteria restoration option ranking & what-if comparison (hard gates run first)."""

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
    criteria_provenance: str | None = None,
) -> dict[str, Any]:
    """Compute weighted MCDA score out of scale_max without silently filling missing values."""
    weights, smin, smax, version = validate_ranking_config(cfg)
    missing = [k for k in weights if criteria_values.get(k) is None]
    out_values: dict[str, float | None] = {}
    prov = criteria_provenance or (
        "hypothetical_example" if data_origin == "synthetic_demo" else "specialist_scored"
    )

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
            "criteria_provenance": prov,
            "missing_criteria": missing,
            "rank_position": None,
            "is_tied": False,
            "note": "Hard eligibility gate blocked option; high score cannot override gates.",
        }

    if missing:
        return {
            "config_version": version,
            "score_out_of_5": None,
            "weights": weights,
            "criteria_values": out_values,
            "data_origin": data_origin,
            "criteria_provenance": prov,
            "missing_criteria": missing,
            "rank_position": None,
            "is_tied": False,
            "note": "Ranking unavailable because one or more rubric criteria are missing.",
        }

    weighted_total = sum(weights[k] * float(out_values[k]) for k in weights)
    return {
        "config_version": version,
        "score_out_of_5": round(weighted_total, 2),
        "weights": weights,
        "criteria_values": out_values,
        "data_origin": data_origin,
        "criteria_provenance": prov,
        "missing_criteria": [],
        "rank_position": None,
        "is_tied": False,
        "note": (
            "Illustrative multi-criteria score (NOT predicted ecological success or legality). "
            f"Origin: {data_origin}; provenance: {prov}."
        ),
    }


def rank_options(options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort eligible scored options descending, place unscored/blocked last, and mark ties."""
    ordered = sorted(
        options,
        key=lambda item: (
            item.get("option_score") is not None
            and item["option_score"].get("score_out_of_5") is not None,
            (item.get("option_score") or {}).get("score_out_of_5") or -1.0,
            str(item.get("action_id", "")),
        ),
        reverse=True,
    )

    # Compute competition ranks (1, 2, 2, 4...) and explicit tie indicators.
    score_counts: dict[float, int] = {}
    for item in ordered:
        oscore = item.get("option_score")
        val = oscore.get("score_out_of_5") if isinstance(oscore, dict) else None
        if val is not None:
            rval = round(float(val), 4)
            score_counts[rval] = score_counts.get(rval, 0) + 1

    last_score: float | None = None
    last_rank = 0
    seen_scored = 0
    for item in ordered:
        oscore = item.get("option_score")
        if not isinstance(oscore, dict):
            continue
        val = oscore.get("score_out_of_5")
        if val is None:
            oscore["rank_position"] = None
            oscore["is_tied"] = False
            continue
        seen_scored += 1
        rval = round(float(val), 4)
        if last_score is None or rval != last_score:
            last_rank = seen_scored
            last_score = rval
        oscore["rank_position"] = last_rank
        oscore["is_tied"] = score_counts.get(rval, 0) > 1

    return ordered


def compare_weight_scenarios(
    options: list[dict[str, Any]],
    scenarios: dict[str, dict[str, float]],
    base_cfg: dict[str, Any],
    *,
    criteria_overrides: dict[str, dict[str, float | None]] | None = None,
) -> dict[str, Any]:
    """Compare eligible options across specialist weight scenarios without mutating inputs.

    Hard eligibility gates are strictly preserved: blocked options never receive a score.
    """
    base_version = str(base_cfg.get("version", "ranking-v1"))
    smin = float(base_cfg.get("scale_min", 0.0))
    smax = float(base_cfg.get("scale_max", 5.0))
    scenario_results: dict[str, list[dict[str, Any]]] = {}
    top_option_by_scenario: dict[str, str | None] = {}

    for scenario_name, weights in scenarios.items():
        sc_cfg = {
            "version": f"{base_version}:{scenario_name}",
            "scale_min": smin,
            "scale_max": smax,
            "weights": weights,
        }
        validate_ranking_config(sc_cfg)
        scored_rows: list[dict[str, Any]] = []
        for item in options:
            aid = str(item.get("action_id", ""))
            rid = str(item.get("rule_id", ""))
            orig_score = item.get("option_score") or {}
            override = None
            if criteria_overrides:
                override = criteria_overrides.get(aid) or criteria_overrides.get(rid)
            crit = override if override is not None else orig_score.get("criteria_values")
            if crit is None:
                continue
            gate_passed = item.get("approval_status") != "blocked" and item.get("status") not in {
                "needs_verification",
                "not_eligible",
                "rejected",
            }
            prov = "specialist_scored" if override is not None else orig_score.get("criteria_provenance")
            res = score_option(
                crit,
                sc_cfg,
                data_origin=str(orig_score.get("data_origin", "synthetic_demo")),
                gate_passed=gate_passed,
                criteria_provenance=prov,
            )
            scored_rows.append(
                {
                    "action_id": aid,
                    "rule_id": rid,
                    "title": item.get("title"),
                    "gate_passed": gate_passed,
                    "option_score": res,
                }
            )
        ranked = rank_options(scored_rows)
        scenario_results[scenario_name] = ranked
        top = next(
            (
                r["action_id"]
                for r in ranked
                if (r.get("option_score") or {}).get("score_out_of_5") is not None
            ),
            None,
        )
        top_option_by_scenario[scenario_name] = top

    distinct_tops = {v for v in top_option_by_scenario.values() if v is not None}
    return {
        "base_config_version": base_version,
        "scenarios": scenario_results,
        "top_option_by_scenario": top_option_by_scenario,
        "rank_reversal_detected": len(distinct_tops) > 1,
        "note": (
            "What-if sensitivity analysis compares eligible options under alternative expert weights. "
            "High scores never override hard eligibility gates or imply guaranteed ecological success."
        ),
    }
