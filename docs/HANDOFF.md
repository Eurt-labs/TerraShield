# TerraShield 2.0 — Engineering Handoff

**Date:** 30 December 2026  
**Role Completed:** Geospatial & Remote-Sensing Engineer (following Lead System Architect foundation)  
**Repository:** `https://github.com/Eurt-labs/TerraShield.git` (`main`)  
**Baseline Inherited:** `81024d5` (original scaffold) → `8fa88e0` (foundation handoff)  

> **Mandatory Truthfulness Rule:** Everything bundled under `data/demo/` is **synthetic test data**
> (`data_origin: "synthetic_demo"`). Live STAC HTTPS access (`earth-search.aws.element84.com`) is
> blocked by this sandboxed coding environment's network policy, so no real Sentinel-2 imagery has
> been downloaded yet (`scripts/fetch_singrauli_demo.py --download` is implemented and mocked/unit-tested).
> No neural network checkpoint is trained or bundled, and **no real-world Indian holdout accuracy
> metrics exist yet**.

---

## 1. Completed Functionality

1. **Repository & governance sync:** Connected workspace to `origin/main` (`81024d5`) without
   discarding existing work; merged local and remote rules into [`AGENTS.md`](../AGENTS.md);
   added [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](TerraShield_Master_Coding_Agent_Prompt.md),
   [`README.md`](../README.md), [`CHANGELOG.md`](../CHANGELOG.md), [`LICENSE`](../LICENSE)
   (pending-team-decision notice), and [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).
2. **Core bug fixes:**
   - `services/api/app/config.py`: fixed `PROJECT_ROOT` from `parents[4]` to `parents[3]`.
   - `services/api/app/repositories/db.py`: replaced `INSERT OR REPLACE` in `upsert_case` with
     `INSERT ... ON CONFLICT(case_id) DO UPDATE` to preserve SQLite foreign keys; added
     `schema_migrations`, `users`, `aois`, `source_registry`, `scenes`, and missing indexes;
     enforced valid starting statuses in `review_plan` and `review_recommendation_item`.
   - `evidence/manifest/builder.py`: added duplicate ZIP archive entry rejection (blocks zip shadowing).
   - `geospatial/preprocess/alignment.py`: restricted `np.nanmedian` to `epoch_valid` pixels to
     eliminate `All-NaN slice encountered` runtime warnings on masked pixels.
   - `services/api/app/services/exporter.py` and `services/api/app/services/pipeline.py`: removed
     unused `sha256_file` import and sorted imports via Ruff.
3. **Backend API & bounded jobs:** Implemented FastAPI app (`services/api/app/main.py`),
   `BoundedJobRunner` (`services/api/app/jobs/runner.py`), and 32-path / 37-operation versioned
   API router (`services/api/app/api/routes.py`) covering system health/readiness, demo auth tokens,
   source registry, demo sites, STAC/local scene search, bounded async analyses, cases, context
   features, optimistic-concurrency reviews (`409 Conflict`), consent-gated field observations,
   evidence bundle export & tamper verification, deterministic gated recommendations, recovery plans,
   tasks, monitoring observations/recurrence flags, and hash-chained audit verification.
4. **OpenAPI contract & DB migrations:** Added `scripts/export_openapi.py`, exported
   [`docs/openapi.json`](openapi.json) (**32 paths / 37 HTTP operations**),
   [`services/api/migrations/001_initial_sqlite.sql`](../services/api/migrations/001_initial_sqlite.sql),
   and target design reference [`services/api/migrations/002_postgis_target.sql`](../services/api/migrations/002_postgis_target.sql).
5. **Evidence CLI verifier:** Added `evidence/verify_cli.py` for standalone ZIP integrity checks.
6. **Offline synthetic demo fixture:** Added `scripts/seed_demo.py`, `data/demo/manifest.json`, and
   14 deflated synthetic GeoTIFFs (~5.7 KB total) in `data/demo/toy_grid/` reproducing the exact
   `4 × 400 m² = 1,600 m² = 0.16 ha` UTM measurement, isolated-pixel filtering, SCL cloud masking
   with dilation, and `synthetic_demo` permit boundary overlay.
7. **Frontend foundation (`apps/web/`):** Scaffolded React 19 + TypeScript + Vite + MapLibre GL JS +
   Recharts workspace with design tokens (`src/styles/tokens.css`), accessible landmarks/skip-link/focus
   rings/`aria-current="page"`, typed API client (`src/api/`), feature boundary READMEs, and Vitest test.
8. **CI, Docker stub, ML & data boundaries:** Added `.github/workflows/ci.yml`, `docker-compose.yml`
   (untested locally), `scripts/fetch_singrauli_demo.py` (discovery skeleton), `data/labels/README.md`,
   `data/manifests/README.md`, `ml/datasets/README.md`, `ml/train/README.md`, and
   `ml/model_cards/baseline-spectral-v1.md`.
9. **Test suite:** Added 5 pytest modules (19 tests covering geospatial math, restoration hard gates
   & MCDA `4.00 / 3.70 / 3.15`, evidence tamper/traversal/audit chain, ML metrics/spatial splits, and
   full end-to-end offline API lifecycle) plus 1 Vitest component test.

---

## 2. Files Created & Modified Since Baseline (`81024d5`)

### Modified Files (7 from baseline `81024d5`)
- `AGENTS.md` — merged local instructions with remote rules and exact module boundaries
- `evidence/manifest/builder.py` — duplicate ZIP entry rejection
- `geospatial/preprocess/alignment.py` — guarded `np.nanmedian` over `epoch_valid` pixels
- `pyproject.toml` — ruff lint ignores (`B008`, `E501`) with rationale
- `services/api/app/config.py` — fixed `PROJECT_ROOT` (`parents[3]`)
- `services/api/app/repositories/db.py` — added schema tables/indexes, `ON CONFLICT DO UPDATE`, approval guards
- `services/api/app/services/exporter.py` — removed unused import (`ruff --fix`)
- `services/api/app/services/pipeline.py` — sorted imports (`ruff --fix`)

### Created Files
- **Repo root & CI:** `.github/workflows/ci.yml`, `CHANGELOG.md`, `LICENSE`, `README.md`, `THIRD_PARTY_NOTICES.md`, `docker-compose.yml`, `uv.lock`
- **API, jobs, migrations & evidence CLI:** `services/api/app/main.py`, `services/api/app/api/routes.py`, `services/api/app/jobs/runner.py`, `services/api/migrations/001_initial_sqlite.sql`, `services/api/migrations/002_postgis_target.sql`, `evidence/verify_cli.py`
- **Scripts & ML boundaries:** `scripts/export_openapi.py`, `scripts/fetch_singrauli_demo.py`, `scripts/seed_demo.py`, `ml/datasets/README.md`, `ml/train/README.md`, `ml/model_cards/baseline-spectral-v1.md`
- **Data fixtures & docs:** `data/demo/manifest.json`, `data/demo/toy_grid/{before_2019,after_2026}_{B02,B03,B04,B08,B11,B12,SCL}.tif` (14 files, all `synthetic_demo`), `data/labels/README.md`, `data/manifests/README.md`
- **Web app (`apps/web/`):** `index.html`, `package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `src/main.tsx`, `src/vite-env.d.ts`, `src/styles/tokens.css`, `src/api/client.ts`, `src/api/types.ts`, `src/app/App.tsx`, `src/components/README.md`, `src/features/{analyses,cases,map,recommendations,recovery,sources}/README.md`, `tests/setup.ts`, `tests/App.test.tsx`
- **Tests:** `tests/test_api_integration.py`, `tests/test_evidence.py`, `tests/test_geospatial.py`, `tests/test_ml_utils.py`, `tests/test_restoration.py`
- **Documentation (`docs/`):** `TerraShield_Master_Coding_Agent_Prompt.md`, `HANDOFF.md`, `api-contract.md`, `architecture.md`, `data-card.md`, `database-schema.md`, `decision-log.md`, `demo-script.md`, `deployment.md`, `evaluation.md`, `implementation-roadmap.md`, `knowledge-card.md`, `model-card.md`, `openapi.json`, `privacy-security.md`, `source-registry.md`

---

## 3. Dependencies & Environment

- **Runtime verified:** Windows, Python `3.12.14` (managed via `uv 0.12.7`), Node.js `v24.18.0`, npm `11.16.0` (use `npm.cmd` in Windows PowerShell because `npm.ps1` execution policy is disabled).
- **Python lockfile:** [`uv.lock`](../uv.lock) (90 resolved packages; `uv lock --check` passed). Key installed versions: `fastapi==0.170.6`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `uvicorn==0.58.0`, `numpy==2.6.0`, `scipy==1.18.1`, `rasterio==1.5.2`, `shapely==2.2.0`, `pyproj==3.8.0`, `pystac-client==0.9.1`, `reportlab==4.5.1`, `pillow==12.3.0`, `cryptography==46.0.7`, `pytest==9.2.0`, `ruff==0.17.8`.
- **Frontend lockfile:** [`apps/web/package-lock.json`](../apps/web/package-lock.json). Runtime deps: `react@^19.0.0`, `react-dom@^19.0.0`, `maplibre-gl@^5.0.0`, `recharts@^2.15.0`. Dev deps: `typescript@^5.7.3`, `vite@^6.1.0`, `vitest@^3.0.5`, `jsdom@^26.0.0`, `@testing-library/react@^16.2.0`, `@testing-library/jest-dom@^6.6.3`.
- **Secrets / restricted data check:** Zero `.env`, `*.pem`, `*.key`, `*.db`, `*.sqlite*`, model checkpoints, `node_modules/`, `.venv/`, or `data/{raw,processed,runtime,exports}/*` content files are tracked (only `.gitkeep` placeholders). Tracked secret-pattern scan returned zero matches.

---

## 4. Verification Results (Post-Fix)

See [`docs/evaluation.md`](evaluation.md) for the exact recorded run summary (updated after the `alignment.py` fix in this commit). All backend/frontend checks passed; production `npm audit --omit=dev` reported **0 vulnerabilities**.

---

## 5. Unresolved Issues, Warnings & Known Limitations

1. **Dev-only npm vulnerabilities (5 total):** `npm audit --omit=dev` is **0 vulnerabilities**, while full `npm audit` flags `vitest` / `@vitest/mocker` / `tinypool` (`<=2.1.1`) and `jsdom` -> `parse5` (fix requires breaking major bumps to `vitest@5.1.2` / `jsdom@31.3.0`). Upgrade deliberately with full frontend test verification rather than running `npm audit fix --force` blindly.
2. **`recharts@2.15.4` deprecation warning:** Recharts v2 is deprecated in favor of v3; evaluate upgrading before building monitoring charts in `src/features/recovery/`.
3. **Python deprecation warnings (non-fatal):** `geospatial/` is now **zero-warning** (migrated to Shapely 2.x `shapely.transform`); 1 remaining `shapely.ops.transform()` warning sits inside `services/api/app/services/pipeline.py:201`, and Starlette's `TestClient` emits a deprecation notice recommending `httpx2`.
4. **No real cached satellite imagery yet:** All 3 sites in `data/demo/manifest.json` (`toy-grid-demo`, `synth-forest-persistence-demo`, `synth-hard-negative-demo`) are `synthetic_demo`. `scripts/fetch_singrauli_demo.py --download` now implements clipped COG caching and provenance manifest writing, but live network access to `earth-search.aws.element84.com` must be run outside the offline sandbox to cache genuine Singrauli Sentinel-2 L2A scenes.
5. **No trained neural ML model or real holdout evaluation:** Active detector is `spectral-baseline-screen` (`is_trained_model: false`, `calibrated: false`). Real-world accuracy, precision, recall, F1, IoU, and FP/km² remain unevaluated (`null`).
6. **Frontend scope still at shell level:** `apps/web/src/api/types.ts` currently covers overview/shell contracts only; MapLibre swipe map, Case Detail/Review panel, Evidence Export/Verify UI, Recommendations/MCDA table, Recovery Task board, and Recharts monitoring charts remain to be built inside `apps/web/src/features/`.
7. **Deferred API endpoints & infra:** Dynamic tile endpoint (`GET /api/v1/tiles/{layer_id}/{z}/{x}/{y}`) and cooperative job cancellation (`POST /api/v1/analyses/{job_id}/cancel`) are not implemented yet. `docker-compose.yml` and `002_postgis_target.sql` are untested locally (Docker/PostgreSQL not installed).
8. **Auth & licensing:** `X-Demo-Role` is strictly for local `offline_demo` mode (replace with real IdP/OIDC before any deployment). `LICENSE` is a pending-team-decision placeholder. External guidance sources (`SER-2026`, `FAO-*`, `MOC-INDIA-2025`, `CCO-CLOSURE-2025`) are `metadata_only_pending_specialist_review`.

---

## 6. Instructions for the Next Coding Agents

1. **Before writing code:** Read [`AGENTS.md`](../AGENTS.md), [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](TerraShield_Master_Coding_Agent_Prompt.md), [`docs/implementation-roadmap.md`](implementation-roadmap.md), and this file.
2. **Contract changes:** If modifying `services/api/app/domain/{enums,schemas}.py` or `routes.py`, regenerate `docs/openapi.json` (`uv run python scripts/export_openapi.py`), update `apps/web/src/api/types.ts`, update `docs/api-contract.md`, and re-run `tests/test_api_integration.py`.
3. **Recommended parallel next tasks:**
   - **Geospatial / Data follow-up:** Run `scripts/fetch_singrauli_demo.py --dry-run` and `--download` in an environment with outbound HTTPS access to cache a real public Singrauli Sentinel-2 L2A dry-season pair under `data/raw/cache/` (verifying actual `raster:bands` scale/offset and cloud cover), and register it in `data/manifests/` without committing restricted raw layers. Also wire `evaluate_receptor_overlays` and `evaluate_temporal_persistence` into `services/api/app/services/pipeline.py` when ready.
   - **Frontend agent:** Expand `apps/web/src/api/types.ts` and `client.ts` against `docs/openapi.json`, then implement MapLibre GL JS offline layer/swipe viewer (`features/map/`), case detail & review panel (`features/cases/`), recommendations & MCDA table (`features/recommendations/`), and recovery plan/Recharts monitoring timeline (`features/recovery/`). Evaluate Recharts v3 and Vitest/jsdom upgrades in a dedicated dependency PR.
   - **ML agent:** Download and verify terms for Jasansky et al. (2024) labels (Zenodo 14195737) before building a dataset loader and compact 6-band U-Net trainer with `ml/splits/spatial.py` (keeping an isolated Indian holdout).
   - **QA / Integration agent:** Run offline end-to-end verification (no network), add Playwright E2E coverage, confirm clean-clone setup, and update `CHANGELOG.md` + `docs/evaluation.md` + `docs/HANDOFF.md`.
4. **Local setup & verification commands:**
   ```bash
   cp .env.example .env
   uv sync --extra dev --extra signing
   uv run python scripts/seed_demo.py
   uv run ruff check services geospatial ml restoration evidence scripts tests
   uv run pytest -v
   uv run uvicorn app.main:app --app-dir services/api --reload --port 8000
   # Frontend (use npm.cmd on Windows PowerShell if npm.ps1 is blocked):
   cd apps/web && npm ci && npm run typecheck && npm test && npm run build
   ```
5. **Commit hygiene:** Exclude `.env`, `*.pem`, `*.key`, `*.db`, checkpoints, `data/raw/*`, `data/processed/*`, `data/runtime/*`, `data/exports/*`, `.venv/`, and `node_modules/`. Record every change in `CHANGELOG.md` and push cleanly to `https://github.com/Eurt-labs/TerraShield.git`.
