"""Shared Pydantic v2 domain and API contracts for TerraShield 2.0."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.enums import (
    BoundaryStatus,
    CandidateType,
    ComparabilityStatus,
    DataOrigin,
    FeatureAvailability,
    JobStatus,
    MonitoringPlanStatus,
    PlanStatus,
    RecommendationStatus,
    ReviewState,
    TaskStatus,
    UserRole,
    VerificationStatus,
)


class ErrorEnvelope(BaseModel):
    code: str
    message: str
    request_id: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class DateWindow(BaseModel):
    start: date
    end: date

    @model_validator(mode="after")
    def validate_range(self) -> DateWindow:
        if self.end < self.start:
            raise ValueError("Window end date must be on or after start date.")
        return self


class GeoJSONPolygon(BaseModel):
    type: Literal["Polygon", "MultiPolygon"]
    coordinates: list[Any]

    @field_validator("coordinates")
    @classmethod
    def check_non_empty(cls, v: list[Any]) -> list[Any]:
        if not v:
            raise ValueError("GeoJSON coordinates must not be empty.")
        return v


class AnalysisOptions(BaseModel):
    max_scene_cloud_percent: float = Field(default=20.0, ge=0.0, le=100.0)
    target_resolution_m: int = Field(default=20, ge=10, le=60)
    cloud_dilation_pixels: int = Field(default=1, ge=0, le=5)
    min_component_pixels: int = Field(default=4, ge=1, le=500)


class AnalysisRequest(BaseModel):
    aoi: GeoJSONPolygon
    before: DateWindow
    after: DateWindow
    provider: Literal["local_demo", "earth_search_stac"] = "local_demo"
    analysis_types: list[Literal["mine_candidate", "forest_disturbance"]] = Field(
        default_factory=lambda: ["mine_candidate", "forest_disturbance"], min_length=1
    )
    pipeline_version: str = "baseline-v1"
    site_label: str | None = Field(default=None, max_length=160)
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


class AnalysisJobResponse(BaseModel):
    job_id: str
    status: JobStatus
    stage: str
    progress: float | None = Field(default=None, ge=0.0, le=1.0)
    created_at: datetime
    updated_at: datetime | None = None
    completed_at: datetime | None = None
    provider: str = "local_demo"
    data_origin: DataOrigin = DataOrigin.UNKNOWN
    source_scene_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    case_ids: list[str] = Field(default_factory=list)
    links: dict[str, str] = Field(default_factory=dict)


class SceneDescriptor(BaseModel):
    provider: str
    collection: str
    item_id: str
    acquired_at: datetime
    bbox: list[float]
    geometry: dict[str, Any]
    epsg: int | None = None
    cloud_cover_percent: float | None = None
    processing_baseline: str | None = None
    processing_level: str = "L2A"
    native_resolution_m: dict[str, int] = Field(default_factory=dict)
    assets: dict[str, dict[str, Any]] = Field(default_factory=dict)
    license: str | None = None
    data_origin: DataOrigin = DataOrigin.OBSERVED_PUBLIC
    cache_state: Literal["cached_local", "remote_available", "unavailable"] = "remote_available"
    retrieved_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)


class SceneSearchRequest(BaseModel):
    aoi: GeoJSONPolygon
    before: DateWindow
    after: DateWindow
    provider: Literal["local_demo", "earth_search_stac"] = "local_demo"
    max_cloud_percent: float = Field(default=20.0, ge=0.0, le=100.0)
    limit: int = Field(default=5, ge=1, le=10)


class ConfidenceInfo(BaseModel):
    value: float | None = Field(default=None, ge=0.0, le=1.0)
    type: str = "not_evaluated"
    calibrated: bool = False
    note: str = "Not a probability of illegality or crime."


class PriorityComponent(BaseModel):
    name: str
    raw_value: float | None = None
    unit: str | None = None
    normalized: float | None = None
    weight: float
    contribution: float | None = None
    status: FeatureAvailability = FeatureAvailability.UNKNOWN
    note: str | None = None


class PriorityInfo(BaseModel):
    value: float | None = Field(default=None, ge=0.0, le=1.0)
    level: Literal["not_evaluated", "low_review", "elevated_review", "high_review"] = (
        "not_evaluated"
    )
    method: str = "not_evaluated"
    feature_coverage_fraction: float | None = None
    components: list[PriorityComponent] = Field(default_factory=list)
    missing_features: list[str] = Field(default_factory=list)
    disclaimer: str = "Review-priority heuristic only; not a crime score."


class BoundaryEvidence(BaseModel):
    status: BoundaryStatus = BoundaryStatus.UNAVAILABLE
    layer_id: str | None = None
    source_id: str | None = None
    as_of: str | None = None
    synthetic: bool = False
    overlap_area_ha: float | None = None
    overlap_fraction: float | None = None
    distance_to_boundary_m: float | None = None
    measurement_crs: str | None = None
    note: str = "Boundary overlay is not an authorization or legality determination."


class ArtifactInfo(BaseModel):
    artifact_id: str
    kind: str
    case_id: str | None = None
    job_id: str | None = None
    filename: str
    mime_type: str
    bytes_size: int
    sha256: str
    crs: str | None = None
    resolution_m: float | None = None
    data_origin: DataOrigin
    source_refs: list[str] = Field(default_factory=list)
    license: str | None = None
    generated_at: datetime
    download_url: str


class ContextFeature(BaseModel):
    feature_id: str
    receptor: str
    name: str
    value: float | str | bool | None = None
    unit: str | None = None
    method: str
    source_ids: list[str] = Field(default_factory=list)
    observed_date: str | None = None
    status: FeatureAvailability
    uncertainty: str
    interpretation_limit: str


class CaseSummary(BaseModel):
    case_id: str
    revision: int
    site_label: str
    origin: DataOrigin
    candidate_type: CandidateType
    before_window: DateWindow
    after_window: DateWindow
    changed_area_ha: float | None = None
    valid_coverage_fraction: float | None = None
    confidence: ConfidenceInfo
    priority: PriorityInfo
    boundary: BoundaryEvidence
    review_state: ReviewState
    recommendation_status: RecommendationStatus = RecommendationStatus.NEEDS_VERIFICATION
    updated_at: datetime
    warnings: list[str] = Field(default_factory=list)


class CaseDetail(CaseSummary):
    analysis_job_id: str
    geometry: dict[str, Any] | None = None
    measurement_crs: str | None = None
    source_scene_ids: list[str] = Field(default_factory=list)
    effective_grid_resolution_m: int = 20
    native_band_resolution_m: dict[str, int] = Field(
        default_factory=lambda: {"B02": 10, "B03": 10, "B04": 10, "B08": 10, "B11": 20, "B12": 20}
    )
    algorithm_version: str = "baseline-v1"
    model_id: str | None = None
    persistence_status: str = "unavailable_single_pair"
    evidence_artifact_ids: list[str] = Field(default_factory=list)
    context_summary: list[ContextFeature] = Field(default_factory=list)
    metrics_snapshot: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    notes: str | None = None


class ReviewRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    target_state: ReviewState
    reason: str = Field(min_length=3, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)


class ReviewEvent(BaseModel):
    review_id: str
    case_id: str
    case_revision: int
    actor_id: str
    actor_role: UserRole
    previous_state: ReviewState
    new_state: ReviewState
    reason: str
    evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    created_at: datetime


class FieldObservationCreate(BaseModel):
    observation_type: str = Field(min_length=2, max_length=120)
    consent_confirmed: bool
    access_scope: Literal["restricted_team", "internal_review", "public_demo"] = "restricted_team"
    measurement_value: float | str | None = None
    unit: str | None = None
    method: str = Field(min_length=2, max_length=200)
    notes: str = Field(default="", max_length=2000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    observed_at: datetime | None = None

    @model_validator(mode="after")
    def require_consent(self) -> FieldObservationCreate:
        if not self.consent_confirmed:
            raise ValueError("Informed consent and authorization must be confirmed.")
        return self


class FieldObservation(BaseModel):
    observation_id: str
    case_id: str
    actor_id: str
    actor_role: UserRole
    observation_type: str
    consent_confirmed: bool
    access_scope: str
    measurement_value: float | str | None = None
    unit: str | None = None
    method: str
    notes: str
    latitude: float | None = None
    longitude: float | None = None
    observed_at: datetime
    verification_status: VerificationStatus = VerificationStatus.PENDING_REVIEW
    data_origin: DataOrigin = DataOrigin.OBSERVED_AUTHORIZED
    created_at: datetime


class SourceReference(BaseModel):
    source_id: str
    locator: str
    version: str
    title: str | None = None
    verification_status: str | None = None


class SourceRegistryRecord(BaseModel):
    source_id: str
    type: str
    provider: str
    title: str
    url: str
    version: str
    published_date: str | None = None
    checked_date: str
    scope: str
    jurisdiction: str | None = None
    resolution_or_scale: str | None = None
    license: str
    permitted_use: str
    redistribution: str
    attribution: str
    verification_status: str
    notes: str | None = None


class UncertaintyInfo(BaseModel):
    level: Literal["low", "medium", "high", "unknown"]
    reasons: list[str] = Field(default_factory=list)


class RankingBreakdown(BaseModel):
    config_version: str
    score_out_of_5: float | None = None
    weights: dict[str, float] = Field(default_factory=dict)
    criteria_values: dict[str, float | None] = Field(default_factory=dict)
    data_origin: DataOrigin = DataOrigin.DERIVED
    criteria_provenance: str | None = None
    missing_criteria: list[str] = Field(default_factory=list)
    rank_position: int | None = None
    is_tied: bool = False
    note: str = "Illustrative heuristic ranking; not a predicted ecological outcome."


class RecommendationItem(BaseModel):
    action_id: str
    rule_id: str
    category: str
    title: str
    status: RecommendationStatus
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)
    source_refs: list[SourceReference] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    required_data: list[str] = Field(default_factory=list)
    contraindications: list[str] = Field(default_factory=list)
    responsible_role: str
    review_priority: str
    uncertainty: UncertaintyInfo
    option_score: RankingBreakdown | None = None
    monitoring_indicators: list[str] = Field(default_factory=list)
    approval_required: bool = True
    approval_status: Literal["pending", "approved", "rejected", "blocked"] = "pending"
    revision: int = 1
    specialist_note: str | None = None


class RecommendationSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    rec_set_id: str
    case_id: str
    case_revision: int
    data_origin: DataOrigin
    decision_status: RecommendationStatus
    rule_version: str
    mode: Literal["rules", "rules_plus_bm25", "rag_optional"] = "rules_plus_bm25"
    gate_trace: list[dict[str, Any]] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    what_to_check_next: list[dict[str, str]] = Field(default_factory=list)
    impact_summary: dict[str, int] = Field(default_factory=dict)
    recommendations: list[RecommendationItem] = Field(default_factory=list)
    knowledge_warnings: list[str] = Field(default_factory=list)
    rag_metadata: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    generated_at: datetime


class RecommendationReviewRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    decision: Literal["approve", "reject", "request_data"]
    reason: str = Field(min_length=3, max_length=2000)


class ActionTask(BaseModel):
    task_id: str
    plan_id: str
    plan_revision: int
    title: str
    category: str
    responsible_role: str
    owner_name: str | None = None
    due_date: date | None = None
    review_date: date | None = None
    status: TaskStatus = TaskStatus.DRAFT
    prerequisites: list[str] = Field(default_factory=list)
    prerequisites_satisfied: bool = False
    verification_requirement: str = ""
    evidence_refs: list[str] = Field(default_factory=list)
    revision: int = 1
    updated_at: datetime


class MonitoringObservation(BaseModel):
    obs_id: str
    indicator_id: str
    plan_id: str
    observed_at: datetime
    value: float | None = None
    unit: str
    method: str
    valid_coverage_fraction: float | None = None
    source_ref: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    comparability: ComparabilityStatus
    data_origin: DataOrigin
    verification_status: VerificationStatus = VerificationStatus.PENDING_REVIEW
    notes: str = ""
    created_at: datetime


class MonitoringIndicator(BaseModel):
    indicator_id: str
    plan_id: str
    name: str
    category: str
    unit: str
    method: str
    baseline_date: str | None = None
    baseline_value: float | None = None
    baseline_quality: str | None = None
    target_value: float | None = None
    cadence: str
    responsible_role: str
    latest_observation: MonitoringObservation | None = None
    observations: list[MonitoringObservation] = Field(default_factory=list)
    recurrence_flagged: bool = False
    reviewer_status: str = "pending_baseline"


class RecoveryPlan(BaseModel):
    plan_id: str
    revision: int
    case_id: str
    case_revision: int
    rec_set_id: str | None = None
    recommendation_ids: list[str] = Field(default_factory=list)
    title: str
    objectives: str
    data_origin: DataOrigin
    status: PlanStatus = PlanStatus.DRAFT
    monitoring_status: MonitoringPlanStatus = MonitoringPlanStatus.DRAFT
    author_id: str
    author_role: UserRole
    approved_by: str | None = None
    approval_timestamp: datetime | None = None
    prerequisites: list[str] = Field(default_factory=list)
    unresolved_risks: list[str] = Field(default_factory=list)
    rejected_alternatives: list[dict[str, str]] = Field(default_factory=list)
    next_review_date: date | None = None
    tasks: list[ActionTask] = Field(default_factory=list)
    indicators: list[MonitoringIndicator] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PlanCreateRequest(BaseModel):
    rec_set_id: str | None = None
    recommendation_ids: list[str] = Field(default_factory=list)
    title: str = Field(min_length=3, max_length=200)
    objectives: str = Field(min_length=5, max_length=2000)
    next_review_date: date | None = None


class PlanPatchRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=3, max_length=200)
    objectives: str | None = Field(default=None, min_length=5, max_length=2000)
    next_review_date: date | None = None
    unresolved_risks: list[str] | None = None


class PlanReviewRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    decision: Literal["approve", "reject", "request_changes"]
    reason: str = Field(min_length=3, max_length=2000)
    prerequisites_verified: bool = False


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(default="verification", max_length=80)
    responsible_role: str = Field(min_length=2, max_length=100)
    owner_name: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    prerequisites: list[str] = Field(default_factory=list)
    verification_requirement: str = Field(default="", max_length=500)


class TaskPatchRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    target_status: TaskStatus | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    prerequisites_satisfied: bool | None = None
    evidence_refs: list[str] | None = None
    reason: str = Field(default="Task updated", max_length=1000)


class MonitoringObservationCreate(BaseModel):
    indicator_id: str
    observed_at: datetime
    value: float | None = None
    unit: str = Field(min_length=1, max_length=60)
    method: str = Field(min_length=2, max_length=200)
    valid_coverage_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    source_ref: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    data_origin: DataOrigin = DataOrigin.OBSERVED_AUTHORIZED
    notes: str = Field(default="", max_length=1000)
    # Optional recurrence check delta (same-season vegetation loss proxy)
    ndvi_delta_vs_baseline: float | None = None


class MonitoringReviewRequest(BaseModel):
    target_status: MonitoringPlanStatus
    reason: str = Field(min_length=3, max_length=2000)
    criteria_verified: bool = False


class AuditEvent(BaseModel):
    event_id: str
    entity_type: str
    entity_id: str
    entity_version: int
    actor_id: str
    actor_role: str
    action: str
    previous_state: str | None = None
    new_state: str | None = None
    reason: str | None = None
    payload_sha256: str
    previous_event_hash: str | None = None
    event_hash: str
    correlation_id: str | None = None
    created_at: datetime


class EvidenceBundleInfo(BaseModel):
    bundle_id: str
    case_id: str
    case_revision: int
    data_origin: DataOrigin
    artifact_id: str
    manifest_sha256: str
    signature_present: bool = False
    signature_key_id: str | None = None
    verification_status: VerificationStatus = VerificationStatus.NOT_CHECKED
    file_count: int
    created_at: datetime
    download_url: str


class EvidenceVerificationResult(BaseModel):
    bundle_id: str
    verified: bool
    status: VerificationStatus
    checked_files: int
    mismatched_files: list[str] = Field(default_factory=list)
    missing_files: list[str] = Field(default_factory=list)
    unexpected_files: list[str] = Field(default_factory=list)
    rejected_paths: list[str] = Field(default_factory=list)
    signature_checked: bool = False
    signature_valid: bool | None = None
    manifest_sha256_computed: str | None = None
    disclaimer: str = (
        "SHA-256 verification confirms byte integrity relative to the recorded manifest; "
        "it does not establish legal guilt, source authenticity, or court admissibility."
    )
    checked_at: datetime


class DemoSiteInfo(BaseModel):
    site_id: str
    label: str
    region: str
    data_origin: DataOrigin
    description: str
    bbox: list[float]
    aoi_geojson: dict[str, Any]
    recommended_before: DateWindow
    recommended_after: DateWindow
    monitoring_followup: DateWindow | None = None
    cached_scene_ids: list[str] = Field(default_factory=list)
    boundary_note: str
