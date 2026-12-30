"""Shared domain enumerations for TerraShield 2.0.

All state machines keep detection, verification, legality, recommendation,
and execution strictly separate as required by the Master Brief.
"""

from enum import StrEnum


class DataOrigin(StrEnum):
    OBSERVED_PUBLIC = "observed_public"
    OBSERVED_AUTHORIZED = "observed_authorized"
    DERIVED = "derived"
    SYNTHETIC_DEMO = "synthetic_demo"
    UNKNOWN = "unknown"


class UserRole(StrEnum):
    DEMO_VIEWER = "demo_viewer"
    ANALYST = "analyst"
    ECOLOGY_SPECIALIST = "ecology_specialist"
    FIELD_TEAM = "field_team"
    LAND_MANAGER = "land_manager"
    ADMIN = "admin"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CandidateType(StrEnum):
    MINE_CANDIDATE = "mine_candidate"
    FOREST_DISTURBANCE = "forest_disturbance"
    VEGETATION_DISTURBANCE = "vegetation_disturbance"
    WATER_DISTURBANCE = "water_disturbance"
    WASTE_SITE_CANDIDATE = "waste_site_candidate"
    HARD_NEGATIVE_CONTROL = "hard_negative_control"


class ReviewState(StrEnum):
    CANDIDATE = "candidate"
    UNDER_REVIEW = "under_review"
    NEEDS_MORE_EVIDENCE = "needs_more_evidence"
    REVIEWED_DISTURBANCE = "reviewed_disturbance"
    DISMISSED = "dismissed"
    REFERRED = "referred"


class BoundaryStatus(StrEnum):
    KNOWN_INTERSECTION = "known_intersection"
    KNOWN_NO_INTERSECTION = "known_no_intersection"
    UNAVAILABLE = "unavailable"
    SYNTHETIC_DEMO = "synthetic_demo"
    STALE_OR_UNCERTAIN = "stale_or_uncertain"


class FeatureAvailability(StrEnum):
    KNOWN = "known"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"
    STALE = "stale"
    SYNTHETIC = "synthetic"


class RecommendationStatus(StrEnum):
    NOT_ELIGIBLE = "not_eligible"
    NEEDS_VERIFICATION = "needs_verification"
    DRAFT = "draft"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class PlanStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"
    BLOCKED = "blocked"
    STALE = "stale"
    SUPERSEDED = "superseded"


class TaskStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    IN_PROGRESS = "in_progress"
    SUBMITTED_FOR_VERIFICATION = "submitted_for_verification"
    VERIFIED_COMPLETE = "verified_complete"
    REJECTED = "rejected"
    BLOCKED = "blocked"
    REOPENED = "reopened"
    CANCELLED = "cancelled"


class MonitoringPlanStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    DUE_FOR_REVIEW = "due_for_review"
    COMPLETED = "completed"
    ADAPTIVE_REVISION = "adaptive_revision"
    REOPENED = "reopened"


class ComparabilityStatus(StrEnum):
    COMPARABLE = "comparable"
    NON_COMPARABLE = "non_comparable"
    INSUFFICIENT_COVERAGE = "insufficient_coverage"
    SYNTHETIC_FIXTURE = "synthetic_fixture"
    UNKNOWN = "unknown"


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    FAILED = "failed"
    NOT_CHECKED = "not_checked"
    PENDING_REVIEW = "pending_review"
