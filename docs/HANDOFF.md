# TerraShield 2.0 — Engineering Handoff

**Date:** 30 December 2026  
**Role Completed:** Backend & Cybersecurity Engineer (`v0.4.0-backend-security`, following AI/ML `v0.3.0-ml`, Geospatial `v0.2.0-geospatial`, and Lead Architect `v0.1.0-foundation`)  
**Repository:** `https://github.com/Eurt-labs/TerraShield.git` (`main`)  
**Commit Chain:** `81024d5` → `8fa88e0` (`v0.1.0`) → `38a4193` (`v0.2.0`) → `7bd9cd7` (`v0.3.0`) → `41125a1` / `608bdfb` (`v0.4.0-backend-security`)  

> **Mandatory Truthfulness Rule:** All bundled demo imagery under `data/demo/` is `synthetic_demo`,
> active detectors are uncalibrated spectral heuristics (`is_trained_model: false`, `calibrated: false`),
> and **no real-world Indian holdout accuracy metrics exist yet (`null`)**. SQLite append-only triggers
> harden app-layer integrity but do not protect against an OS user modifying the database file.

---

## 1. Completed Functionality

### Backend & Cybersecurity Phase (`v0.4.0-backend-security`)
1. **Security hardening (`services/api/app/api/security.py`, `config.py`, `main.py`):**
   - `Settings.validate_security_posture()` refuses startup outside `offline_demo`/dev if
     `DEMO_AUTH_ENABLED=true` or `AUTH_SECRET` is weak/placeholder (`< 32` chars).
   - Thread-safe `SlidingWindowRateLimiter` returning `429 RATE_LIMITED` + `Retry-After` (health/ready exempt).
   - Structured safe JSON request logging (`log_http_event` — never logs auth headers, tokens, or bodies).
   - Response headers: `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
     `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store` on `/api/` routes.
   - `sanitize_download_filename()` and `sanitize_free_text()` applied across headers and user notes.
2. **Persistence & migration `002_backend_security_sqlite.sql` (`services/api/app/repositories/db.py`):**
   - Added `idempotency_keys` table, provenance indexes, and SQLite `BEFORE UPDATE` / `BEFORE DELETE`
     append-only triggers on `audit_events` (tested to raise `IntegrityError`).
   - Added `save_aoi()` / `list_aois()`, `upsert_scene()` / `list_scenes()` (stripping expiring `href`s),
     `sync_source_registry()` on startup, `cancel_job()`, and `list_applied_migrations()` (exposed in `/ready`).
3. **API contract upgrades (`services/api/app/api/routes.py`, `docs/openapi.json` — 34 paths / 39 ops):**
   - `POST /api/v1/analyses`: optional `Idempotency-Key` deduplication.
   - `POST /api/v1/analyses/{job_id}/cancel`: cooperative cancellation (`BoundedJobRunner` `Event` flags).
   - `POST /api/v1/evidence/verify-upload`: bounded multipart ZIP integrity verification (`413` over
     `MAX_UPLOAD_BYTES`, zip-slip/duplicate/tamper/Ed25519 checks).
   - `GET /api/v1/cases/{case_id}/context`: now includes `receptor_overlays` and `persistence`.
   - Consistent BOLA/object-level scoping returning `404` for restricted items when caller is
     `demo_viewer` across jobs, cases, plans, monitoring, evidence verify, and artifact downloads
     (`Content-Disposition: attachment`, `nosniff`, `private, no-store`); `/audit` requires `read_cases`.
   - Field observation `lat`/`lon` pair consistency validation (`422`).
4. **Full geospatial + ML orchestration (`services/api/app/services/pipeline.py`, `exporter.py`):**
   - Integrated `InferencePipeline` (`SpectralBaselineAdapter` + `ForestBaselineAdapter`),
     `check_radiometric_compatibility()`, `check_same_season_compatibility()`, optional
     `prior_forest_mask` + follow-up matched-season persistence (`synth-forest-persistence-demo` produces
     `persistent_disturbance` with `9` persistent / `4` transient px), `evaluate_receptor_overlays()`
     (`SYNTH-STREAM-01` distance in metres), `render_quality_png()` (bundled into exported ZIP),
     `compute_image_overlay_bounds_wgs84()`, geodesic area cross-check, and safe `code_commit`.
   - Migrated `pipeline.py` to `transform_geometry_crs()` — **0 Shapely deprecation warnings repo-wide**.
5. **Ed25519 verification (`evidence/sign/ed25519.py`):**
   - Added `derive_public_key_pem()` and wired public-key verification into both
     `POST /api/v1/evidence/{bundle_id}/verify` and `/verify-upload` (tested end-to-end with an
     ephemeral key generated inside `tmp_path`).
6. **Tests:** Added `tests/test_security_and_backend.py` (total suite: **34 passed, 3 warnings**).

### Prior Completed Phases
- **`v0.3.0-ml` (`7bd9cd7`):** Dataset catalog/loader, spatial leakage verifier, linear & optional
  PyTorch U-Net/Siamese adapters, `InferencePipeline`, training scripts, ECE/threshold calibration,
  synthetic verification benchmark (`ml/evaluate/latest_synthetic_verification.json`).
- **`v0.2.0-geospatial` (`38a4193`):** STAC `fetch_window()` / `/vsicurl/`, `DatasetCacheManager`,
  `DatasetManager`, windowed compositing, COG export, temporal persistence, geodesic math, receptor
  overlays, quality PNG + MapLibre bounds, 3 `synthetic_demo` sites (`55.2 KB`), `fetch_singrauli_demo.py --download`.
- **`v0.1.0-foundation` (`8fa88e0`):** Monorepo scaffold, SQLite schema, evidence bundler/CLI,
  deterministic restoration engine, accessible React 19 + Vite shell, `uv.lock`, `package-lock.json`, CI.

---

## 2. Files Created & Modified in Backend/Security Phase (`7bd9cd7..608bdfb`)

### Created Files
- `services/api/app/api/security.py` — rate limiter, filename/text sanitizers, safe JSON logging
- `services/api/migrations/002_backend_security_sqlite.sql` — `idempotency_keys`, indexes, append-only triggers
- `tests/test_security_and_backend.py` — posture, rate limit, idempotency, cancel, BOLA, triggers, Ed25519, upload tests

### Modified Files
- `.env.example` — added `EVIDENCE_PUBLIC_KEY_PATH`, `RATE_LIMIT_ENABLED`, `RATE_LIMIT_REQUESTS_PER_MINUTE`
- `evidence/sign/ed25519.py` — `derive_public_key_pem()`
- `services/api/app/config.py` — `validate_security_posture()`, rate-limit & public-key settings
- `services/api/app/jobs/runner.py` — cooperative cancellation events
- `services/api/app/repositories/db.py` — migration 002, idempotency, AOIs, scenes, source sync, `cancel_job()`
- `services/api/app/services/pipeline.py` — full `geospatial/` + `ml/` integration + cancel checks + `transform_geometry_crs()`
- `services/api/app/services/exporter.py` — `quality_mask_png` inclusion + safe `code_commit`
- `services/api/app/main.py` — posture check, source sync, rate-limit middleware, headers, safe logging
- `services/api/app/api/routes.py` — `/cancel`, `/verify-upload`, `Idempotency-Key`, BOLA scoping, Ed25519 verify, `HTTP_413_CONTENT_TOO_LARGE`
- `docs/openapi.json` — regenerated (**34 paths / 39 HTTP operations**)
- `README.md`, `CHANGELOG.md`, `docs/api-contract.md`, `docs/database-schema.md`, `docs/privacy-security.md`, `docs/evaluation.md`, `docs/HANDOFF.md`

---

## 3. Dependencies & Environment

- **No new Python or Node dependencies were added in `v0.4.0-backend-security`.**
- Verified lockfiles: `uv.lock` (90 resolved packages) and `apps/web/package-lock.json` (`0` prod vulns; `5` dev-only advisories in `vitest`/`jsdom`).
- Zero secrets, `.env`, `*.pem`, `*.key`, `*.db`, model weights, or `data/raw/*` content files tracked.

---

## 4. Verification Results

- **Ruff:** `All checks passed!` (exit 0)
- **Pytest:** **34 passed, 3 warnings in 6.67s** (0 Shapely warnings; 3 remaining are Starlette `httpx`, `HTTP_422_UNPROCESSABLE_ENTITY` deprecation, and intentional duplicate-ZIP test warning)
- **OpenAPI:** **34 paths / 39 HTTP operations** in `docs/openapi.json` (zero diff on re-export)
- **Lockfile & secrets:** `uv lock --check` passed (90 packages resolved); `git ls-files` and `git grep` secret/restricted-data scans returned 0 matches
- **Frontend (`apps/web/`, unmodified in `v0.4.0`):** `npm.cmd run typecheck` passed, `vitest run` **1/1 passed** (`2.48s`), `vite build` passed (`1.03s`)

---

## 5. Unresolved Issues & Known Limitations

1. **Frontend UI still at shell level:** Build MapLibre GL JS overlay/swipe map (consuming `overlay_bounds_wgs84` and `quality_mask_png`), case detail/review drawer, `receptor_overlays` & `persistence` panels, evidence export & `verify-upload` UI, MCDA comparison table, recovery task board, and Recharts monitoring timeline inside `apps/web/src/features/`.
2. **Real imagery & ML holdout pending:** All bundled fixtures are `synthetic_demo`; live Singrauli Sentinel-2 L2A fetch (`scripts/fetch_singrauli_demo.py --download`) and Jasansky (2024) download/training require outbound network outside the offline sandbox.
3. **Production infrastructure:** Replace in-memory `SlidingWindowRateLimiter`, SQLite triggers, `BoundedJobRunner`, and local `X-Demo-Role` auth with Redis, PostgreSQL/PostGIS (`002_postgis_target.sql`) + external WORM anchor, durable worker queue, and real IdP/OIDC before any non-local deployment.
4. **Deferred P1 items:** Dynamic tile endpoint (`GET /api/v1/tiles/{layer_id}/{z}/{x}/{y}`), `HTTP_422_UNPROCESSABLE_CONTENT` cleanup across `routes.py`, dev-only npm advisory upgrades (`vitest`/`jsdom`), Recharts v3 evaluation, `LICENSE` team decision, and specialist review of `sources.yaml`/`rules.yaml`.

---

## 6. Instructions for the Next Coding Agents

1. **Read first:** [`AGENTS.md`](../AGENTS.md), [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](TerraShield_Master_Coding_Agent_Prompt.md), [`docs/api-contract.md`](api-contract.md), and this file.
2. **Recommended next roles:**
   - **Frontend / Web GIS agent:** Expand `apps/web/src/api/types.ts` and `client.ts` against `docs/openapi.json` (34 paths / 39 ops), then build the full accessible map-first workflow (`features/map/`, `features/analyses/`, `features/cases/`, `features/recommendations/`, `features/recovery/`, `features/sources/`) including `POST /api/v1/evidence/verify-upload` tamper demo and `POST /api/v1/analyses/{job_id}/cancel`.
   - **Restoration / QA agent:** Expand specialist-review checklists, add Playwright E2E tests covering the 10-step acceptance demo (Section 15.5 of Master Brief), and confirm clean-clone offline execution.
   - **Optional ML / Live-data run (outside sandbox):** Fetch public Singrauli Sentinel-2 L2A COGs via `scripts/fetch_singrauli_demo.py --download`, verify terms for Jasansky et al. (2024), and benchmark with `ml/evaluate/metrics.py`.
3. **Verification commands:**
   ```bash
   uv run ruff check services geospatial ml restoration evidence scripts tests
   uv run pytest -v
   uv run python scripts/export_openapi.py
   # Frontend (use npm.cmd on Windows PowerShell if npm.ps1 is blocked):
   cd apps/web && npm run typecheck && npm test && npm run build
   ```
