/**
 * Shared TypeScript contracts aligned with docs/openapi.json (35 paths / 40 ops)
 * and services/api/app/domain/{enums,schemas}.py.
 */

export type DataOrigin =
  | "observed_public"
  | "observed_authorized"
  | "derived"
  | "synthetic_demo"
  | "unknown";

export type UserRole =
  | "demo_viewer"
  | "analyst"
  | "ecology_specialist"
  | "field_team"
  | "land_manager"
  | "admin";

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export type CandidateType =
  | "mine_candidate"
  | "forest_disturbance"
  | "vegetation_disturbance"
  | "water_disturbance"
  | "waste_site_candidate"
  | "hard_negative_control";

export type ReviewState =
  | "candidate"
  | "under_review"
  | "needs_more_evidence"
  | "reviewed_disturbance"
  | "dismissed"
  | "referred";

export type BoundaryStatus =
  | "known_intersection"
  | "known_no_intersection"
  | "unavailable"
  | "synthetic_demo"
  | "stale_or_uncertain";

export type FeatureAvailability =
  | "known"
  | "unknown"
  | "not_applicable"
  | "stale"
  | "synthetic";

export type RecommendationStatus =
  | "not_eligible"
  | "needs_verification"
  | "draft"
  | "reviewed"
  | "approved"
  | "rejected"
  | "superseded";

export type PlanStatus =
  | "draft"
  | "approved"
  | "rejected"
  | "blocked"
  | "stale"
  | "superseded";

export type TaskStatus =
  | "draft"
  | "approved"
  | "in_progress"
  | "submitted_for_verification"
  | "verified_complete"
  | "rejected"
  | "blocked"
  | "reopened"
  | "cancelled";

export type MonitoringPlanStatus =
  | "draft"
  | "active"
  | "due_for_review"
  | "completed"
  | "adaptive_revision"
  | "reopened";

export type ComparabilityStatus =
  | "comparable"
  | "non_comparable"
  | "insufficient_coverage"
  | "synthetic_fixture"
  | "unknown";

export type VerificationStatus =
  | "verified"
  | "failed"
  | "not_checked"
  | "pending_review";

export interface ErrorEnvelope {
  code: string;
  message: string;
  request_id: string;
  retryable: boolean;
  details: Record<string, unknown>;
}

export interface DateWindow {
  start: string;
  end: string;
}

export interface GeoJSONPolygon {
  type: "Polygon" | "MultiPolygon";
  coordinates: unknown[];
}

export interface PublicConfig {
  app_name: string;
  tagline: string;
  app_mode: string;
  recommendation_mode: string;
  llm_enabled: boolean;
  evidence_signing_enabled: boolean;
  demo_auth_enabled: boolean;
  limits: {
    max_aoi_km2: number;
    max_scenes_per_window: number;
    max_window_days: number;
    max_job_workers: number;
    max_upload_bytes: number;
    rate_limit_requests_per_minute?: number;
  };
  supported_analysis_types: string[];
  disclaimer: string;
  ml_status: {
    active_model: string;
    is_trained_model: boolean;
    calibrated: boolean;
  };
}

export interface ReadinessInfo {
  status: string;
  demo_sites_count?: number;
  rules_loaded?: number;
  migrations_applied?: string[];
  [key: string]: unknown;
}

export interface SourceRegistryRecord {
  source_id: string;
  type: string;
  provider: string;
  title: string;
  url: string;
  version: string;
  published_date: string | null;
  checked_date: string;
  scope: string;
  jurisdiction: string | null;
  resolution_or_scale: string | null;
  license: string;
  permitted_use: string;
  redistribution: string;
  attribution: string;
  verification_status: string;
  notes: string | null;
}

export interface DemoSiteInfo {
  site_id: string;
  label: string;
  region: string;
  data_origin: DataOrigin;
  description: string;
  bbox: number[];
  aoi_geojson: GeoJSONPolygon;
  recommended_before: DateWindow;
  recommended_after: DateWindow;
  monitoring_followup: DateWindow | null;
  cached_scene_ids: string[];
  boundary_note: string;
}

export interface SceneDescriptor {
  provider: string;
  collection: string;
  item_id: string;
  acquired_at: string;
  bbox: number[];
  geometry: Record<string, unknown>;
  epsg: number | null;
  cloud_cover_percent: number | null;
  processing_baseline: string | null;
  processing_level: string;
  native_resolution_m: Record<string, number>;
  assets: Record<string, Record<string, unknown>>;
  license: string | null;
  data_origin: DataOrigin;
  cache_state: "cached_local" | "remote_available" | "unavailable";
  retrieved_at: string | null;
  notes: string[];
}

export interface SceneSearchResponse {
  provider: string;
  before_scenes: SceneDescriptor[];
  after_scenes: SceneDescriptor[];
}

export interface AnalysisRequest {
  aoi: GeoJSONPolygon;
  before: DateWindow;
  after: DateWindow;
  provider: "local_demo" | "earth_search_stac";
  analysis_types: Array<"mine_candidate" | "forest_disturbance">;
  pipeline_version: string;
  site_label?: string | null;
  options?: {
    max_scene_cloud_percent: number;
    target_resolution_m: number;
    cloud_dilation_pixels: number;
    min_component_pixels: number;
  };
}

export interface AnalysisJobResponse {
  job_id: string;
  status: JobStatus;
  stage: string;
  progress: number | null;
  created_at: string;
  updated_at: string | null;
  completed_at: string | null;
  provider: string;
  data_origin: DataOrigin;
  source_scene_ids: string[];
  warnings: string[];
  error_code: string | null;
  error_message: string | null;
  case_ids: string[];
  links: Record<string, string>;
}

export interface ArtifactInfo {
  artifact_id: string;
  kind: string;
  case_id: string | null;
  job_id: string | null;
  filename: string;
  mime_type: string;
  bytes_size: number;
  sha256: string;
  crs: string | null;
  resolution_m: number | null;
  data_origin: DataOrigin;
  source_refs: string[];
  license: string | null;
  generated_at: string;
  download_url: string;
}

export interface AnalysisResultsResponse {
  job: AnalysisJobResponse;
  result_summary: Record<string, unknown>;
  case_ids: string[];
  artifacts: ArtifactInfo[];
}

export interface PriorityComponent {
  name: string;
  raw_value: number | null;
  unit: string | null;
  normalized: number | null;
  weight: number;
  contribution: number | null;
  status: FeatureAvailability;
  note: string | null;
}

export interface BoundaryEvidence {
  status: BoundaryStatus;
  layer_id: string | null;
  source_id: string | null;
  as_of: string | null;
  synthetic: boolean;
  overlap_area_ha: number | null;
  overlap_fraction: number | null;
  distance_to_boundary_m: number | null;
  measurement_crs: string | null;
  note: string;
}

export interface ContextFeature {
  feature_id: string;
  receptor: string;
  name: string;
  value: number | string | boolean | null;
  unit: string | null;
  method: string;
  source_ids: string[];
  observed_date: string | null;
  status: FeatureAvailability;
  uncertainty: string;
  interpretation_limit: string;
}

export interface ReceptorOverlay {
  layer_id: string;
  layer_type?: string;
  category?: string;
  status?: string;
  source_id?: string | null;
  as_of?: string | null;
  synthetic?: boolean;
  stale?: boolean;
  redistribution_allowed?: boolean;
  distance_m?: number | null;
  min_distance_m?: number | null;
  overlap_area_ha?: number | null;
  overlap_fraction?: number | null;
  measurement_crs?: string | null;
  note?: string;
}

export interface WhatToCheckItem {
  item: string;
  receptor: string;
  priority: string;
  responsible_role: string;
  reason: string;
}

export interface CaseSummary {
  case_id: string;
  revision: number;
  site_label: string;
  origin: DataOrigin;
  candidate_type: string;
  before_window: DateWindow;
  after_window: DateWindow;
  changed_area_ha: number | null;
  valid_coverage_fraction: number | null;
  confidence: {
    value: number | null;
    type: string;
    calibrated: boolean;
    note: string;
  };
  priority: {
    value: number | null;
    level: string;
    method: string;
    feature_coverage_fraction?: number | null;
    components?: PriorityComponent[];
    missing_features?: string[];
    disclaimer: string;
  };
  boundary: BoundaryEvidence;
  review_state: ReviewState;
  recommendation_status: string;
  updated_at: string;
  warnings: string[];
}

export interface CaseDetail extends CaseSummary {
  analysis_job_id: string;
  geometry: GeoJSONPolygon | null;
  measurement_crs: string | null;
  source_scene_ids: string[];
  effective_grid_resolution_m: number;
  native_band_resolution_m: Record<string, number>;
  algorithm_version: string;
  model_id: string | null;
  persistence_status: string;
  evidence_artifact_ids: string[];
  context_summary: ContextFeature[];
  metrics_snapshot: Record<string, unknown>;
  created_at: string;
  notes: string | null;
}

export interface CaseContextResponse {
  case_id: string;
  case_revision: number;
  origin: DataOrigin;
  features: ContextFeature[];
  impact_summary: Record<string, number>;
  what_to_check_next: WhatToCheckItem[];
  receptor_overlays: ReceptorOverlay[];
  persistence: Record<string, unknown>;
}

export interface PaginatedCases {
  items: CaseSummary[];
  total: number;
  cursor: number;
  next_cursor: number | null;
}

export interface ReviewEvent {
  review_id: string;
  case_id: string;
  case_revision: number;
  actor_id: string;
  actor_role: UserRole;
  previous_state: ReviewState;
  new_state: ReviewState;
  reason: string;
  evidence_ids: string[];
  missing_evidence: string[];
  created_at: string;
}

export interface FieldObservation {
  observation_id: string;
  case_id: string;
  actor_id: string;
  actor_role: UserRole;
  observation_type: string;
  consent_confirmed: boolean;
  access_scope: string;
  measurement_value: number | string | null;
  unit: string | null;
  method: string;
  notes: string;
  latitude: number | null;
  longitude: number | null;
  observed_at: string;
  verification_status: VerificationStatus;
  data_origin: DataOrigin;
  created_at: string;
}

export interface EvidenceBundleInfo {
  bundle_id: string;
  case_id: string;
  case_revision: number;
  data_origin: DataOrigin;
  artifact_id: string;
  manifest_sha256: string;
  signature_present: boolean;
  signature_key_id: string | null;
  verification_status: VerificationStatus;
  file_count: number;
  created_at: string;
  download_url: string;
}

export interface CaseEvidenceResponse {
  case_id: string;
  case_revision: number;
  origin: DataOrigin;
  artifacts: ArtifactInfo[];
  bundles: EvidenceBundleInfo[];
}

export interface EvidenceVerificationResult {
  bundle_id: string;
  verified: boolean;
  status: VerificationStatus;
  checked_files: number;
  mismatched_files: string[];
  missing_files: string[];
  unexpected_files: string[];
  rejected_paths: string[];
  signature_checked: boolean;
  signature_valid: boolean | null;
  manifest_sha256_computed: string | null;
  disclaimer: string;
  checked_at: string;
}

export interface SourceReference {
  source_id: string;
  locator: string;
  version: string;
  title: string | null;
  verification_status: string | null;
}

export interface RankingBreakdown {
  config_version: string;
  score_out_of_5: number | null;
  weights: Record<string, number>;
  criteria_values: Record<string, number | null>;
  data_origin: DataOrigin;
  criteria_provenance?: string | null;
  missing_criteria: string[];
  rank_position?: number | null;
  is_tied?: boolean;
  note: string;
}

export interface RecommendationItem {
  action_id: string;
  rule_id: string;
  category: string;
  title: string;
  status: RecommendationStatus;
  rationale: string;
  evidence_ids: string[];
  source_refs: SourceReference[];
  prerequisites: string[];
  required_data: string[];
  contraindications: string[];
  responsible_role: string;
  review_priority: string;
  uncertainty: {
    level: "low" | "medium" | "high" | "unknown";
    reasons: string[];
  };
  option_score: RankingBreakdown | null;
  monitoring_indicators: string[];
  approval_required: boolean;
  approval_status: "pending" | "approved" | "rejected" | "blocked";
  revision: number;
  specialist_note: string | null;
}

export interface GateTraceEntry {
  gate: string;
  passed: boolean;
  reason: string;
}

export interface RagMetadata {
  enabled: boolean;
  provider: string;
  model: string;
  used: boolean;
  fallback_reason: string | null;
  used_source_ids: string[];
  used_evidence_ids: string[];
  retrieved_passage_count: number;
  summary: string | null;
}

export interface RecommendationSet {
  schema_version: string;
  rec_set_id: string;
  case_id: string;
  case_revision: number;
  data_origin: DataOrigin;
  decision_status: RecommendationStatus;
  rule_version: string;
  mode: "rules" | "rules_plus_bm25" | "rag_optional";
  gate_trace: GateTraceEntry[];
  missing_evidence: string[];
  what_to_check_next: WhatToCheckItem[];
  impact_summary: Record<string, number>;
  recommendations: RecommendationItem[];
  knowledge_warnings: string[];
  rag_metadata: RagMetadata | null;
  warnings: string[];
  generated_at: string;
}

export interface ScenarioCompareRow {
  action_id: string;
  rule_id: string;
  title: string;
  gate_passed: boolean;
  option_score: RankingBreakdown;
}

export interface ScenarioCompareResult {
  base_config_version: string;
  scenarios: Record<string, ScenarioCompareRow[]>;
  top_option_by_scenario: Record<string, string | null>;
  rank_reversal_detected: boolean;
  note: string;
}

export interface ActionTask {
  task_id: string;
  plan_id: string;
  plan_revision: number;
  title: string;
  category: string;
  responsible_role: string;
  owner_name: string | null;
  due_date: string | null;
  review_date: string | null;
  status: TaskStatus;
  prerequisites: string[];
  prerequisites_satisfied: boolean;
  verification_requirement: string;
  evidence_refs: string[];
  revision: number;
  updated_at: string;
}

export interface MonitoringObservation {
  obs_id: string;
  indicator_id: string;
  plan_id: string;
  observed_at: string;
  value: number | null;
  unit: string;
  method: string;
  valid_coverage_fraction: number | null;
  source_ref: string | null;
  evidence_refs: string[];
  comparability: ComparabilityStatus;
  data_origin: DataOrigin;
  verification_status: VerificationStatus;
  notes: string;
  created_at: string;
}

export interface MonitoringIndicator {
  indicator_id: string;
  plan_id: string;
  name: string;
  category: string;
  unit: string;
  method: string;
  baseline_date: string | null;
  baseline_value: number | null;
  baseline_quality: string | null;
  target_value: number | null;
  cadence: string;
  responsible_role: string;
  latest_observation: MonitoringObservation | null;
  observations: MonitoringObservation[];
  recurrence_flagged: boolean;
  reviewer_status: string;
}

export interface MonitoringSummary {
  plan_id: string;
  monitoring_status: MonitoringPlanStatus;
  next_review_date: string | null;
  review_overdue: boolean;
  indicator_count: number;
  indicators_with_targets: number;
  indicators_pending_target: number;
  comparable_observation_count: number;
  non_comparable_observation_count: number;
  targets_met_count: number;
  targets_lagging_count: number;
  recurrence_indicator_ids: string[];
  needs_reviewer_attention: boolean;
  can_auto_close: boolean;
  closure_note: string;
}

export interface PlanMonitoringResponse {
  plan_id: string;
  monitoring_status: MonitoringPlanStatus;
  next_review_date: string | null;
  data_origin: DataOrigin;
  indicators: MonitoringIndicator[];
  monitoring_summary: MonitoringSummary;
}

export interface RecoveryPlan {
  plan_id: string;
  revision: number;
  case_id: string;
  case_revision: number;
  rec_set_id: string | null;
  recommendation_ids: string[];
  title: string;
  objectives: string;
  data_origin: DataOrigin;
  status: PlanStatus;
  monitoring_status: MonitoringPlanStatus;
  author_id: string;
  author_role: UserRole;
  approved_by: string | null;
  approval_timestamp: string | null;
  prerequisites: string[];
  unresolved_risks: string[];
  rejected_alternatives: Array<Record<string, string>>;
  next_review_date: string | null;
  tasks: ActionTask[];
  indicators: MonitoringIndicator[];
  warnings: string[];
  created_at: string;
  updated_at: string;
}

export type RecoveryPlanSummary = RecoveryPlan;

export interface AuditEvent {
  event_id: string;
  entity_type: string;
  entity_id: string;
  entity_version: number;
  actor_id: string;
  actor_role: string;
  action: string;
  previous_state: string | null;
  new_state: string | null;
  reason: string | null;
  payload_sha256: string;
  previous_event_hash: string | null;
  event_hash: string;
  correlation_id: string | null;
  created_at: string;
}

export interface AuditResponse {
  case_id: string;
  global_chain_valid: boolean;
  broken_at_index: number | null;
  events: AuditEvent[];
}
