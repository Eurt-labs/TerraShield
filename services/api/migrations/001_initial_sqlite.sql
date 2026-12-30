-- TerraShield 2.0 — Migration 001 (SQLite offline/local modular monolith schema)
-- Authoritative runtime reference mirroring services/api/app/repositories/db.py.
-- Prefer PostGIS migration 002_postgis_target.sql for multi-user deployments.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    is_demo_identity INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aois (
    aoi_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    geometry_wgs84_json TEXT NOT NULL,
    bbox_json TEXT NOT NULL,
    area_ha REAL NOT NULL,
    data_origin TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_registry (
    source_id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    provider TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    version TEXT NOT NULL,
    checked_date TEXT NOT NULL,
    scope TEXT NOT NULL,
    jurisdiction TEXT,
    license TEXT NOT NULL,
    permitted_use TEXT NOT NULL,
    redistribution TEXT NOT NULL,
    attribution TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS scenes (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    collection TEXT NOT NULL,
    item_id TEXT NOT NULL,
    acquired_at TEXT NOT NULL,
    bbox_json TEXT NOT NULL,
    geometry_json TEXT NOT NULL,
    epsg INTEGER,
    processing_level TEXT NOT NULL DEFAULT 'L2A',
    cloud_cover_percent REAL,
    native_resolution_json TEXT NOT NULL DEFAULT '{}',
    assets_json TEXT NOT NULL DEFAULT '{}',
    license TEXT,
    data_origin TEXT NOT NULL DEFAULT 'observed_public',
    cache_state TEXT NOT NULL DEFAULT 'remote_available',
    retrieved_at TEXT,
    UNIQUE(provider, collection, item_id)
);

CREATE TABLE IF NOT EXISTS analysis_jobs (
    job_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    progress REAL,
    provider TEXT NOT NULL,
    data_origin TEXT NOT NULL,
    request_json TEXT NOT NULL,
    source_scene_ids_json TEXT NOT NULL DEFAULT '[]',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    error_code TEXT,
    error_message TEXT,
    case_ids_json TEXT NOT NULL DEFAULT '[]',
    result_summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    revision INTEGER NOT NULL DEFAULT 1,
    analysis_job_id TEXT NOT NULL,
    site_label TEXT NOT NULL,
    origin TEXT NOT NULL,
    candidate_type TEXT NOT NULL,
    geometry_json TEXT,
    measurement_crs TEXT,
    before_window_json TEXT NOT NULL,
    after_window_json TEXT NOT NULL,
    source_scene_ids_json TEXT NOT NULL DEFAULT '[]',
    effective_grid_resolution_m INTEGER NOT NULL DEFAULT 20,
    changed_area_ha REAL,
    valid_coverage_fraction REAL,
    confidence_json TEXT NOT NULL,
    priority_json TEXT NOT NULL,
    boundary_json TEXT NOT NULL,
    review_state TEXT NOT NULL,
    recommendation_status TEXT NOT NULL DEFAULT 'needs_verification',
    algorithm_version TEXT NOT NULL DEFAULT 'baseline-v1',
    model_id TEXT,
    persistence_status TEXT NOT NULL DEFAULT 'unavailable_single_pair',
    evidence_artifact_ids_json TEXT NOT NULL DEFAULT '[]',
    metrics_snapshot_json TEXT NOT NULL DEFAULT '{}',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_events (
    review_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    case_revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    previous_state TEXT NOT NULL,
    new_state TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence_ids_json TEXT NOT NULL DEFAULT '[]',
    missing_evidence_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS field_observations (
    observation_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    observation_type TEXT NOT NULL,
    consent_confirmed INTEGER NOT NULL,
    access_scope TEXT NOT NULL,
    measurement_value_json TEXT,
    unit TEXT,
    method TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    latitude REAL,
    longitude REAL,
    observed_at TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'pending_review',
    data_origin TEXT NOT NULL DEFAULT 'observed_authorized',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    case_id TEXT,
    job_id TEXT,
    filename TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    bytes_size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    crs TEXT,
    resolution_m REAL,
    data_origin TEXT NOT NULL,
    source_refs_json TEXT NOT NULL DEFAULT '[]',
    license TEXT,
    generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_bundles (
    bundle_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    case_revision INTEGER NOT NULL,
    data_origin TEXT NOT NULL,
    artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    manifest_sha256 TEXT NOT NULL,
    signature_present INTEGER NOT NULL DEFAULT 0,
    signature_key_id TEXT,
    verification_status TEXT NOT NULL DEFAULT 'not_checked',
    file_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recommendation_sets (
    rec_set_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    case_revision INTEGER NOT NULL,
    data_origin TEXT NOT NULL,
    decision_status TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    mode TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recovery_plans (
    plan_id TEXT PRIMARY KEY,
    revision INTEGER NOT NULL DEFAULT 1,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    case_revision INTEGER NOT NULL,
    rec_set_id TEXT,
    recommendation_ids_json TEXT NOT NULL DEFAULT '[]',
    title TEXT NOT NULL,
    objectives TEXT NOT NULL,
    data_origin TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    monitoring_status TEXT NOT NULL DEFAULT 'draft',
    author_id TEXT NOT NULL,
    author_role TEXT NOT NULL,
    approved_by TEXT,
    approval_timestamp TEXT,
    prerequisites_json TEXT NOT NULL DEFAULT '[]',
    unresolved_risks_json TEXT NOT NULL DEFAULT '[]',
    rejected_alternatives_json TEXT NOT NULL DEFAULT '[]',
    next_review_date TEXT,
    warnings_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_tasks (
    task_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES recovery_plans(plan_id),
    plan_revision INTEGER NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    responsible_role TEXT NOT NULL,
    owner_name TEXT,
    due_date TEXT,
    review_date TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    prerequisites_json TEXT NOT NULL DEFAULT '[]',
    prerequisites_satisfied INTEGER NOT NULL DEFAULT 0,
    verification_requirement TEXT NOT NULL DEFAULT '',
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS monitoring_indicators (
    indicator_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES recovery_plans(plan_id),
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit TEXT NOT NULL,
    method TEXT NOT NULL,
    baseline_date TEXT,
    baseline_value REAL,
    baseline_quality TEXT,
    target_value REAL,
    cadence TEXT NOT NULL,
    responsible_role TEXT NOT NULL,
    recurrence_flagged INTEGER NOT NULL DEFAULT 0,
    reviewer_status TEXT NOT NULL DEFAULT 'pending_baseline'
);

CREATE TABLE IF NOT EXISTS monitoring_observations (
    obs_id TEXT PRIMARY KEY,
    indicator_id TEXT NOT NULL REFERENCES monitoring_indicators(indicator_id),
    plan_id TEXT NOT NULL REFERENCES recovery_plans(plan_id),
    observed_at TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    method TEXT NOT NULL,
    valid_coverage_fraction REAL,
    source_ref TEXT,
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    comparability TEXT NOT NULL,
    data_origin TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'pending_review',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT UNIQUE NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    entity_version INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    previous_state TEXT,
    new_state TEXT,
    reason TEXT,
    payload_sha256 TEXT NOT NULL,
    previous_event_hash TEXT,
    event_hash TEXT NOT NULL,
    correlation_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cases_state ON cases(review_state);
CREATE INDEX IF NOT EXISTS idx_reviews_case ON review_events(case_id);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events(entity_id);
CREATE INDEX IF NOT EXISTS idx_tasks_plan ON action_tasks(plan_id);
CREATE INDEX IF NOT EXISTS idx_mon_obs_plan ON monitoring_observations(plan_id);
CREATE INDEX IF NOT EXISTS idx_rec_case ON recommendation_sets(case_id);
CREATE INDEX IF NOT EXISTS idx_scenes_acquired ON scenes(acquired_at);
