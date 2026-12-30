# Changelog

All notable changes to TerraShield 2.0 are recorded in this file and tracked via git history at
https://github.com/Eurt-labs/TerraShield.git.

## [0.1.0-foundation] — 2026-12-30

### Inherited from remote baseline (`81024d5`)
- Initial repository skeleton covering `geospatial/`, `ml/`, `restoration/`, `evidence/`,
  `services/api/app/{config,domain,repositories,services,api/auth}.py`, `configs/*.yaml`,
  `pyproject.toml`, `.env.example`, `.gitignore`, and `AGENTS.md`.

### Added
- **Specification & governance:** Added authoritative `docs/TerraShield_Master_Coding_Agent_Prompt.md`,
  merged `AGENTS.md` instructions, `README.md`, `LICENSE` (pending team decision notice),
  `THIRD_PARTY_NOTICES.md`, and `CHANGELOG.md`.
- **Backend API & jobs:** Implemented FastAPI modular monolith entrypoint (`services/api/app/main.py`),
  32-path versioned API router (`services/api/app/api/routes.py`), bounded thread-pool job runner
  (`services/api/app/jobs/runner.py`), and `docs/openapi.json` exporter (`scripts/export_openapi.py`).
- **Database migrations:** Added `services/api/migrations/001_initial_sqlite.sql` (mirroring runtime
  SQLite WAL schema with `schema_migrations`, `users`, `aois`, `source_registry`, `scenes`) and
  `services/api/migrations/002_postgis_target.sql` (P1 PostgreSQL/PostGIS design reference).
- **Evidence CLI:** Added `evidence/verify_cli.py` for standalone ZIP integrity verification.
- **Offline synthetic demo fixture:** Added `scripts/seed_demo.py`, `data/demo/manifest.json`, and
  14 tiny synthetic GeoTIFFs (`toy_grid/`, ~5.7 KB total, tagged `synthetic_demo`) reproducing the
  exact `4 x 400 m2 = 0.16 ha` area check, SCL cloud masking + dilation, and synthetic permit overlay.
- **Development environment & CI:** Created Python 3.12 `uv` environment + `uv.lock`, optional
  `docker-compose.yml` (untested without Docker), `.github/workflows/ci.yml`, `data/labels/README.md`,
  `data/manifests/README.md`, `scripts/fetch_singrauli_demo.py` (skeleton), and ML boundary docs.
- **Frontend foundation (`apps/web/`):** Scaffolded React 19 + TypeScript + Vite + MapLibre GL JS +
  Recharts workspace with original TerraShield design tokens, accessible landmarks/skip-link,
  typed API client aligned with OpenAPI, feature boundary READMEs, `package-lock.json`, and Vitest test.
- **Verification suite:** Added `tests/test_geospatial.py`, `tests/test_restoration.py`,
  `tests/test_evidence.py`, `tests/test_ml_utils.py`, and `tests/test_api_integration.py`.
- **Architecture documentation:** Added architecture, API contract, database schema, implementation
  roadmap, data/model/knowledge cards, source registry, privacy/security, evaluation, demo script,
  deployment guide, and decision log.

### Fixed
- **`services/api/app/config.py`:** Fixed `PROJECT_ROOT` from `parents[4]` (parent of repo) to
  `parents[3]` (repository root) so `.env`, SQLite DB, configs, rules, and demo manifests resolve accurately.
- **`evidence/manifest/builder.py`:** Added duplicate ZIP entry detection to block archive-shadowing attacks.
- **`services/api/app/repositories/db.py`:** Replaced `INSERT OR REPLACE` in `upsert_case` with
  `INSERT ... ON CONFLICT(case_id) DO UPDATE` to preserve SQLite foreign key references; enforced
  allowed starting statuses in `review_plan` and `review_recommendation_item`; added schema tables
  for `schema_migrations`, `users`, `aois`, `source_registry`, `scenes`, and missing indexes.
- **`geospatial/preprocess/alignment.py`:** Guarded `np.nanmedian` over `epoch_valid` pixels only
  to eliminate `All-NaN slice encountered` runtime warnings on cloud-masked regions.
- **`services/api/app/services/exporter.py` & `pipeline.py`:** Auto-fixed unused import and import ordering via Ruff.

### Handoff & Audit (2026-12-30)
- Added [docs/HANDOFF.md](docs/HANDOFF.md) summarizing completed foundation functionality, full file
  inventory, locked dependencies, security/secret scans, unresolved issues, and next-agent instructions.
- Clarified API contract count (`32 paths / 37 HTTP operations`) and TypeScript contract coverage note
  in `docs/api-contract.md` and `README.md`.
