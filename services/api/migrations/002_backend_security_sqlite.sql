-- TerraShield 2.0 — Migration 002 (SQLite backend security & idempotency hardening)
-- Adds analysis idempotency tracking, AOI/scene provenance indexes, and DB-level
-- append-only triggers blocking accidental/application UPDATE or DELETE on audit_events.
-- NOTE: SQLite triggers do not protect against a privileged OS user replacing the DB file;
-- production deployments should use PostgreSQL grants + external WORM/anchor storage.

CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    job_id TEXT NOT NULL REFERENCES analysis_jobs(job_id),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_created ON analysis_jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_bundles_case ON evidence_bundles(case_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_case ON artifacts(case_id);

CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_update
BEFORE UPDATE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit_events is append-only; UPDATE prohibited');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_delete
BEFORE DELETE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit_events is append-only; DELETE prohibited');
END;
