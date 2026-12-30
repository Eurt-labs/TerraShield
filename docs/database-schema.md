# TerraShield 2.0 — Database Schema & Migration Strategy

## Active P0 Schema: SQLite WAL
- Runtime DDL: `services/api/app/repositories/db.py`
- Reference SQL migrations:
  - [`services/api/migrations/001_initial_sqlite.sql`](../services/api/migrations/001_initial_sqlite.sql)
  - [`services/api/migrations/002_backend_security_sqlite.sql`](../services/api/migrations/002_backend_security_sqlite.sql) (`idempotency_keys`, provenance indexes, and DB-level `BEFORE UPDATE`/`BEFORE DELETE` append-only triggers on `audit_events`)
- Foreign keys enabled (`PRAGMA foreign_keys = ON`), WAL journal mode enabled, thread-safe transactional writes.
- Applied versions tracked in `schema_migrations` (`001_initial_sqlite`, `002_backend_security_sqlite`).

### Tables
`schema_migrations`, `users`, `aois`, `source_registry`, `scenes`, `analysis_jobs`, `idempotency_keys`, `cases`,
`review_events`, `field_observations`, `artifacts`, `evidence_bundles`, `recommendation_sets`,
`recovery_plans`, `action_tasks`, `monitoring_indicators`, `monitoring_observations`, `audit_events`.

### Key Integrity Guarantees
- `cases` updates use `INSERT ... ON CONFLICT(case_id) DO UPDATE` (never `INSERT OR REPLACE`) to preserve foreign keys.
- `audit_events` is append-only at the application layer with SHA-256 hash chaining (`previous_event_hash -> event_hash`).
- Missing measurements remain `NULL` (never defaulted to `0`).
- Binary rasters, PNG previews, PDFs, and ZIP bundles live on disk under `data/runtime/` and `data/exports/`, referenced by path, byte count, and SHA-256.
- Dismissing a case automatically marks dependent `draft`/`approved` recovery plans as `stale`.

## Target P1 Schema: PostgreSQL + PostGIS
- Reference migration: [`services/api/migrations/002_postgis_target.sql`](../services/api/migrations/002_postgis_target.sql)
- **Status:** Design reference only (not yet executed locally — Docker/PostgreSQL not installed).
- Uses `geometry(MultiPolygon, 4326)` with GiST indexes for spatial filtering, while still requiring
  projected equal-area/UTM CRS for hectare/metre math, plus database-role-enforced append-only grants on `audit_events`.
