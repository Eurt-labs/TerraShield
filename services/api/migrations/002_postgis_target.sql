-- TerraShield 2.0 — Target PostgreSQL + PostGIS Schema (P1 Multi-User Scaling)
-- STATUS: DESIGN REFERENCE / NOT YET EXECUTED LOCALLY (no Docker/Postgres in P0 dev env).
-- Keeps spatial geometries indexed via PostGIS geography/geometry(EPSG:4326) while
-- requiring projected equal-area/UTM CRS for hectare and metre measurements.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Optional P1 semantic retrieval:
-- CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN (
        'demo_viewer', 'analyst', 'ecology_specialist',
        'field_team', 'land_manager', 'admin'
    )),
    status TEXT NOT NULL DEFAULT 'active',
    is_demo_identity BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS aois (
    aoi_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    label TEXT NOT NULL,
    geom geometry(MultiPolygon, 4326) NOT NULL,
    area_ha NUMERIC(14, 4) NOT NULL,
    data_origin TEXT NOT NULL,
    created_by UUID REFERENCES users(user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_aois_geom ON aois USING GIST (geom);

CREATE TABLE IF NOT EXISTS source_registry (
    source_id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    provider TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    version TEXT NOT NULL,
    checked_date DATE NOT NULL,
    scope TEXT NOT NULL,
    jurisdiction TEXT,
    license TEXT NOT NULL,
    permitted_use TEXT NOT NULL,
    redistribution TEXT NOT NULL,
    attribution TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS scenes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider TEXT NOT NULL,
    collection TEXT NOT NULL,
    item_id TEXT NOT NULL,
    acquired_at TIMESTAMPTZ NOT NULL,
    footprint geometry(Geometry, 4326) NOT NULL,
    epsg INTEGER,
    processing_level TEXT NOT NULL DEFAULT 'L2A',
    cloud_cover_percent DOUBLE PRECISION,
    native_resolution JSONB NOT NULL DEFAULT '{}'::jsonb,
    assets JSONB NOT NULL DEFAULT '{}'::jsonb,
    license TEXT,
    data_origin TEXT NOT NULL DEFAULT 'observed_public',
    cache_state TEXT NOT NULL DEFAULT 'remote_available',
    retrieved_at TIMESTAMPTZ,
    UNIQUE (provider, collection, item_id)
);
CREATE INDEX IF NOT EXISTS idx_scenes_footprint ON scenes USING GIST (footprint);
CREATE INDEX IF NOT EXISTS idx_scenes_acquired ON scenes (acquired_at);

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    revision INTEGER NOT NULL DEFAULT 1,
    analysis_job_id TEXT NOT NULL,
    site_label TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN (
        'observed_public', 'observed_authorized', 'derived', 'synthetic_demo', 'unknown'
    )),
    candidate_type TEXT NOT NULL,
    geom geometry(MultiPolygon, 4326),
    measurement_crs TEXT,
    before_window JSONB NOT NULL,
    after_window JSONB NOT NULL,
    source_scene_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    effective_grid_resolution_m INTEGER NOT NULL DEFAULT 20,
    changed_area_ha NUMERIC(14, 4),
    valid_coverage_fraction DOUBLE PRECISION,
    confidence JSONB NOT NULL,
    priority JSONB NOT NULL,
    boundary JSONB NOT NULL,
    review_state TEXT NOT NULL CHECK (review_state IN (
        'candidate', 'under_review', 'needs_more_evidence',
        'reviewed_disturbance', 'dismissed', 'referred'
    )),
    recommendation_status TEXT NOT NULL DEFAULT 'needs_verification',
    algorithm_version TEXT NOT NULL DEFAULT 'baseline-v1',
    model_id TEXT,
    persistence_status TEXT NOT NULL DEFAULT 'unavailable_single_pair',
    evidence_artifact_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    metrics_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cases_geom ON cases USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_cases_state ON cases (review_state);

-- Enforce append-only audit history at the database role level in production
-- (grant INSERT, SELECT only; revoke UPDATE, DELETE from app role).
CREATE TABLE IF NOT EXISTS audit_events (
    seq BIGSERIAL PRIMARY KEY,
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
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events (entity_id, seq);
