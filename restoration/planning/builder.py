"""Draft recovery plan, task gating, revisioning, and baseline indicator generator."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any


def build_draft_plan_artifacts(
    case: dict[str, Any],
    selected_recommendations: list[dict[str, Any]],
    title: str,
    objectives: str,
    author_id: str,
    author_role: str,
    next_review_date: date | None = None,
    all_recommendations: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Build draft RecoveryPlan dict, gated ActionTasks, and baseline MonitoringIndicators.

    Tasks linked to recommendations whose status is 'needs_verification' start with
    status='blocked' so specialist plan approval cannot silently clear missing prerequisites.
    """
    now = datetime.now(UTC)
    plan_id = f"PLAN-{uuid.uuid4().hex[:8].upper()}"
    review_dt = next_review_date or (now.date() + timedelta(days=30))
    selected_ids = {str(r.get("action_id")) for r in selected_recommendations}

    prereqs: list[str] = []
    risks: list[str] = []
    for rec in selected_recommendations:
        for p in rec.get("prerequisites", []):
            if p not in prereqs:
                prereqs.append(p)
        for u in (rec.get("uncertainty") or {}).get("reasons", []):
            if u not in risks:
                risks.append(u)

    rejected_alternatives: list[dict[str, str]] = []
    if all_recommendations:
        for rec in all_recommendations:
            aid = str(rec.get("action_id", ""))
            st = str(rec.get("status", ""))
            if st in {"rejected", "not_eligible"}:
                rejected_alternatives.append(
                    {
                        "action_id": aid,
                        "title": str(rec.get("title", aid)),
                        "status": st,
                        "reason": str(
                            rec.get("specialist_note")
                            or ", ".join((rec.get("uncertainty") or {}).get("reasons") or [])
                            or f"Excluded due to status '{st}'."
                        ),
                    }
                )
            elif aid and aid not in selected_ids:
                rejected_alternatives.append(
                    {
                        "action_id": aid,
                        "title": str(rec.get("title", aid)),
                        "status": "not_selected",
                        "reason": str(rec.get("specialist_note") or "Not selected for this draft plan."),
                    }
                )

    plan_warnings = [
        "Draft plan only: requires authorized specialist approval and verified prerequisites before execution."
    ]
    blocked_count = sum(1 for r in selected_recommendations if r.get("status") == "needs_verification")
    if blocked_count:
        plan_warnings.append(
            f"{blocked_count} task(s) start as 'blocked' until missing ecological/engineering/lab prerequisites are verified."
        )

    plan_dict: dict[str, Any] = {
        "plan_id": plan_id,
        "revision": 1,
        "case_id": case["case_id"],
        "case_revision": int(case.get("revision", 1)),
        "recommendation_ids": [r["action_id"] for r in selected_recommendations],
        "title": title,
        "objectives": objectives,
        "data_origin": case.get("origin", "unknown"),
        "status": "draft",
        "monitoring_status": "draft",
        "author_id": author_id,
        "author_role": author_role,
        "approved_by": None,
        "approval_timestamp": None,
        "prerequisites": prereqs or ["Authorized site access and specialist review"],
        "unresolved_risks": risks or ["Field evidence pending verification"],
        "rejected_alternatives": rejected_alternatives,
        "next_review_date": review_dt.isoformat(),
        "warnings": plan_warnings,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }

    tasks: list[dict[str, Any]] = []
    for idx, rec in enumerate(selected_recommendations):
        is_blocked = rec.get("status") == "needs_verification" or rec.get("approval_status") == "blocked"
        ver_req = "; ".join(rec.get("monitoring_indicators", [])) or "Authorized field verification report"
        if is_blocked:
            missing_txt = "; ".join((rec.get("uncertainty") or {}).get("reasons") or ["missing prerequisites"])
            ver_req = f"BLOCKED ({missing_txt}) — {ver_req}"
        tasks.append(
            {
                "task_id": f"TASK-{uuid.uuid4().hex[:8].upper()}",
                "plan_id": plan_id,
                "plan_revision": 1,
                "title": rec["title"],
                "category": rec.get("category", "verification"),
                "responsible_role": rec.get("responsible_role", "environmental specialist"),
                "owner_name": None,
                "due_date": (review_dt + timedelta(days=14 * idx)).isoformat(),
                "review_date": review_dt.isoformat(),
                "status": "blocked" if is_blocked else "draft",
                "prerequisites": list(rec.get("prerequisites", [])),
                "prerequisites_satisfied": False,
                "verification_requirement": ver_req[:500],
                "evidence_refs": list(rec.get("evidence_ids", [])),
                "revision": 1,
                "updated_at": now.isoformat(),
            }
        )

    metrics = case.get("metrics_snapshot") or {}
    after_end = (case.get("after_window") or {}).get("end")
    cov_quality = (
        f"valid_coverage={case.get('valid_coverage_fraction')}"
        if case.get("valid_coverage_fraction") is not None
        else "unknown"
    )
    indicators: list[dict[str, Any]] = [
        {
            "indicator_id": f"IND-{uuid.uuid4().hex[:8].upper()}",
            "plan_id": plan_id,
            "name": "Same-season NDVI (candidate footprint mean)",
            "category": "vegetation",
            "unit": "ndvi_unitless",
            "method": "Sentinel-2 L2A matched-season median composite (20 m grid, SCL masked)",
            "baseline_date": after_end,
            "baseline_value": metrics.get("after_mean_ndvi"),
            "baseline_quality": cov_quality,
            "target_value": None,  # Nullable until approved by specialist
            "cadence": "annual_same_season_dry_window",
            "responsible_role": "monitoring team / analyst",
            "recurrence_flagged": False,
            "reviewer_status": "pending_specialist_target",
        },
        {
            "indicator_id": f"IND-{uuid.uuid4().hex[:8].upper()}",
            "plan_id": plan_id,
            "name": "Changed / exposed surface area",
            "category": "soil_and_cover",
            "unit": "ha",
            "method": f"Baseline spectral mask on {case.get('measurement_crs') or 'projected CRS'}",
            "baseline_date": after_end,
            "baseline_value": case.get("changed_area_ha"),
            "baseline_quality": cov_quality,
            "target_value": None,
            "cadence": "semi_annual_or_post_event",
            "responsible_role": "land manager / remediation coordinator",
            "recurrence_flagged": False,
            "reviewer_status": "pending_specialist_target",
        },
        {
            "indicator_id": f"IND-{uuid.uuid4().hex[:8].upper()}",
            "plan_id": plan_id,
            "name": "Valid observation coverage fraction",
            "category": "observation_quality",
            "unit": "fraction",
            "method": "SCL cloud/shadow/nodata mask with pixel dilation",
            "baseline_date": after_end,
            "baseline_value": case.get("valid_coverage_fraction"),
            "baseline_quality": cov_quality,
            "target_value": None,
            "cadence": "per_monitoring_check",
            "responsible_role": "monitoring team / analyst",
            "recurrence_flagged": False,
            "reviewer_status": "pending_specialist_target",
        },
    ]
    if metrics.get("mean_delta_bsi") is not None:
        indicators.append(
            {
                "indicator_id": f"IND-{uuid.uuid4().hex[:8].upper()}",
                "plan_id": plan_id,
                "name": "Same-season delta BSI (bare-soil exposure proxy)",
                "category": "soil_and_cover",
                "unit": "index_delta",
                "method": "Sentinel-2 L2A matched-season median composite BSI delta (20 m grid, SCL masked)",
                "baseline_date": after_end,
                "baseline_value": metrics.get("mean_delta_bsi"),
                "baseline_quality": cov_quality,
                "target_value": None,
                "cadence": "annual_same_season_dry_window",
                "responsible_role": "monitoring team / analyst",
                "recurrence_flagged": False,
                "reviewer_status": "pending_specialist_target",
            }
        )
    return plan_dict, tasks, indicators


def build_plan_revision(
    previous_plan: dict[str, Any],
    *,
    reason: str,
    author_id: str,
    author_role: str,
    updates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce a new draft revision dict superseding previous_plan without mutating history."""
    now = datetime.now(UTC)
    rev = int(previous_plan.get("revision", 1)) + 1
    new_plan = dict(previous_plan)
    new_plan.update(updates or {})
    new_plan["plan_id"] = f"PLAN-{uuid.uuid4().hex[:8].upper()}"
    new_plan["revision"] = rev
    new_plan["status"] = "draft"
    new_plan["monitoring_status"] = "draft"
    new_plan["approved_by"] = None
    new_plan["approval_timestamp"] = None
    new_plan["author_id"] = author_id
    new_plan["author_role"] = author_role
    new_plan["supersedes_plan_id"] = previous_plan.get("plan_id")
    new_plan["revision_reason"] = reason
    new_plan["created_at"] = now.isoformat()
    new_plan["updated_at"] = now.isoformat()
    return new_plan
