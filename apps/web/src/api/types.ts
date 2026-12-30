/**
 * Shared TypeScript contracts aligned with docs/openapi.json and
 * services/api/app/domain/{enums,schemas}.py.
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
  };
  supported_analysis_types: string[];
  disclaimer: string;
  ml_status: {
    active_model: string;
    is_trained_model: boolean;
    calibrated: boolean;
  };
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
    disclaimer: string;
  };
  boundary: {
    status: BoundaryStatus;
    synthetic: boolean;
    note: string;
  };
  review_state: ReviewState;
  recommendation_status: string;
  updated_at: string;
  warnings: string[];
}

export interface PaginatedCases {
  items: CaseSummary[];
  total: number;
  cursor: number;
  next_cursor: number | null;
}

export interface RecoveryPlanSummary {
  plan_id: string;
  revision: number;
  case_id: string;
  title: string;
  status: string;
  monitoring_status: string;
  data_origin: DataOrigin;
  next_review_date: string | null;
  tasks: Array<{ task_id: string; title: string; status: string }>;
}

export interface ErrorEnvelope {
  code: string;
  message: string;
  request_id: string;
  retryable: boolean;
  details: Record<string, unknown>;
}
