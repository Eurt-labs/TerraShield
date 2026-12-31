# Changelog

All notable changes to TerraShield 2.0 are recorded in this file and tracked via git history at
https://github.com/Eurt-labs/TerraShield.git.

## [Unreleased]

### Added

- Added four interactive, printable flowcharts covering the project, user journey,
  imagery analysis and recovery monitoring, with an overview in the README.

- Draw a study area on the map, choose date ranges, and run online Sentinel-2 analysis.
  Completed jobs retain imagery, actual acquisitions and coverage even when no case is created.

- Repeatable browser acceptance test for Singrauli from analysis through monitoring recurrence
  and case reopening, with an isolated database and labeled synthetic follow-up.

- Embedded the narrated Windows walkthrough in the GitHub README with inline playback
  and a separate download link for the original 1080p MP4.
- Singrauli offline Sentinel-2 L2A comparison, map date controls, reproducible clipping script,
  source metadata and an API regression test comparing the overview and case images.

### Fixed

- Resolve Windows short-form absolute data and export paths before checking artifact access.

- Honor Earth Search's applied BOA offset flag to avoid subtracting the same offset twice.
  Corrected clips use a distinct cache key.
- Document the Python-module launch command for Uvicorn so the API can import top-level packages
  from the repository root on Windows.
- Require task edit permission for every recovery task update, including metadata edits.
- Cancel queued analysis jobs without blocking the runner and keep cancelled status when
  workers report progress late.
- Create the analysis job, its audit event, and its actor-scoped idempotency mapping in one
  SQLite transaction so concurrent retries create and schedule one job.

## [1.0.0-qa-integration] — 2026-12-30

### Fixed
- **Forest water false positive (`geospatial/indices/spectral.py`, `configs/thresholds.yaml`):**
  Added `after_mndwi_max: 0.10` exclusion to `screen_forest_disturbance()`, eliminating a false
  `0.36 ha` `forest_disturbance` candidate on seasonal water (`ΔMNDWI +0.9846`) inside
  `synth-hard-negative-demo`.
- **Log & header injection hardening (`services/api/app/api/security.py`, `auth.py`, `main.py`):**
  Switched `log_http_event()` to `json.dumps()`, added `sanitize_request_id()` for `X-Request-ID`,
  and sanitized `X-Demo-Actor` against quotes/backslashes/control characters.
- **Evidence verification hardening (`evidence/manifest/builder.py`):** Enforced streamed
  decompressed byte limits (preventing forged-header zip bombs) and handled malformed
  `manifest.sig.json` gracefully (`signature_checked=True, signature_valid=False`).
- **API contract consistency & warnings (`services/api/app/api/routes.py`, `main.py`):**
  Bumped version to `1.0.0` (synced `health().version` with `app.version`), returned live
  `rec_service.mode` (`rules_plus_bm25`) from `/api/v1/config/public`, added `_origin_visible_to`
  guard on job-level artifacts without `case_id`, and replaced all 11 deprecated
  `HTTP_422_UNPROCESSABLE_ENTITY` constants with `HTTP_422_UNPROCESSABLE_CONTENT`.
- **Frontend chunk splitting (`apps/web/vite.config.ts`):** Split `react-vendor` (`253.82 kB`)
  and `charts-vendor` (`377.09 kB`), cutting entry `index-*.js` from `744.96 kB` to `111.76 kB`.

### Added
- **10-step offline E2E acceptance & tamper suite (`tests/test_e2e_acceptance_demo.py`):**
  Tests all 3 `synthetic_demo` fixtures, headers, RBAC, `409` concurrency, CLI `evidence.verify_cli`
  pass/tamper fail, `verify-upload`, malformed signature & zip-bomb guards, 7-gate recommendations,
  blocked tasks, recurrence + 30-day duplicate suppression, reopening, and hash-chained audit
  (**44 passed, 2 warnings in 15.02s**; live Uvicorn loopback probe passed).

### Documentation
- Completed [`docs/demo-script.md`](docs/demo-script.md), [`docs/deployment.md`](docs/deployment.md),
  [`docs/evaluation.md`](docs/evaluation.md) (Master Brief §16 P0 checklist), `ADR-008`, and `README.md`.

### Handoff & Verification (2026-12-30)
- Finalized `docs/HANDOFF.md` for `v1.0.0-qa-integration` (`7515101` / `2d35611`), added the `v1.0.0`
  compatibility note in `docs/api-contract.md`, and recorded final verification (`ruff` passed, `pytest`
  `44 passed, 2 warnings in 12.22s`, OpenAPI `35 paths / 40 ops` zero drift, `uv lock --check` `90` packages,
  frontend `typecheck` exit `0`, Vitest `6/6 passed` in `3.84s`, `vite build` `4.30s`, secret scan empty).

## [0.6.0-frontend] — 2026-12-30

### Added
- **Full typed frontend contracts (`apps/web/src/api/`):** Expanded `types.ts` and `client.ts` to cover
  all **35 paths / 40 HTTP operations** in `docs/openapi.json`; added `useArtifactImage.ts` for
  authenticated PNG previews via revocable object URLs and safe blob downloads.
- **Original map-first design system & primitives (`src/styles/app.css`, `src/components/StatusPrimitives.tsx`):**
  Non-color-only `OriginBadge`/`BoundaryBadge`/`StatusPill`, accessible roving-focus `TabBar`,
  container-responsive `ResponsiveTable`, native `<dialog>` `ConfirmDialog`, styled native range sliders,
  and forced-colors / reduced-motion support.
- **Offline MapLibre GL JS map & swipe viewer (`src/features/map/`):** `TerraMap.tsx` (lazy MapLibre
  inline blank style + georeferenced `overlay_bounds_wgs84` PNG overlays + AOI/candidate GeoJSON +
  WGS84 SVG grid fallback when WebGL is absent) and `BeforeAfterSwipe.tsx` (native `<input type="range">`
  wipe viewer for RGB, SWIR false-color, and NDVI pairs with mask/quality overlays).
- **Investigation, Case Review & Evidence UI (`src/features/analyses/`, `src/features/cases/`):**
  `AnalysesPanel.tsx` (demo site or GeoJSON import, scene search, `Idempotency-Key`, live polling
  `<progress>`, `/cancel`), `CasesWorkspace.tsx` (`<search>` filters, case detail tabs, review workflow
  with `expected_revision`/`409` handling, consented field observations), and `EvidencePanel.tsx`
  (artifact SHA-256 table, export bundle, verify integrity, `verify-upload` ZIP tamper demo, audit chain).
- **Impact, Recommendations, Recovery & Sources UI (`src/features/recommendations/`, `recovery/`, `sources/`):**
  Receptor screening cards, `receptor_overlays` distance table, `what_to_check_next`, 7-gate `gate_trace`,
  specialist review forms, MCDA `/compare` what-if table, draft plan builder, `blocked`/`draft` task board,
  approval gate checkbox, `monitoring_summary` (`can_auto_close: false`), Recharts `LineChart`
  (`connectNulls={false}` over comparable/synthetic-labeled points only), and 11-source registry disclosures.
- **Tests:** Expanded `tests/App.test.tsx` (2 tests) and added `tests/Workflows.test.tsx` (4 tests) plus
  `ResizeObserver`/WebGL stubs in `tests/setup.ts` (**6/6 passed**, `typecheck` exit `0`, `vite build` `6.12s`).

### Handoff & Verification (2026-12-30)
- Updated `docs/HANDOFF.md` for `v0.6.0-frontend` (`34da4e7` / `95c88b1`) and recorded fresh full-stack
  verification: frontend `tsc --noEmit` exit `0`, Vitest `6/6 passed` (`6.09s`), `vite build` `8.86s`,
  backend `ruff` passed, `pytest` `42 passed, 3 warnings in 13.69s`, and clean secret/restricted-data scan.

## [0.5.0-restoration] — 2026-12-30

### Added
- **Enhanced impact screening (`restoration/impact/features.py`):** Consumes `metrics_snapshot.receptor_overlays`
  (hydrology watercourses, protected/sensitive overlays), temporal `persistence`, multi-index spectral deltas
  (`NBR`, `BSI`, `NDMI`), and `field_observations` (pending vs verified status). Added `summarize_missing_checks()`
  (`"What must be checked next"`) and `summarize_impact_counts()`.
- **Rules `rules-v1.1` & knowledge validation (`restoration/knowledge/rules/rules.yaml`, `service.py`):**
  Added `R-FOR-003` (adjacent intact habitat protection & invasive screening), `R-REC-001` (recurrent disturbance
  review), and `R-PRV-001` (prior-disturbance recovery verification), plus `jurisdiction_scope`,
  `requires_access_safety`, `validate_knowledge_base()`, and `evaluate_source_applicability()` (staleness > 365d
  & sectoral applicability checks).
- **Hardened prompt-injection guard & optional grounded RAG (`restoration/retrieval/guard.py`, `bm25.py`, `rag.py`):**
  Strips zero-width/control chars, detects override/exfiltration/role-spoofing phrases, wraps untrusted text
  in `<untrusted_data>` delimiters, adds `BM25KnowledgeIndex` (`min_score` threshold filtering), and adds
  `LLMExplanationProvider` / `DisabledLLMProvider` (default) / `CallableLLMProvider` with strict JSON,
  source/evidence allowlist, gate-override, and unsafe-claim validation plus deterministic fallback.
- **Expanded MCDA ranking (`restoration/ranking/mcda.py`):** Added competition tie ranking (`rank_position`,
  `is_tied`), `criteria_provenance`, and `compare_weight_scenarios()` what-if sensitivity analysis detecting
  rank reversals without overriding hard gates.
- **Safer draft planning & monitoring (`restoration/planning/builder.py`, `restoration/monitoring/checks.py`):**
  Blocked tasks start `status="blocked"`, `rejected_alternatives` recorded, coverage + optional BSI baseline
  indicators included, `build_plan_revision()` added; monitoring upgraded from 18-char prefix slicing to
  semantic token matching + same-season day-of-year gap checks (`<= 45d`), target evaluation (`target_not_set`
  when null), 30-day duplicate recurrence suppression, and `evaluate_plan_monitoring_summary()`.
- **API & contract updates (`35 paths / 40 HTTP operations`, FastAPI `0.5.0`):** Added
  `POST /api/v1/cases/{case_id}/recommendations/compare`, `impact_summary` + `what_to_check_next` on
  `/cases/{case_id}/context`, `monitoring_summary` on `/plans/{plan_id}/monitoring`, auto-computed
  `ndvi_delta_vs_baseline_used` + duplicate suppression on monitoring observation intake, `rag_optional`
  schema support, `409` guards against adding rejected/ineligible recs to plans or approving recs on
  dismissed cases, and `recommendation_status='not_eligible'` update on case dismissal.
- **Tests:** Added `tests/test_environmental_intelligence.py` (**42 passed, 3 warnings in 11.92s**).

### Fixed
- Removed misleading `ranking_key: monitoring_without_action` from `R-MIN-002` in `rules.yaml`.
- Prevented `needs_verification` tasks from starting as `draft` (so approving a plan never clears missing
  prerequisites silently).

### Handoff & Verification (2026-12-30)
- Updated `docs/HANDOFF.md` for `v0.5.0-restoration` (`e0732cd` / `be7a16a`) and recorded fresh verification
  across backend (`ruff` passed, `pytest` `42 passed, 3 warnings in 14.66s`), OpenAPI zero drift
  (`35 paths / 40 HTTP operations`), `uv lock --check` (90 packages), frontend (`typecheck` exit 0, Vitest
  `1/1 passed` in `5.05s`, `vite build` `1.12s`), and clean secret/restricted-data scans.

## [0.4.0-backend-security] — 2026-12-30

### Added
- **Security hardening (`services/api/app/api/security.py`, `config.py`, `main.py`):** Added
  `Settings.validate_security_posture()` (blocks placeholder `AUTH_SECRET` or `DEMO_AUTH_ENABLED=true`
  outside `offline_demo`/dev), `SlidingWindowRateLimiter` (`429 RATE_LIMITED` + `Retry-After`),
  `sanitize_download_filename()`, `sanitize_free_text()`, safe JSON HTTP request logging,
  `Permissions-Policy`, and `Cache-Control: no-store` on `/api/` responses.
- **SQLite migration `002_backend_security_sqlite.sql`:** Added `idempotency_keys` table,
  provenance indexes, and DB-level `BEFORE UPDATE` / `BEFORE DELETE` append-only triggers on
  `audit_events`. Wired `aois`, `scenes`, `source_registry` sync, and `list_applied_migrations()`.
- **New API routes (`34 paths / 39 HTTP operations`):** Added cooperative job cancellation
  (`POST /api/v1/analyses/{job_id}/cancel`), `Idempotency-Key` support on `POST /api/v1/analyses`,
  and bounded multipart ZIP verification (`POST /api/v1/evidence/verify-upload`, `413` size guard).
- **Ed25519 signature verification:** Added `derive_public_key_pem()` (`evidence/sign/ed25519.py`)
  and wired public-key verification into `POST /api/v1/evidence/{bundle_id}/verify` and
  `/verify-upload`.
- **Full geospatial + ML integration (`services/api/app/services/pipeline.py`, `exporter.py`):**
  Integrated `InferencePipeline` (`SpectralBaselineAdapter` + `ForestBaselineAdapter`),
  `check_radiometric_compatibility()`, `check_same_season_compatibility()`, optional
  `prior_forest_mask` + follow-up temporal persistence, `evaluate_receptor_overlays()`,
  `render_quality_png()` (also bundled in evidence ZIP), `compute_image_overlay_bounds_wgs84()`,
  geodesic area cross-check, and safe `code_commit` recording.
- **Tests:** Added `tests/test_security_and_backend.py` (34 total pytest tests passing).

### Fixed
- Migrated `services/api/app/services/pipeline.py` from `shapely.ops.transform` to
  `transform_geometry_crs()` (eliminating the last Shapely deprecation warning repo-wide).
- Tightened BOLA object-level authorization scoping across jobs, plans, monitoring, evidence
  verification, artifact downloads (`Content-Disposition: attachment`, `nosniff`, `no-store`),
  and `/audit` (`403` for `demo_viewer`); enforced `lat`/`lon` pair consistency on field observations.
- Replaced deprecated `HTTP_413_REQUEST_ENTITY_TOO_LARGE` with `HTTP_413_CONTENT_TOO_LARGE`.

### Handoff & Verification (2026-12-30)
- Pinned exact backend/security commit references (`41125a1` / `608bdfb`) in `docs/HANDOFF.md` and
  recorded final measured verification across backend (`ruff` passed, `pytest` `34 passed, 3 warnings in 6.67s`,
  OpenAPI `34 paths / 39 HTTP operations` zero drift), `uv lock --check` (90 packages), frontend
  (`typecheck` exit 0, Vitest `1/1 passed`, `vite build` `1.03s`), and clean secret/restricted-data scans.

## [0.3.0-ml] — 2026-12-30

### Added
- **Datasets & provenance (`ml/datasets/`):** Added researched public dataset catalog (`catalog.py`:
  Jasansky 2024, Maus 2022, Tang 2023, Hansen GFC 2025, Dynamic World V1, ESA WorldCover 2021,
  Ukraine forest CD, Sentinel-2 L2A Earth Search — all `is_legal_boundary=False`, `downloaded=False`)
  and safe chip/benchmark loaders (`loader.py`, `allow_pickle=False`, train-split-only normalization).
- **Spatial split verification (`ml/splits/spatial.py`):** Added `verify_no_spatial_leakage()`
  (shared `block_key`, `site_id`, and overlapping bbox checks) and SHA-256 `save_split_manifest()`.
- **Model interfaces, baselines & pipeline (`ml/infer/`):** Added `ForestDisturbanceDetector`,
  `ForestBaselineAdapter` (with optional `prior_forest_mask` + multi-epoch persistence),
  `load_verified_checkpoint_manifest()` (SHA-256 + band-order + contract checks), safe pure-NumPy
  `NumpyLogisticMineAdapter` (`linear_baseline.py`), optional PyTorch `CompactUNet6Band`,
  `SiameseChangeUNet`, `sliding_window_blend_2d()`, and `UNetMineSegmentationAdapter`
  (`mine_unet.py`, `TORCH_AVAILABLE=False` graceful guard, `weights_only=True`), and unified
  `InferencePipeline` (`pipeline.py`).
- **Training & losses (`ml/train/`):** Added masked BCE/Dice loss helpers (`losses.py`), safe
  zero-pickle pure-NumPy trainer (`train_linear_baseline.py`), and PyTorch CLI trainer
  (`train_mine_unet.py`).
- **Evaluation & calibration (`ml/evaluate/`):** Added `compute_expected_calibration_error()`,
  `calibrate_threshold_on_val()`, `evaluate_scene_collection()`, and `run_benchmark.py` writing
  `latest_synthetic_verification.json` (`real_world_accuracy_evaluated: false`).
- **Model cards & tests:** Added `ml/model_cards/forest-baseline-v1.md`,
  `ml/model_cards/unet-6band-planned.md`, and `tests/test_ml_pipeline.py` (30 total pytest tests).

### Fixed
- **`ml/evaluate/metrics.py`:** Made `cc_label` structuring element rank-aware so 1D validation
  probability arrays (used by `calibrate_threshold_on_val`) and 2D rasters both work cleanly.
- **`ml/datasets/loader.py`:** Aligned synthetic reference masks from source 20x20 transform onto
  snapped `TargetGrid` via nearest-neighbor resampling, fixing a 1-pixel bbox-snap offset.
- **`ml/train/train_mine_unet.py`:** Simplified non-finite masking to `np.where(np.isfinite(x_np), x_np, 0.0)`
  and verified clean CLI exit code `2` when PyTorch is absent.

### Handoff & Audit (2026-12-30)
- Updated `README.md`, `docs/api-contract.md`, and `docs/HANDOFF.md` with `ml/evaluate/run_benchmark.py`
  command, `v0.3.0-ml` OpenAPI compatibility note (`32 paths / 37 HTTP operations`, zero drift),
  exact commit references (`731618d` / `7f2bbdf`), and verified absence of secrets/checkpoints.

## [0.2.0-geospatial] — 2026-12-30

### Added
- **STAC acquisition & caching (`geospatial/ingestion/`):** Added `fetch_window()` (clipped AOI
  window read) to `SatelliteProvider`, `LocalManifestProvider`, and `EarthSearchSTACProvider`
  (with `/vsicurl/` safe COG reads, `429`/transient retry classification avoiding wasted 4xx retries,
  pagination cap, SSRF host/redirect checks, and `cache_clipped_scene()`). Added content-addressed
  SHA-256 `DatasetCacheManager` (`cache.py`) and provenance/license `DatasetManager` (`dataset_manager.py`,
  preventing historical mine footprints from being marked legal boundaries).
- **Preprocessing, COG export & temporal persistence (`geospatial/preprocess/`, `geospatial/indices/`):**
  Added windowed reads inside `build_epoch_composite()`, L1C/L2A mixing refusal
  (`check_radiometric_compatibility`), GeoTIFF metadata scaling fallback
  (`read_band_scaling_from_dataset`), nearest-neighbor `align_categorical_mask()`,
  `write_geotiff_cog()`, `save_composite_bundle()`, `summarize_index_stats()`, `save_index_rasters()`,
  and multi-epoch temporal persistence & seasonal checks (`geospatial/indices/temporal.py`).
- **GIS overlays, vectorization & previews (`geospatial/vectorize/`, `geospatial/overlay/`, `geospatial/tiles/`):**
  Added WGS84 geodesic cross-check, optional topology-preserving simplify, and
  `extract_individual_polygons()` (hole counts, no double counting); added
  `load_context_layer_geojson()` and `evaluate_receptor_overlays()` (preserving redistribution flags);
  added `bsi`/`mndwi` colormaps, `render_quality_png()`, and `compute_image_overlay_bounds_wgs84()`.
- **Offline fixtures & fetch tooling:** Expanded `scripts/seed_demo.py` (`manifest.json` schema `1.1`,
  3 `synthetic_demo` sites / 8 scenes, ~55.2 KB total) adding `synth-forest-persistence-demo`
  (3-epoch persistent vs transient clearing + synthetic watercourse + prior forest mask) and
  `synth-hard-negative-demo` (high-MNDWI water, SCL=3 shadow, 96%-cloudy monsoon scene). Upgraded
  `scripts/fetch_singrauli_demo.py` with `--download` COG clipping/caching and provenance registration.
- **Tests:** Added `tests/test_geospatial_pipeline.py` (24 total pytest tests passing).

### Fixed
- Migrated all `shapely.ops.transform` calls inside `geospatial/` and `scripts/seed_demo.py` to
  Shapely 2.x vectorized `shapely.transform` (`transform_geometry_crs`), cutting pytest warnings
  from 11 to 3 (0 warnings inside `geospatial/`).

### Handoff & Audit (2026-12-30)
- Updated `README.md`, `docs/api-contract.md`, and `docs/HANDOFF.md` to reflect all 3 bundled
  `synthetic_demo` sites, `fetch_window()`/COG caching, `24 passed / 3 warnings` test state,
  zero OpenAPI drift, and exact geospatial file inventory.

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
