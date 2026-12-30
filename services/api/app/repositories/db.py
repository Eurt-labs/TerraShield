"""SQLite WAL persistence repository for TerraShield 2.0 offline/local modular monolith."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evidence.audit.chain import compute_event_hashes

_SCHEMA_SQL = """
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
"""


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class TerraShieldRepository:
    """Thread-safe SQLite repository with hash-chained append-only audit logging."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        migrations_dir = Path(__file__).resolve().parents[2] / "migrations"
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(_SCHEMA_SQL)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO schema_migrations (version, description, applied_at)
                    VALUES (?, ?, ?)
                    """,
                    (
                        "001_initial_sqlite",
                        "Initial TerraShield 2.0 modular monolith schema",
                        utc_now_iso(),
                    ),
                )
                mig_002 = migrations_dir / "002_backend_security_sqlite.sql"
                if mig_002.exists():
                    conn.executescript(mig_002.read_text(encoding="utf-8"))
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO schema_migrations (version, description, applied_at)
                        VALUES (?, ?, ?)
                        """,
                        (
                            "002_backend_security_sqlite",
                            "Idempotency keys, provenance indexes, and append-only audit triggers",
                            utc_now_iso(),
                        ),
                    )
                conn.commit()
            finally:
                conn.close()

    @contextmanager
    def _tx(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                if immediate:
                    conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    # --- Audit ---
    def _append_audit(
        self,
        conn: sqlite3.Connection,
        *,
        entity_type: str,
        entity_id: str,
        entity_version: int,
        actor_id: str,
        actor_role: str,
        action: str,
        previous_state: str | None = None,
        new_state: str | None = None,
        reason: str | None = None,
        payload: dict[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> str:
        last_row = conn.execute(
            "SELECT event_hash FROM audit_events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        prev_hash = last_row["event_hash"] if last_row else None
        event_id = f"AUD-{uuid.uuid4().hex[:12].upper()}"
        created_at = utc_now_iso()
        payload_sha, event_hash = compute_event_hashes(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_version=entity_version,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            previous_state=previous_state,
            new_state=new_state,
            reason=reason,
            payload=payload or {},
            previous_event_hash=prev_hash,
            created_at_iso=created_at,
        )
        conn.execute(
            """
            INSERT INTO audit_events (
                event_id, entity_type, entity_id, entity_version, actor_id, actor_role,
                action, previous_state, new_state, reason, payload_sha256,
                previous_event_hash, event_hash, correlation_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                entity_type,
                entity_id,
                entity_version,
                actor_id,
                actor_role,
                action,
                previous_state,
                new_state,
                reason,
                payload_sha,
                prev_hash,
                event_hash,
                correlation_id,
                created_at,
            ),
        )
        return event_id

    def list_applied_migrations(self) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT version, description, applied_at FROM schema_migrations ORDER BY version ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    # --- AOIs, Scenes & Source Registry ---
    def save_aoi(self, aoi: dict[str, Any]) -> None:
        with self._tx() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO aois (
                    aoi_id, label, geometry_wgs84_json, bbox_json, area_ha,
                    data_origin, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aoi["aoi_id"],
                    aoi["label"],
                    json.dumps(aoi["geometry_wgs84"]),
                    json.dumps(aoi["bbox"]),
                    float(aoi["area_ha"]),
                    aoi["data_origin"],
                    aoi["created_by"],
                    utc_now_iso(),
                ),
            )

    def list_aois(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM aois ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["geometry_wgs84"] = json.loads(d.pop("geometry_wgs84_json"))
                d["bbox"] = json.loads(d.pop("bbox_json"))
                out.append(d)
            return out

    def upsert_scene(self, scene: dict[str, Any]) -> None:
        scene_pk = f"{scene.get('provider','unknown')}:{scene.get('collection','unknown')}:{scene['item_id']}"
        # Strip expiring remote hrefs before persisting metadata
        sanitized_assets: dict[str, Any] = {}
        for band, meta in (scene.get("assets") or {}).items():
            sanitized_assets[band] = {
                k: v for k, v in meta.items() if k not in {"href", "resolved_path"}
            }
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO scenes (
                    id, provider, collection, item_id, acquired_at, bbox_json, geometry_json,
                    epsg, processing_level, cloud_cover_percent, native_resolution_json,
                    assets_json, license, data_origin, cache_state, retrieved_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(provider, collection, item_id) DO UPDATE SET
                    cache_state = excluded.cache_state,
                    retrieved_at = excluded.retrieved_at
                """,
                (
                    scene_pk,
                    str(scene.get("provider", "unknown")),
                    str(scene.get("collection", "unknown")),
                    str(scene["item_id"]),
                    str(scene.get("acquired_at", "")),
                    json.dumps(scene.get("bbox", [])),
                    json.dumps(scene.get("geometry", {})),
                    scene.get("epsg"),
                    str(scene.get("processing_level", "L2A")),
                    scene.get("cloud_cover_percent"),
                    json.dumps(scene.get("native_resolution_m", {})),
                    json.dumps(sanitized_assets),
                    scene.get("license"),
                    str(scene.get("data_origin", "unknown")),
                    str(scene.get("cache_state", "remote_available")),
                    scene.get("retrieved_at") or utc_now_iso(),
                ),
            )

    def list_scenes(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM scenes ORDER BY acquired_at DESC LIMIT ?", (limit,)
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["bbox"] = json.loads(d.pop("bbox_json"))
                d["geometry"] = json.loads(d.pop("geometry_json"))
                d["native_resolution_m"] = json.loads(d.pop("native_resolution_json"))
                d["assets"] = json.loads(d.pop("assets_json"))
                out.append(d)
            return out

    def sync_source_registry(self, sources: list[dict[str, Any]]) -> None:
        with self._tx() as conn:
            for s in sources:
                extra = {
                    k: v
                    for k, v in s.items()
                    if k
                    not in {
                        "source_id", "type", "provider", "title", "url", "version",
                        "checked_date", "scope", "jurisdiction", "license",
                        "permitted_use", "redistribution", "attribution", "verification_status",
                    }
                }
                conn.execute(
                    """
                    INSERT INTO source_registry (
                        source_id, type, provider, title, url, version, checked_date,
                        scope, jurisdiction, license, permitted_use, redistribution,
                        attribution, verification_status, metadata_json
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(source_id) DO UPDATE SET
                        version = excluded.version,
                        checked_date = excluded.checked_date,
                        verification_status = excluded.verification_status,
                        metadata_json = excluded.metadata_json
                    """,
                    (
                        s["source_id"], s["type"], s["provider"], s["title"], s["url"],
                        s["version"], s["checked_date"], s["scope"], s.get("jurisdiction"),
                        s["license"], s["permitted_use"], s["redistribution"],
                        s["attribution"], s["verification_status"], json.dumps(extra),
                    ),
                )

    def cancel_job(self, job_id: str, actor_id: str, actor_role: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx(immediate=True) as conn:
            row = conn.execute(
                "SELECT * FROM analysis_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if not row:
                raise KeyError("Analysis job not found")
            prev = str(row["status"])
            if prev in {"succeeded", "failed", "cancelled"}:
                raise ValueError(f"Cannot cancel job in terminal status '{prev}'.")
            conn.execute(
                """
                UPDATE analysis_jobs
                SET status = 'cancelled', stage = 'cancelled_by_user',
                    updated_at = ?, completed_at = ?
                WHERE job_id = ?
                """,
                (now, now, job_id),
            )
            self._append_audit(
                conn,
                entity_type="analysis_job",
                entity_id=job_id,
                entity_version=2,
                actor_id=actor_id,
                actor_role=actor_role,
                action="job_cancelled",
                previous_state=prev,
                new_state="cancelled",
                reason="Requested via API cancel endpoint",
                correlation_id=job_id,
            )
            return self._row_to_job(
                conn.execute("SELECT * FROM analysis_jobs WHERE job_id = ?", (job_id,)).fetchone()
            )

    def list_audit_events(self, entity_id: str | None = None) -> list[dict[str, Any]]:
        with self._tx() as conn:
            if entity_id:
                rows = conn.execute(
                    "SELECT * FROM audit_events WHERE entity_id = ? ORDER BY seq ASC",
                    (entity_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM audit_events ORDER BY seq ASC").fetchall()
            return [dict(r) for r in rows]

    # --- Analysis Jobs ---
    def create_job(
        self,
        job: dict[str, Any],
        actor_id: str,
        actor_role: str,
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Create a job, or return the actor's existing job for a repeated key."""
        now = utc_now_iso()
        storage_key = None
        if idempotency_key:
            # The API strips this separator from client keys. Keep legacy keys readable.
            storage_key = f"{actor_id}\x1f{idempotency_key}"
        with self._tx(immediate=storage_key is not None) as conn:
            if storage_key is not None:
                existing = conn.execute(
                    """
                    SELECT job.*
                    FROM idempotency_keys AS key
                    JOIN analysis_jobs AS job ON job.job_id = key.job_id
                    WHERE key.actor_id = ? AND key.idempotency_key IN (?, ?)
                    """,
                    (actor_id, storage_key, idempotency_key),
                ).fetchone()
                if existing is not None:
                    return self._row_to_job(existing)
            conn.execute(
                """
                INSERT INTO analysis_jobs (
                    job_id, status, stage, progress, provider, data_origin, request_json,
                    source_scene_ids_json, warnings_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["job_id"],
                    job["status"],
                    job["stage"],
                    job.get("progress"),
                    job["provider"],
                    job["data_origin"],
                    json.dumps(job["request"]),
                    json.dumps(job.get("source_scene_ids", [])),
                    json.dumps(job.get("warnings", [])),
                    now,
                    now,
                ),
            )
            if storage_key is not None:
                conn.execute(
                    """
                    INSERT INTO idempotency_keys (idempotency_key, actor_id, job_id, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (storage_key, actor_id, job["job_id"], now),
                )
            self._append_audit(
                conn,
                entity_type="analysis_job",
                entity_id=job["job_id"],
                entity_version=1,
                actor_id=actor_id,
                actor_role=actor_role,
                action="job_created",
                new_state=job["status"],
                payload={"provider": job["provider"]},
                correlation_id=job["job_id"],
            )
            row = conn.execute(
                "SELECT * FROM analysis_jobs WHERE job_id = ?", (job["job_id"],)
            ).fetchone()
            return self._row_to_job(row)

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        stage: str | None = None,
        progress: float | None = None,
        data_origin: str | None = None,
        source_scene_ids: list[str] | None = None,
        warnings: list[str] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        case_ids: list[str] | None = None,
        result_summary: dict[str, Any] | None = None,
        completed: bool = False,
    ) -> None:
        now = utc_now_iso()
        fields: list[str] = ["updated_at = ?"]
        vals: list[Any] = [now]
        if status is not None:
            fields.append("status = ?")
            vals.append(status)
        if stage is not None:
            fields.append("stage = ?")
            vals.append(stage)
        if progress is not None:
            fields.append("progress = ?")
            vals.append(progress)
        if data_origin is not None:
            fields.append("data_origin = ?")
            vals.append(data_origin)
        if source_scene_ids is not None:
            fields.append("source_scene_ids_json = ?")
            vals.append(json.dumps(source_scene_ids))
        if warnings is not None:
            fields.append("warnings_json = ?")
            vals.append(json.dumps(warnings))
        if error_code is not None:
            fields.append("error_code = ?")
            vals.append(error_code)
        if error_message is not None:
            fields.append("error_message = ?")
            vals.append(error_message)
        if case_ids is not None:
            fields.append("case_ids_json = ?")
            vals.append(json.dumps(case_ids))
        if result_summary is not None:
            fields.append("result_summary_json = ?")
            vals.append(json.dumps(result_summary))
        if completed:
            fields.append("completed_at = ?")
            vals.append(now)
        vals.append(job_id)
        with self._tx() as conn:
            conn.execute(
                f"UPDATE analysis_jobs SET {', '.join(fields)} "
                "WHERE job_id = ? AND status != 'cancelled'",
                vals,
            )

    def _row_to_job(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["request"] = json.loads(d.pop("request_json"))
        d["source_scene_ids"] = json.loads(d.pop("source_scene_ids_json"))
        d["warnings"] = json.loads(d.pop("warnings_json"))
        d["case_ids"] = json.loads(d.pop("case_ids_json"))
        d["result_summary"] = json.loads(d.pop("result_summary_json"))
        d["links"] = {
            "status": f"/api/v1/analyses/{d['job_id']}",
            "results": f"/api/v1/analyses/{d['job_id']}/results",
        }
        return d

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM analysis_jobs WHERE job_id = ?", (job_id,)).fetchone()
            return self._row_to_job(row) if row else None

    def list_jobs(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM analysis_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_job(r) for r in rows]

    # --- Cases ---
    def _row_to_case(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["geometry"] = json.loads(d.pop("geometry_json")) if d["geometry_json"] else None
        d["before_window"] = json.loads(d.pop("before_window_json"))
        d["after_window"] = json.loads(d.pop("after_window_json"))
        d["source_scene_ids"] = json.loads(d.pop("source_scene_ids_json"))
        d["confidence"] = json.loads(d.pop("confidence_json"))
        d["priority"] = json.loads(d.pop("priority_json"))
        d["boundary"] = json.loads(d.pop("boundary_json"))
        d["evidence_artifact_ids"] = json.loads(d.pop("evidence_artifact_ids_json"))
        d["metrics_snapshot"] = json.loads(d.pop("metrics_snapshot_json"))
        d["warnings"] = json.loads(d.pop("warnings_json"))
        return d

    def upsert_case(self, case: dict[str, Any], actor_id: str = "system", actor_role: str = "system") -> dict[str, Any]:
        now = case.get("created_at") or utc_now_iso()
        updated = case.get("updated_at") or now
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO cases (
                    case_id, revision, analysis_job_id, site_label, origin, candidate_type,
                    geometry_json, measurement_crs, before_window_json, after_window_json,
                    source_scene_ids_json, effective_grid_resolution_m, changed_area_ha,
                    valid_coverage_fraction, confidence_json, priority_json, boundary_json,
                    review_state, recommendation_status, algorithm_version, model_id,
                    persistence_status, evidence_artifact_ids_json, metrics_snapshot_json,
                    warnings_json, notes, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(case_id) DO UPDATE SET
                    revision = excluded.revision,
                    analysis_job_id = excluded.analysis_job_id,
                    site_label = excluded.site_label,
                    origin = excluded.origin,
                    candidate_type = excluded.candidate_type,
                    geometry_json = excluded.geometry_json,
                    measurement_crs = excluded.measurement_crs,
                    before_window_json = excluded.before_window_json,
                    after_window_json = excluded.after_window_json,
                    source_scene_ids_json = excluded.source_scene_ids_json,
                    effective_grid_resolution_m = excluded.effective_grid_resolution_m,
                    changed_area_ha = excluded.changed_area_ha,
                    valid_coverage_fraction = excluded.valid_coverage_fraction,
                    confidence_json = excluded.confidence_json,
                    priority_json = excluded.priority_json,
                    boundary_json = excluded.boundary_json,
                    review_state = excluded.review_state,
                    recommendation_status = excluded.recommendation_status,
                    algorithm_version = excluded.algorithm_version,
                    model_id = excluded.model_id,
                    persistence_status = excluded.persistence_status,
                    evidence_artifact_ids_json = excluded.evidence_artifact_ids_json,
                    metrics_snapshot_json = excluded.metrics_snapshot_json,
                    warnings_json = excluded.warnings_json,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (
                    case["case_id"],
                    int(case.get("revision", 1)),
                    case["analysis_job_id"],
                    case["site_label"],
                    case["origin"],
                    case["candidate_type"],
                    json.dumps(case["geometry"]) if case.get("geometry") is not None else None,
                    case.get("measurement_crs"),
                    json.dumps(case["before_window"]),
                    json.dumps(case["after_window"]),
                    json.dumps(case.get("source_scene_ids", [])),
                    int(case.get("effective_grid_resolution_m", 20)),
                    case.get("changed_area_ha"),
                    case.get("valid_coverage_fraction"),
                    json.dumps(case["confidence"]),
                    json.dumps(case["priority"]),
                    json.dumps(case["boundary"]),
                    case.get("review_state", "candidate"),
                    case.get("recommendation_status", "needs_verification"),
                    case.get("algorithm_version", "baseline-v1"),
                    case.get("model_id"),
                    case.get("persistence_status", "unavailable_single_pair"),
                    json.dumps(case.get("evidence_artifact_ids", [])),
                    json.dumps(case.get("metrics_snapshot", {})),
                    json.dumps(case.get("warnings", [])),
                    case.get("notes"),
                    now,
                    updated,
                ),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=case["case_id"],
                entity_version=int(case.get("revision", 1)),
                actor_id=actor_id,
                actor_role=actor_role,
                action="case_recorded",
                new_state=case.get("review_state", "candidate"),
                payload={"origin": case["origin"], "area_ha": case.get("changed_area_ha")},
                correlation_id=case["analysis_job_id"],
            )
        return self.get_case(case["case_id"]) or {}

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            return self._row_to_case(row) if row else None

    def list_cases(
        self,
        *,
        state: str | None = None,
        candidate_type: str | None = None,
        origin: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where: list[str] = []
        params: list[Any] = []
        if state:
            where.append("review_state = ?")
            params.append(state)
        if candidate_type:
            where.append("candidate_type = ?")
            params.append(candidate_type)
        if origin:
            where.append("origin = ?")
            params.append(origin)
        if search:
            where.append("(case_id LIKE ? OR site_label LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like])
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        with self._tx() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS c FROM cases {clause}", params).fetchone()["c"]
            rows = conn.execute(
                f"SELECT * FROM cases {clause} ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
            return [self._row_to_case(r) for r in rows], int(total)

    def transition_case_review(
        self,
        case_id: str,
        *,
        expected_revision: int,
        target_state: str,
        actor_id: str,
        actor_role: str,
        reason: str,
        evidence_ids: list[str],
        missing_evidence: list[str],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        now = utc_now_iso()
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            if not row:
                raise KeyError("Case not found")
            current_rev = int(row["revision"])
            if current_rev != expected_revision:
                raise RuntimeError(f"CONFLICT:{current_rev}")
            prev_state = row["review_state"]
            new_rev = current_rev + 1
            conn.execute(
                "UPDATE cases SET review_state = ?, revision = ?, updated_at = ? WHERE case_id = ?",
                (target_state, new_rev, now, case_id),
            )
            # If case is dismissed, mark dependent draft/approved recovery plans as stale
            # and reflect non-eligible recommendation status without altering prior audit records.
            stale_plans_count = 0
            if target_state == "dismissed":
                cur_stale = conn.execute(
                    "UPDATE recovery_plans SET status = 'stale', updated_at = ? "
                    "WHERE case_id = ? AND status IN ('draft','approved')",
                    (now, case_id),
                )
                stale_plans_count = int(cur_stale.rowcount or 0)
                conn.execute(
                    "UPDATE cases SET recommendation_status = 'not_eligible', updated_at = ? "
                    "WHERE case_id = ?",
                    (now, case_id),
                )
            review_id = f"REV-{uuid.uuid4().hex[:10].upper()}"
            conn.execute(
                """
                INSERT INTO review_events (
                    review_id, case_id, case_revision, actor_id, actor_role,
                    previous_state, new_state, reason, evidence_ids_json,
                    missing_evidence_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    case_id,
                    new_rev,
                    actor_id,
                    actor_role,
                    prev_state,
                    target_state,
                    reason,
                    json.dumps(evidence_ids),
                    json.dumps(missing_evidence),
                    now,
                ),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=case_id,
                entity_version=new_rev,
                actor_id=actor_id,
                actor_role=actor_role,
                action="case_reviewed",
                previous_state=prev_state,
                new_state=target_state,
                reason=reason,
                payload={
                    "review_id": review_id,
                    "evidence_ids": evidence_ids,
                    "stale_plans_marked": stale_plans_count,
                },
            )
            updated_case = self._row_to_case(
                conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            )
            rev_row = dict(
                conn.execute("SELECT * FROM review_events WHERE review_id = ?", (review_id,)).fetchone()
            )
            rev_row["evidence_ids"] = json.loads(rev_row.pop("evidence_ids_json"))
            rev_row["missing_evidence"] = json.loads(rev_row.pop("missing_evidence_json"))
            return updated_case, rev_row

    def list_reviews(self, case_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM review_events WHERE case_id = ? ORDER BY created_at ASC",
                (case_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["evidence_ids"] = json.loads(d.pop("evidence_ids_json"))
                d["missing_evidence"] = json.loads(d.pop("missing_evidence_json"))
                out.append(d)
            return out

    # --- Field Observations ---
    def add_field_observation(self, obs: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO field_observations (
                    observation_id, case_id, actor_id, actor_role, observation_type,
                    consent_confirmed, access_scope, measurement_value_json, unit, method,
                    notes, latitude, longitude, observed_at, verification_status,
                    data_origin, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    obs["observation_id"],
                    obs["case_id"],
                    obs["actor_id"],
                    obs["actor_role"],
                    obs["observation_type"],
                    1 if obs["consent_confirmed"] else 0,
                    obs["access_scope"],
                    json.dumps(obs.get("measurement_value")),
                    obs.get("unit"),
                    obs["method"],
                    obs.get("notes", ""),
                    obs.get("latitude"),
                    obs.get("longitude"),
                    obs.get("observed_at", now),
                    obs.get("verification_status", "pending_review"),
                    obs.get("data_origin", "observed_authorized"),
                    now,
                ),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=obs["case_id"],
                entity_version=1,
                actor_id=obs["actor_id"],
                actor_role=obs["actor_role"],
                action="field_observation_submitted",
                payload={"observation_id": obs["observation_id"], "type": obs["observation_type"]},
            )
            row = dict(
                conn.execute(
                    "SELECT * FROM field_observations WHERE observation_id = ?",
                    (obs["observation_id"],),
                ).fetchone()
            )
            row["consent_confirmed"] = bool(row["consent_confirmed"])
            row["measurement_value"] = json.loads(row.pop("measurement_value_json"))
            return row

    def list_field_observations(self, case_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM field_observations WHERE case_id = ? ORDER BY created_at DESC",
                (case_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["consent_confirmed"] = bool(d["consent_confirmed"])
                d["measurement_value"] = json.loads(d.pop("measurement_value_json"))
                out.append(d)
            return out

    # --- Artifacts & Evidence Bundles ---
    def save_artifact(self, art: dict[str, Any]) -> dict[str, Any]:
        now = art.get("generated_at") or utc_now_iso()
        with self._tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO artifacts (
                    artifact_id, kind, case_id, job_id, filename, storage_path, mime_type,
                    bytes_size, sha256, crs, resolution_m, data_origin, source_refs_json,
                    license, generated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    art["artifact_id"],
                    art["kind"],
                    art.get("case_id"),
                    art.get("job_id"),
                    art["filename"],
                    art["storage_path"],
                    art["mime_type"],
                    int(art["bytes_size"]),
                    art["sha256"],
                    art.get("crs"),
                    art.get("resolution_m"),
                    art["data_origin"],
                    json.dumps(art.get("source_refs", [])),
                    art.get("license"),
                    now,
                ),
            )
            if art.get("case_id"):
                row = conn.execute(
                    "SELECT evidence_artifact_ids_json FROM cases WHERE case_id = ?",
                    (art["case_id"],),
                ).fetchone()
                if row:
                    ids = json.loads(row["evidence_artifact_ids_json"])
                    if art["artifact_id"] not in ids:
                        ids.append(art["artifact_id"])
                        conn.execute(
                            "UPDATE cases SET evidence_artifact_ids_json = ? WHERE case_id = ?",
                            (json.dumps(ids), art["case_id"]),
                        )
        return self.get_artifact(art["artifact_id"]) or {}

    def _row_to_artifact(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["source_refs"] = json.loads(d.pop("source_refs_json"))
        d["download_url"] = f"/api/v1/artifacts/{d['artifact_id']}/download"
        return d

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM artifacts WHERE artifact_id = ?", (artifact_id,)
            ).fetchone()
            return self._row_to_artifact(row) if row else None

    def list_artifacts(self, case_id: str | None = None, job_id: str | None = None) -> list[dict[str, Any]]:
        with self._tx() as conn:
            if case_id:
                rows = conn.execute(
                    "SELECT * FROM artifacts WHERE case_id = ? ORDER BY generated_at ASC", (case_id,)
                ).fetchall()
            elif job_id:
                rows = conn.execute(
                    "SELECT * FROM artifacts WHERE job_id = ? ORDER BY generated_at ASC", (job_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM artifacts ORDER BY generated_at DESC").fetchall()
            return [self._row_to_artifact(r) for r in rows]

    def save_bundle(self, bundle: dict[str, Any], actor_id: str, actor_role: str) -> dict[str, Any]:
        now = bundle.get("created_at") or utc_now_iso()
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO evidence_bundles (
                    bundle_id, case_id, case_revision, data_origin, artifact_id,
                    manifest_sha256, signature_present, signature_key_id,
                    verification_status, file_count, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    bundle["bundle_id"],
                    bundle["case_id"],
                    int(bundle["case_revision"]),
                    bundle["data_origin"],
                    bundle["artifact_id"],
                    bundle["manifest_sha256"],
                    1 if bundle.get("signature_present") else 0,
                    bundle.get("signature_key_id"),
                    bundle.get("verification_status", "not_checked"),
                    int(bundle["file_count"]),
                    now,
                ),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=bundle["case_id"],
                entity_version=int(bundle["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="evidence_bundle_exported",
                payload={"bundle_id": bundle["bundle_id"], "manifest_sha256": bundle["manifest_sha256"]},
            )
        return self.get_bundle(bundle["bundle_id"]) or {}

    def get_bundle(self, bundle_id: str) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM evidence_bundles WHERE bundle_id = ?", (bundle_id,)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["signature_present"] = bool(d["signature_present"])
            d["download_url"] = f"/api/v1/artifacts/{d['artifact_id']}/download"
            return d

    def list_bundles(self, case_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM evidence_bundles WHERE case_id = ? ORDER BY created_at DESC",
                (case_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["signature_present"] = bool(d["signature_present"])
                d["download_url"] = f"/api/v1/artifacts/{d['artifact_id']}/download"
                out.append(d)
            return out

    def update_bundle_verification(self, bundle_id: str, status: str, actor_id: str, actor_role: str) -> None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT case_id, case_revision FROM evidence_bundles WHERE bundle_id = ?",
                (bundle_id,),
            ).fetchone()
            conn.execute(
                "UPDATE evidence_bundles SET verification_status = ? WHERE bundle_id = ?",
                (status, bundle_id),
            )
            if row:
                self._append_audit(
                    conn,
                    entity_type="case",
                    entity_id=row["case_id"],
                    entity_version=int(row["case_revision"]),
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action="evidence_bundle_verified",
                    new_state=status,
                    payload={"bundle_id": bundle_id},
                )

    # --- Recommendations ---
    def save_recommendation_set(self, rec_set: dict[str, Any], actor_id: str, actor_role: str) -> dict[str, Any]:
        payload = dict(rec_set)
        gen = payload["generated_at"]
        gen_iso = gen.isoformat().replace("+00:00", "Z") if isinstance(gen, datetime) else str(gen)
        payload["generated_at"] = gen_iso
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO recommendation_sets (
                    rec_set_id, case_id, case_revision, data_origin, decision_status,
                    rule_version, mode, payload_json, generated_at
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    payload["rec_set_id"],
                    payload["case_id"],
                    int(payload["case_revision"]),
                    payload["data_origin"],
                    payload["decision_status"],
                    payload["rule_version"],
                    payload["mode"],
                    json.dumps(payload),
                    gen_iso,
                ),
            )
            conn.execute(
                "UPDATE cases SET recommendation_status = ?, updated_at = ? WHERE case_id = ?",
                (payload["decision_status"], utc_now_iso(), payload["case_id"]),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=payload["case_id"],
                entity_version=int(payload["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="recommendations_generated",
                new_state=payload["decision_status"],
                payload={"rec_set_id": payload["rec_set_id"], "count": len(payload.get("recommendations", []))},
            )
        return payload

    def list_recommendation_sets(self, case_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM recommendation_sets WHERE case_id = ? ORDER BY generated_at DESC",
                (case_id,),
            ).fetchall()
            return [json.loads(r["payload_json"]) for r in rows]

    def review_recommendation_item(
        self,
        action_id: str,
        *,
        expected_revision: int,
        decision: str,
        reason: str,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT rec_set_id, case_id, payload_json FROM recommendation_sets ORDER BY generated_at DESC"
            ).fetchall()
            for r in rows:
                payload = json.loads(r["payload_json"])
                for idx, item in enumerate(payload.get("recommendations", [])):
                    if item.get("action_id") != action_id:
                        continue
                    cur_rev = int(item.get("revision", 1))
                    if cur_rev != expected_revision:
                        raise RuntimeError(f"CONFLICT:{cur_rev}")
                    prev_status = item["status"]
                    if decision == "approve":
                        case_row = conn.execute(
                            "SELECT review_state FROM cases WHERE case_id = ?", (r["case_id"],)
                        ).fetchone()
                        if case_row and case_row["review_state"] == "dismissed":
                            raise ValueError(
                                "Cannot approve recommendation linked to a dismissed case."
                            )
                        if prev_status in {"not_eligible", "rejected", "superseded"}:
                            raise ValueError(
                                f"Cannot approve recommendation from status '{prev_status}'."
                            )
                        if prev_status == "needs_verification":
                            raise ValueError(
                                "Cannot approve recommendation while hard-gate prerequisites are missing."
                            )
                        item["status"] = "approved"
                        item["approval_status"] = "approved"
                    elif decision == "reject":
                        item["status"] = "rejected"
                        item["approval_status"] = "rejected"
                    else:
                        item["status"] = "needs_verification"
                        item["approval_status"] = "blocked"
                    item["revision"] = cur_rev + 1
                    item["specialist_note"] = reason
                    payload["recommendations"][idx] = item
                    conn.execute(
                        "UPDATE recommendation_sets SET payload_json = ? WHERE rec_set_id = ?",
                        (json.dumps(payload), r["rec_set_id"]),
                    )
                    self._append_audit(
                        conn,
                        entity_type="case",
                        entity_id=r["case_id"],
                        entity_version=int(payload.get("case_revision", 1)),
                        actor_id=actor_id,
                        actor_role=actor_role,
                        action="recommendation_reviewed",
                        previous_state=prev_status,
                        new_state=item["status"],
                        reason=reason,
                        payload={"action_id": action_id},
                    )
                    return item
            raise KeyError("Recommendation item not found")

    # --- Recovery Plans, Tasks & Monitoring ---
    def create_plan(
        self,
        plan: dict[str, Any],
        tasks: list[dict[str, Any]],
        indicators: list[dict[str, Any]],
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO recovery_plans (
                    plan_id, revision, case_id, case_revision, rec_set_id,
                    recommendation_ids_json, title, objectives, data_origin,
                    status, monitoring_status, author_id, author_role,
                    approved_by, approval_timestamp, prerequisites_json,
                    unresolved_risks_json, rejected_alternatives_json,
                    next_review_date, warnings_json, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    plan["plan_id"],
                    int(plan["revision"]),
                    plan["case_id"],
                    int(plan["case_revision"]),
                    plan.get("rec_set_id"),
                    json.dumps(plan.get("recommendation_ids", [])),
                    plan["title"],
                    plan["objectives"],
                    plan["data_origin"],
                    plan["status"],
                    plan["monitoring_status"],
                    plan["author_id"],
                    plan["author_role"],
                    plan.get("approved_by"),
                    plan.get("approval_timestamp"),
                    json.dumps(plan.get("prerequisites", [])),
                    json.dumps(plan.get("unresolved_risks", [])),
                    json.dumps(plan.get("rejected_alternatives", [])),
                    plan.get("next_review_date"),
                    json.dumps(plan.get("warnings", [])),
                    plan["created_at"],
                    plan["updated_at"],
                ),
            )
            for t in tasks:
                conn.execute(
                    """
                    INSERT INTO action_tasks (
                        task_id, plan_id, plan_revision, title, category, responsible_role,
                        owner_name, due_date, review_date, status, prerequisites_json,
                        prerequisites_satisfied, verification_requirement, evidence_refs_json,
                        revision, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        t["task_id"],
                        t["plan_id"],
                        int(t["plan_revision"]),
                        t["title"],
                        t["category"],
                        t["responsible_role"],
                        t.get("owner_name"),
                        t.get("due_date"),
                        t.get("review_date"),
                        t["status"],
                        json.dumps(t.get("prerequisites", [])),
                        1 if t.get("prerequisites_satisfied") else 0,
                        t.get("verification_requirement", ""),
                        json.dumps(t.get("evidence_refs", [])),
                        int(t.get("revision", 1)),
                        t["updated_at"],
                    ),
                )
            for ind in indicators:
                conn.execute(
                    """
                    INSERT INTO monitoring_indicators (
                        indicator_id, plan_id, name, category, unit, method,
                        baseline_date, baseline_value, baseline_quality, target_value,
                        cadence, responsible_role, recurrence_flagged, reviewer_status
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        ind["indicator_id"],
                        ind["plan_id"],
                        ind["name"],
                        ind["category"],
                        ind["unit"],
                        ind["method"],
                        ind.get("baseline_date"),
                        ind.get("baseline_value"),
                        ind.get("baseline_quality"),
                        ind.get("target_value"),
                        ind["cadence"],
                        ind["responsible_role"],
                        1 if ind.get("recurrence_flagged") else 0,
                        ind.get("reviewer_status", "pending_baseline"),
                    ),
                )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=plan["case_id"],
                entity_version=int(plan["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="recovery_plan_created",
                new_state="draft",
                payload={"plan_id": plan["plan_id"], "task_count": len(tasks)},
            )
        return self.get_plan(plan["plan_id"]) or {}

    def _hydrate_plan(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        p = dict(row)
        p["recommendation_ids"] = json.loads(p.pop("recommendation_ids_json"))
        p["prerequisites"] = json.loads(p.pop("prerequisites_json"))
        p["unresolved_risks"] = json.loads(p.pop("unresolved_risks_json"))
        p["rejected_alternatives"] = json.loads(p.pop("rejected_alternatives_json"))
        p["warnings"] = json.loads(p.pop("warnings_json"))

        task_rows = conn.execute(
            "SELECT * FROM action_tasks WHERE plan_id = ? ORDER BY due_date ASC, task_id ASC",
            (p["plan_id"],),
        ).fetchall()
        tasks = []
        for tr in task_rows:
            td = dict(tr)
            td["prerequisites"] = json.loads(td.pop("prerequisites_json"))
            td["evidence_refs"] = json.loads(td.pop("evidence_refs_json"))
            td["prerequisites_satisfied"] = bool(td["prerequisites_satisfied"])
            tasks.append(td)
        p["tasks"] = tasks

        ind_rows = conn.execute(
            "SELECT * FROM monitoring_indicators WHERE plan_id = ? ORDER BY indicator_id ASC",
            (p["plan_id"],),
        ).fetchall()
        indicators = []
        for ir in ind_rows:
            ind = dict(ir)
            ind["recurrence_flagged"] = bool(ind["recurrence_flagged"])
            obs_rows = conn.execute(
                "SELECT * FROM monitoring_observations WHERE indicator_id = ? ORDER BY observed_at ASC",
                (ind["indicator_id"],),
            ).fetchall()
            obs_list = []
            for o in obs_rows:
                od = dict(o)
                od["evidence_refs"] = json.loads(od.pop("evidence_refs_json"))
                obs_list.append(od)
            ind["observations"] = obs_list
            ind["latest_observation"] = obs_list[-1] if obs_list else None
            indicators.append(ind)
        p["indicators"] = indicators
        return p

    def get_plan(self, plan_id: str) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)
            ).fetchone()
            return self._hydrate_plan(conn, row) if row else None

    def list_plans(self, case_id: str | None = None) -> list[dict[str, Any]]:
        with self._tx() as conn:
            if case_id:
                rows = conn.execute(
                    "SELECT * FROM recovery_plans WHERE case_id = ? ORDER BY updated_at DESC",
                    (case_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM recovery_plans ORDER BY updated_at DESC"
                ).fetchall()
            return [self._hydrate_plan(conn, r) for r in rows]

    def patch_plan(
        self,
        plan_id: str,
        *,
        expected_revision: int,
        updates: dict[str, Any],
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            cur_rev = int(row["revision"])
            if cur_rev != expected_revision:
                raise RuntimeError(f"CONFLICT:{cur_rev}")
            new_rev = cur_rev + 1
            fields = ["revision = ?", "updated_at = ?"]
            vals: list[Any] = [new_rev, now]
            if updates.get("title") is not None:
                fields.append("title = ?")
                vals.append(updates["title"])
            if updates.get("objectives") is not None:
                fields.append("objectives = ?")
                vals.append(updates["objectives"])
            if updates.get("next_review_date") is not None:
                fields.append("next_review_date = ?")
                vals.append(str(updates["next_review_date"]))
            if updates.get("unresolved_risks") is not None:
                fields.append("unresolved_risks_json = ?")
                vals.append(json.dumps(updates["unresolved_risks"]))
            vals.append(plan_id)
            conn.execute(f"UPDATE recovery_plans SET {', '.join(fields)} WHERE plan_id = ?", vals)
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=row["case_id"],
                entity_version=int(row["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="plan_updated",
                payload={"plan_id": plan_id, "plan_revision": new_rev},
            )
            return self._hydrate_plan(
                conn, conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            )

    def review_plan(
        self,
        plan_id: str,
        *,
        expected_revision: int,
        decision: str,
        reason: str,
        prerequisites_verified: bool,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            cur_rev = int(row["revision"])
            if cur_rev != expected_revision:
                raise RuntimeError(f"CONFLICT:{cur_rev}")
            prev_status = row["status"]
            case_row = conn.execute(
                "SELECT review_state FROM cases WHERE case_id = ?", (row["case_id"],)
            ).fetchone()
            if decision == "approve":
                if prev_status not in {"draft", "blocked"}:
                    raise ValueError(
                        f"Cannot approve plan in status '{prev_status}'; only draft/blocked plans can be approved."
                    )
                if case_row and case_row["review_state"] == "dismissed":
                    raise ValueError("Cannot approve a plan linked to a dismissed case.")
                if not prerequisites_verified:
                    raise ValueError(
                        "Approval gate blocked: prerequisites_verified must be confirmed by specialist."
                    )
                new_status = "approved"
                mon_status = "active"
                approved_by = actor_id
                approved_at = now
                conn.execute(
                    "UPDATE action_tasks SET status = 'approved', prerequisites_satisfied = 1, "
                    "revision = revision + 1, updated_at = ? WHERE plan_id = ? AND status = 'draft'",
                    (now, plan_id),
                )
            elif decision == "reject":
                new_status = "rejected"
                mon_status = row["monitoring_status"]
                approved_by = row["approved_by"]
                approved_at = row["approval_timestamp"]
            else:
                new_status = "blocked"
                mon_status = row["monitoring_status"]
                approved_by = row["approved_by"]
                approved_at = row["approval_timestamp"]

            new_rev = cur_rev + 1
            conn.execute(
                """
                UPDATE recovery_plans
                SET status = ?, monitoring_status = ?, approved_by = ?, approval_timestamp = ?,
                    revision = ?, updated_at = ?
                WHERE plan_id = ?
                """,
                (new_status, mon_status, approved_by, approved_at, new_rev, now, plan_id),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=row["case_id"],
                entity_version=int(row["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="plan_reviewed",
                previous_state=prev_status,
                new_state=new_status,
                reason=reason,
                payload={"plan_id": plan_id, "prerequisites_verified": prerequisites_verified},
            )
            return self._hydrate_plan(
                conn, conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            )

    def add_task(self, plan_id: str, task: dict[str, Any], actor_id: str, actor_role: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            plan = conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if not plan:
                raise KeyError("Plan not found")
            task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
            conn.execute(
                """
                INSERT INTO action_tasks (
                    task_id, plan_id, plan_revision, title, category, responsible_role,
                    owner_name, due_date, review_date, status, prerequisites_json,
                    prerequisites_satisfied, verification_requirement, evidence_refs_json,
                    revision, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    task_id,
                    plan_id,
                    int(plan["revision"]),
                    task["title"],
                    task.get("category", "verification"),
                    task["responsible_role"],
                    task.get("owner_name"),
                    str(task["due_date"]) if task.get("due_date") else None,
                    plan["next_review_date"],
                    "draft",
                    json.dumps(task.get("prerequisites", [])),
                    0,
                    task.get("verification_requirement", ""),
                    json.dumps([]),
                    1,
                    now,
                ),
            )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=plan["case_id"],
                entity_version=int(plan["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="task_added",
                payload={"plan_id": plan_id, "task_id": task_id},
            )
            row = dict(conn.execute("SELECT * FROM action_tasks WHERE task_id = ?", (task_id,)).fetchone())
            row["prerequisites"] = json.loads(row.pop("prerequisites_json"))
            row["evidence_refs"] = json.loads(row.pop("evidence_refs_json"))
            row["prerequisites_satisfied"] = bool(row["prerequisites_satisfied"])
            return row

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM action_tasks WHERE task_id = ?", (task_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["prerequisites"] = json.loads(d.pop("prerequisites_json"))
            d["evidence_refs"] = json.loads(d.pop("evidence_refs_json"))
            d["prerequisites_satisfied"] = bool(d["prerequisites_satisfied"])
            return d

    def update_task(
        self,
        task_id: str,
        *,
        expected_revision: int,
        target_status: str | None,
        owner_name: str | None,
        due_date: str | None,
        prerequisites_satisfied: bool | None,
        evidence_refs: list[str] | None,
        reason: str,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM action_tasks WHERE task_id = ?", (task_id,)).fetchone()
            if not row:
                raise KeyError("Task not found")
            cur_rev = int(row["revision"])
            if cur_rev != expected_revision:
                raise RuntimeError(f"CONFLICT:{cur_rev}")
            plan = conn.execute(
                "SELECT case_id, case_revision FROM recovery_plans WHERE plan_id = ?",
                (row["plan_id"],),
            ).fetchone()
            new_rev = cur_rev + 1
            fields = ["revision = ?", "updated_at = ?"]
            vals: list[Any] = [new_rev, now]
            prev_status = row["status"]
            if target_status is not None:
                fields.append("status = ?")
                vals.append(target_status)
            if owner_name is not None:
                fields.append("owner_name = ?")
                vals.append(owner_name)
            if due_date is not None:
                fields.append("due_date = ?")
                vals.append(due_date)
            if prerequisites_satisfied is not None:
                fields.append("prerequisites_satisfied = ?")
                vals.append(1 if prerequisites_satisfied else 0)
            if evidence_refs is not None:
                fields.append("evidence_refs_json = ?")
                vals.append(json.dumps(evidence_refs))
            vals.append(task_id)
            conn.execute(f"UPDATE action_tasks SET {', '.join(fields)} WHERE task_id = ?", vals)
            if plan:
                self._append_audit(
                    conn,
                    entity_type="case",
                    entity_id=plan["case_id"],
                    entity_version=int(plan["case_revision"]),
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action="task_updated",
                    previous_state=prev_status,
                    new_state=target_status or prev_status,
                    reason=reason,
                    payload={"task_id": task_id},
                )
            out = dict(conn.execute("SELECT * FROM action_tasks WHERE task_id = ?", (task_id,)).fetchone())
            out["prerequisites"] = json.loads(out.pop("prerequisites_json"))
            out["evidence_refs"] = json.loads(out.pop("evidence_refs_json"))
            out["prerequisites_satisfied"] = bool(out["prerequisites_satisfied"])
            return out

    def add_monitoring_observation(
        self,
        plan_id: str,
        obs: dict[str, Any],
        recurrence_flagged: bool,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            plan = conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if not plan:
                raise KeyError("Plan not found")
            obs_id = f"MOBS-{uuid.uuid4().hex[:8].upper()}"
            conn.execute(
                """
                INSERT INTO monitoring_observations (
                    obs_id, indicator_id, plan_id, observed_at, value, unit, method,
                    valid_coverage_fraction, source_ref, evidence_refs_json,
                    comparability, data_origin, verification_status, notes, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    obs_id,
                    obs["indicator_id"],
                    plan_id,
                    obs["observed_at"],
                    obs.get("value"),
                    obs["unit"],
                    obs["method"],
                    obs.get("valid_coverage_fraction"),
                    obs.get("source_ref"),
                    json.dumps(obs.get("evidence_refs", [])),
                    obs["comparability"],
                    obs["data_origin"],
                    "pending_review",
                    obs.get("notes", ""),
                    now,
                ),
            )
            if recurrence_flagged:
                conn.execute(
                    "UPDATE monitoring_indicators SET recurrence_flagged = 1, "
                    "reviewer_status = 'recurrence_review_required' WHERE indicator_id = ?",
                    (obs["indicator_id"],),
                )
                conn.execute(
                    "UPDATE recovery_plans SET monitoring_status = 'due_for_review', updated_at = ? "
                    "WHERE plan_id = ?",
                    (now, plan_id),
                )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=plan["case_id"],
                entity_version=int(plan["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="monitoring_observation_recorded",
                payload={
                    "plan_id": plan_id,
                    "obs_id": obs_id,
                    "comparability": obs["comparability"],
                    "recurrence_flagged": recurrence_flagged,
                },
            )
            out = dict(
                conn.execute(
                    "SELECT * FROM monitoring_observations WHERE obs_id = ?", (obs_id,)
                ).fetchone()
            )
            out["evidence_refs"] = json.loads(out.pop("evidence_refs_json"))
            return out

    def review_monitoring_plan(
        self,
        plan_id: str,
        *,
        target_status: str,
        reason: str,
        criteria_verified: bool,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._tx() as conn:
            plan = conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if not plan:
                raise KeyError("Plan not found")
            prev = plan["monitoring_status"]
            if target_status == "completed" and not criteria_verified:
                raise ValueError(
                    "Closure requires verified criteria confirmation by an authorized specialist "
                    "(greenness increase alone is insufficient)."
                )
            conn.execute(
                "UPDATE recovery_plans SET monitoring_status = ?, updated_at = ? WHERE plan_id = ?",
                (target_status, now, plan_id),
            )
            if target_status == "reopened":
                conn.execute(
                    "UPDATE cases SET review_state = 'under_review', revision = revision + 1, "
                    "updated_at = ? WHERE case_id = ?",
                    (now, plan["case_id"]),
                )
            self._append_audit(
                conn,
                entity_type="case",
                entity_id=plan["case_id"],
                entity_version=int(plan["case_revision"]),
                actor_id=actor_id,
                actor_role=actor_role,
                action="monitoring_reviewed",
                previous_state=prev,
                new_state=target_status,
                reason=reason,
                payload={"plan_id": plan_id, "criteria_verified": criteria_verified},
            )
            return self._hydrate_plan(
                conn, conn.execute("SELECT * FROM recovery_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            )
