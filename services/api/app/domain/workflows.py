"""Server-side state transition matrices and RBAC authorization policies."""

from __future__ import annotations

from app.domain.enums import (
    MonitoringPlanStatus,
    PlanStatus,
    RecommendationStatus,
    ReviewState,
    TaskStatus,
    UserRole,
)

# --- Case Review State Machine ---
CASE_TRANSITIONS: dict[ReviewState, set[ReviewState]] = {
    ReviewState.CANDIDATE: {
        ReviewState.UNDER_REVIEW,
        ReviewState.NEEDS_MORE_EVIDENCE,
        ReviewState.DISMISSED,
    },
    ReviewState.UNDER_REVIEW: {
        ReviewState.NEEDS_MORE_EVIDENCE,
        ReviewState.REVIEWED_DISTURBANCE,
        ReviewState.DISMISSED,
        ReviewState.REFERRED,
    },
    ReviewState.NEEDS_MORE_EVIDENCE: {
        ReviewState.UNDER_REVIEW,
        ReviewState.REVIEWED_DISTURBANCE,
        ReviewState.DISMISSED,
        ReviewState.REFERRED,
    },
    ReviewState.REVIEWED_DISTURBANCE: {
        ReviewState.UNDER_REVIEW,
        ReviewState.NEEDS_MORE_EVIDENCE,
        ReviewState.REFERRED,
        ReviewState.DISMISSED,
    },
    ReviewState.DISMISSED: {
        ReviewState.UNDER_REVIEW,
    },
    ReviewState.REFERRED: {
        ReviewState.UNDER_REVIEW,
        ReviewState.NEEDS_MORE_EVIDENCE,
    },
}

# --- Recommendation Item State Machine ---
RECOMMENDATION_TRANSITIONS: dict[RecommendationStatus, set[RecommendationStatus]] = {
    RecommendationStatus.NOT_ELIGIBLE: {RecommendationStatus.SUPERSEDED},
    RecommendationStatus.NEEDS_VERIFICATION: {
        RecommendationStatus.REVIEWED,
        RecommendationStatus.REJECTED,
        RecommendationStatus.SUPERSEDED,
    },
    RecommendationStatus.DRAFT: {
        RecommendationStatus.REVIEWED,
        RecommendationStatus.APPROVED,
        RecommendationStatus.REJECTED,
        RecommendationStatus.NEEDS_VERIFICATION,
        RecommendationStatus.SUPERSEDED,
    },
    RecommendationStatus.REVIEWED: {
        RecommendationStatus.APPROVED,
        RecommendationStatus.REJECTED,
        RecommendationStatus.NEEDS_VERIFICATION,
        RecommendationStatus.SUPERSEDED,
    },
    RecommendationStatus.APPROVED: {RecommendationStatus.SUPERSEDED},
    RecommendationStatus.REJECTED: {RecommendationStatus.SUPERSEDED},
    RecommendationStatus.SUPERSEDED: set(),
}

# --- Action Task State Machine ---
TASK_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.DRAFT: {
        TaskStatus.APPROVED,
        TaskStatus.REJECTED,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.APPROVED: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.IN_PROGRESS: {
        TaskStatus.SUBMITTED_FOR_VERIFICATION,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.SUBMITTED_FOR_VERIFICATION: {
        TaskStatus.VERIFIED_COMPLETE,
        TaskStatus.REOPENED,
        TaskStatus.REJECTED,
        TaskStatus.BLOCKED,
    },
    TaskStatus.VERIFIED_COMPLETE: {
        TaskStatus.REOPENED,
    },
    TaskStatus.BLOCKED: {
        TaskStatus.DRAFT,
        TaskStatus.APPROVED,
        TaskStatus.IN_PROGRESS,
        TaskStatus.CANCELLED,
    },
    TaskStatus.REOPENED: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.REJECTED: {
        TaskStatus.DRAFT,
        TaskStatus.CANCELLED,
    },
    TaskStatus.CANCELLED: set(),
}

# --- Monitoring Plan State Machine ---
MONITORING_TRANSITIONS: dict[MonitoringPlanStatus, set[MonitoringPlanStatus]] = {
    MonitoringPlanStatus.DRAFT: {
        MonitoringPlanStatus.ACTIVE,
    },
    MonitoringPlanStatus.ACTIVE: {
        MonitoringPlanStatus.DUE_FOR_REVIEW,
        MonitoringPlanStatus.ADAPTIVE_REVISION,
        MonitoringPlanStatus.REOPENED,
    },
    MonitoringPlanStatus.DUE_FOR_REVIEW: {
        MonitoringPlanStatus.ACTIVE,
        MonitoringPlanStatus.COMPLETED,
        MonitoringPlanStatus.ADAPTIVE_REVISION,
        MonitoringPlanStatus.REOPENED,
    },
    MonitoringPlanStatus.ADAPTIVE_REVISION: {
        MonitoringPlanStatus.ACTIVE,
        MonitoringPlanStatus.DUE_FOR_REVIEW,
        MonitoringPlanStatus.REOPENED,
    },
    MonitoringPlanStatus.REOPENED: {
        MonitoringPlanStatus.ACTIVE,
        MonitoringPlanStatus.ADAPTIVE_REVISION,
    },
    MonitoringPlanStatus.COMPLETED: {
        MonitoringPlanStatus.REOPENED,
    },
}

# --- Role Capability Matrix ---
ROLE_PERMISSIONS: dict[UserRole, set[str]] = {
    UserRole.DEMO_VIEWER: {"read_public_demo"},
    UserRole.ANALYST: {
        "read_public_demo",
        "read_cases",
        "create_analysis",
        "review_case",
        "export_evidence",
        "generate_recommendations",
        "create_draft_plan",
        "edit_task",
        "submit_monitoring_observation",
    },
    UserRole.ECOLOGY_SPECIALIST: {
        "read_public_demo",
        "read_cases",
        "review_case",
        "export_evidence",
        "generate_recommendations",
        "approve_recommendation",
        "create_draft_plan",
        "approve_plan",
        "review_monitoring",
        "edit_task",
        "verify_task",
        "submit_field_observation",
        "submit_monitoring_observation",
    },
    UserRole.FIELD_TEAM: {
        "read_public_demo",
        "read_cases",
        "submit_field_observation",
        "edit_task",
        "update_task_execution",
        "submit_monitoring_observation",
    },
    UserRole.LAND_MANAGER: {
        "read_public_demo",
        "read_cases",
        "create_draft_plan",
        "edit_task",
        "update_task_execution",
        "submit_monitoring_observation",
        "export_evidence",
    },
    UserRole.ADMIN: {
        "read_public_demo",
        "read_cases",
        "create_analysis",
        "review_case",
        "export_evidence",
        "generate_recommendations",
        "approve_recommendation",
        "create_draft_plan",
        "approve_plan",
        "edit_task",
        "update_task_execution",
        "verify_task",
        "submit_field_observation",
        "submit_monitoring_observation",
        "review_monitoring",
        "manage_sources",
        "read_audit",
    },
}

PLAN_APPROVER_ROLES = {UserRole.ECOLOGY_SPECIALIST, UserRole.ADMIN}
TASK_EXECUTOR_ROLES = {UserRole.FIELD_TEAM, UserRole.LAND_MANAGER, UserRole.ADMIN}
TASK_VERIFIER_ROLES = {UserRole.ECOLOGY_SPECIALIST, UserRole.ADMIN}


def has_permission(role: UserRole, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def validate_case_transition(current: ReviewState, target: ReviewState) -> bool:
    if current == target:
        return True
    return target in CASE_TRANSITIONS.get(current, set())


def validate_recommendation_transition(
    current: RecommendationStatus, target: RecommendationStatus
) -> bool:
    return target in RECOMMENDATION_TRANSITIONS.get(current, set())


def validate_task_transition(current: TaskStatus, target: TaskStatus) -> bool:
    return target in TASK_TRANSITIONS.get(current, set())


def validate_monitoring_transition(
    current: MonitoringPlanStatus, target: MonitoringPlanStatus
) -> bool:
    return target in MONITORING_TRANSITIONS.get(current, set())


def validate_plan_status_transition(current: PlanStatus, target: PlanStatus) -> bool:
    allowed: dict[PlanStatus, set[PlanStatus]] = {
        PlanStatus.DRAFT: {
            PlanStatus.APPROVED,
            PlanStatus.REJECTED,
            PlanStatus.BLOCKED,
            PlanStatus.STALE,
            PlanStatus.SUPERSEDED,
        },
        PlanStatus.BLOCKED: {
            PlanStatus.DRAFT,
            PlanStatus.APPROVED,
            PlanStatus.REJECTED,
            PlanStatus.STALE,
            PlanStatus.SUPERSEDED,
        },
        PlanStatus.APPROVED: {
            PlanStatus.STALE,
            PlanStatus.SUPERSEDED,
            PlanStatus.BLOCKED,
        },
        PlanStatus.REJECTED: {PlanStatus.DRAFT, PlanStatus.SUPERSEDED},
        PlanStatus.STALE: {PlanStatus.SUPERSEDED, PlanStatus.DRAFT},
        PlanStatus.SUPERSEDED: set(),
    }
    return target in allowed.get(current, set())
