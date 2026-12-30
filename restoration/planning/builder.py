"""Draft recovery plan & baseline indicator generator."""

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
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Build draft RecoveryPlan dict, initial ActionTasks, and baseline MonitoringIndicators."""
    now = datetime.now(UTC)
    plan_id = f"PLAN-{uuid.uuid4().hex[:8].upper()}"
    review_dt = next_review_date or (now.date() + timedelta(days=30))

    prereqs: list[str] = []
    risks: list[str] = []
    for rec in selected_recommendations:
        for p in rec.get("prerequisites", []):
            if p not in prereqs:
                prereqs.append(p)
        for u in (rec.get("uncertainty") or {}).get("reasons", []):
            if u not in risks:
                risks.append(u)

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
        "rejected_alternatives": [],
        "next_review_date": review_dt.isoformat(),
        "warnings": [
            "Draft plan only: requires authorized specialist approval and verified prerequisites before execution."
        ],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }

    tasks: list[dict[str, Any]] = []
    for idx, rec in enumerate(selected_recommendations):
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
                "status": "draft",
                "prerequisites": list(rec.get("prerequisites", [])),
                "prerequisites_satisfied": False,
                "verification_requirement": "; ".join(rec.get("monitoring_indicators", []))
                or "Authorized field verification report",
                "evidence_refs": [],
                "revision": 1,
                "updated_at": now.isoformat(),
            }
        )

    metrics = case.get("metrics_snapshot") or {}
    after_end = (case.get("after_window") or {}).get("end")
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
            "baseline_quality": (
                f"valid_coverage={case.get('valid_coverage_fraction')}"
                if case.get("valid_coverage_fraction") is not None
                else "unknown"
            ),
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
            "baseline_quality": (
                f"valid_coverage={case.get('valid_coverage_fraction')}"
                if case.get("valid_coverage_fraction") is not None
                else "unknown"
            ),
            "target_value": None,
            "cadence": "semi_annual_or_post_event",
            "responsible_role": "land manager / remediation coordinator",
            "recurrence_flagged": False,
            "reviewer_status": "pending_specialist_target",
        },
    ]
    return plan_dict, tasks, indicators
