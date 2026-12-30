# TerraShield 2.0 — Final Engineering Handoff (`v1.0.0-qa-integration`)

**Date:** 30 December 2026  
**Role Completed:** Final QA & Integration Engineer (`v1.0.0-qa-integration` — completing the 6-role build from Lead Architect `v0.1.0` through Frontend `v0.6.0`)  
**Repository:** `https://github.com/Eurt-labs/TerraShield.git` (`main`)  
**Commit Chain:** `81024d5` → `8fa88e0` (`v0.1.0`) → `38a4193` (`v0.2.0`) → `7bd9cd7` (`v0.3.0`) → `41125a1`/`608bdfb`/`3ab335c` (`v0.4.0`) → `e0732cd`/`be7a16a`/`99eaf73` (`v0.5.0`) → `34da4e7`/`95c88b1`/`abf9e86` (`v0.6.0`) → `7515101`/`2d35611` (`v1.0.0-qa-integration`)  

> **Mandatory Truthfulness Rule:** All 3 bundled fixtures under `data/demo/` are `synthetic_demo`,
> active detection uses uncalibrated spectral heuristics (`is_trained_model: false`, `calibrated: false`),
> **no real-world Indian holdout accuracy metrics exist yet (`null`)**, `LLM_PROVIDER=disabled` by
> default (optional RAG tested only with mock `CallableLLMProvider`), and all 11 curated ecological/policy
> sources remain `metadata_only_pending_specialist_review` or `catalogued_not_downloaded`.

---

## 1. Completed Functionality Across All Roles (`v0.1.0` → `v1.0.0`)

### Final QA & Integration Phase (`v1.0.0-qa-integration`, `7515101` / `2d35611`)
1. **Forest water-mask parity fix (`geospatial/indices/spectral.py`, `configs/thresholds.yaml`):**
   - Added `after_mndwi_max: 0.10` to `screen_forest_disturbance()`, fixing a genuine `0.36 ha`
     seasonal-water false positive (`ΔMNDWI +0.9846`) on `synth-hard-negative-demo` (`0` false positives now).
2. **Security & evidence-integrity hardening:**
   - `services/api/app/api/security.py` & `main.py`: switched `log_http_event()` to `json.dumps()` and
     added `sanitize_request_id()` stripping unsafe characters from `X-Request-ID`.
   - `services/api/app/api/auth.py`: sanitized `X-Demo-Actor` against quotes, backslashes, and control chars.
   - `evidence/manifest/builder.py`: enforced actual streamed uncompressed byte count `<= max_total_uncompressed_bytes`
     (defending against forged-header zip bombs) and handled malformed `manifest.sig.json` cleanly
     (`signature_checked=True, signature_valid=False`).
3. **API contract consistency & deprecation cleanup (`routes.py`, `main.py`):**
   - Bumped version to `1.0.0` (synced `health().version` with `app.version`), returned live
     `rec_service.mode` (`rules_plus_bm25`) on `/api/v1/config/public`, added `_origin_visible_to`
     guard for job-level artifacts without `case_id`, and replaced all 11 deprecated
     `HTTP_422_UNPROCESSABLE_ENTITY` constants with `HTTP_422_UNPROCESSABLE_CONTENT` (`0` app warnings).
4. **Frontend bundle optimization (`apps/web/vite.config.ts`):**
   - Added `manualChunks` for `react-vendor` (`253.82 kB`) and `charts-vendor` (`377.09 kB`), reducing
     entry `index-*.js` from `744.96 kB` to `111.76 kB` (`28.54 kB` gzip).
5. **10-step E2E acceptance suite & live Uvicorn probe (`tests/test_e2e_acceptance_demo.py`):**
   - Automated all 10 Master Brief §15.5 steps across all 3 `synthetic_demo` fixtures, RBAC, `409`
     concurrency, CLI `evidence.verify_cli` pass/tamper fail, `verify-upload`, zip-bomb/malformed-sig
     guards, 7-gate recommendations, blocked tasks, recurrence + 30-day duplicate suppression, reopening,
     and global hash-chained audit verification.
   - Live Uvicorn loopback probe (`127.0.0.1:8013`) verified `/health`, `/ready`, `/config/public`,
     `/demo/sites`, `/sources`, and all security headers + `Cache-Control: no-store`.
6. **Documentation finalized:** `docs/demo-script.md`, `docs/deployment.md`, `docs/evaluation.md`
   (Master Brief §16 P0 checklist), `docs/decision-log.md` (`ADR-008`), `README.md`, `CHANGELOG.md`.

### Complete Subsystem Summary
- **Geospatial (`v0.2.0` + `v1.0.0`):** STAC `fetch_window()` / `/vsicurl/`, SHA-256 cache, windowed
  compositing, COG export, `NDVI/NBR/NDMI/MNDWI/BSI`, `MNDWI <= 0.10` water exclusion on mine & forest
  screens, temporal persistence, geodesic area math, receptor overlays, 3 `synthetic_demo` sites (`55.2 KB`).
- **AI/ML (`v0.3.0`):** Dataset catalog/loader, spatial leakage verifier, `SpectralBaselineAdapter` /
  `ForestBaselineAdapter`, pure-NumPy linear baseline, optional PyTorch U-Net/Siamese adapters,
  calibration utilities, `ml/evaluate/latest_synthetic_verification.json` (`real_world_accuracy_evaluated: false`).
- **Backend & Security (`v0.4.0` + `v1.0.0`):** FastAPI `1.0.0` (`35 paths / 40 ops`), SQLite WAL +
  migrations `001`/`002` (idempotency keys + append-only triggers), rate limiting (`429`), BOLA scoping,
  cooperative `/cancel`, Ed25519 verify, `verify-upload`, JSON-safe logging, streamed zip-bomb protection.
- **Environmental Intelligence (`v0.5.0`):** Impact receptor screening, `what_to_check_next`, `rules-v1.1`
  (11 rules, 7 hard gates), prompt-injection guard, `BM25KnowledgeIndex`, optional validated RAG
  (`LLM_PROVIDER=disabled`), tie-aware MCDA + `/compare`, `blocked` draft tasks, semantic/seasonal monitoring.
- **Frontend (`v0.6.0` + `v1.0.0`):** Original map-first React 19 + TypeScript + Vite + offline
  MapLibre GL JS (SVG grid fallback) + Recharts UI wired to all `35 paths / 40 ops` with explicit
  `synthetic_demo` / uncalibrated disclosures and chunk-split production build.

---

## 2. Files Created & Modified in Final QA Phase (`abf9e86..2d35611`)

### Created Files
- `tests/test_e2e_acceptance_demo.py` — 10-step offline acceptance demo + CLI tamper + malformed-sig/zip-bomb tests

### Modified Files
- `geospatial/indices/spectral.py` — added `after_mndwi_max: 0.10` water exclusion to `screen_forest_disturbance()`
- `configs/thresholds.yaml` — documented `after_mndwi_max: 0.10` under `baseline_forest_disturbance`
- `evidence/manifest/builder.py` — streamed decompressed byte limit + safe malformed `manifest.sig.json` handling
- `services/api/app/api/security.py` — `json.dumps()` log serialization + `sanitize_request_id()`
- `services/api/app/api/auth.py` — sanitized `X-Demo-Actor`
- `services/api/app/main.py` — `version="1.0.0"`, `sanitize_request_id()`, `HTTP_422_UNPROCESSABLE_CONTENT`
- `services/api/app/api/routes.py` — synced `health().version`, live `rec_service.mode`, job-level artifact BOLA guard, `HTTP_422_UNPROCESSABLE_CONTENT`
- `apps/web/vite.config.ts` — `manualChunks` (`react-vendor`, `charts-vendor`)
- `docs/openapi.json` — re-exported (**35 paths / 40 HTTP operations**, version `1.0.0`)
- `ml/evaluate/latest_synthetic_verification.json` — refreshed after `screen_forest_disturbance()` fix
- `docs/demo-script.md`, `docs/deployment.md`, `docs/evaluation.md`, `docs/decision-log.md` (`ADR-008`), `README.md`, `CHANGELOG.md`

---

## 3. Dependencies & Environment

- **No new Python or Node dependencies were added in `v1.0.0-qa-integration`.**
- Verified lockfiles: `uv.lock` (**90 resolved packages**) and `apps/web/package-lock.json` (`0` prod vulns in prior `v0.1.0` run; `npm audit` endpoint blocked in offline sandbox).
- Zero secrets, `.env`, `*.pem`, `*.key`, `*.db`, model weights, `dist/`, `node_modules/`, or `data/raw/*` payloads tracked.

---

## 4. Final Verification Results (Freshly Executed)

- **Backend lint (`ruff`):** `All checks passed!`
- **Backend tests (`pytest -v`):** **44 passed, 2 warnings in 12.22s** (`0` errors, `0` app deprecation warnings, `0` Shapely warnings)
- **Live FastAPI Uvicorn probe:** Passed (`version: 1.0.0`, `ready`, `3` sites, `11` sources, `11` rules, `rules_plus_bm25`, all security headers + `Cache-Control: no-store`)
- **OpenAPI & lockfile:** **35 paths / 40 HTTP operations** (zero diff on re-export); `uv lock --check` passed (`90` packages)
- **Frontend (`apps/web/`):** `tsc --noEmit` exit `0`, Vitest **2 files / 6 tests passed** (`3.84s`), `vite build` **`4.30s`** (`index` `111.76 kB`, `react-vendor` `253.82 kB`, `charts-vendor` `377.09 kB`, lazy `maplibre-gl` `1,059.47 kB`)
- **Secret / restricted-data scan:** `git ls-files` restricted path check empty.

---

## 5. Unresolved Issues & Known Limitations (Explicitly Disclosed)

1. **Real-browser Playwright E2E:** `playwright` is not installed locally; E2E ran via FastAPI HTTP + `evidence.verify_cli` + `jsdom` component tests.
2. **Real imagery & ML holdout:** All bundled fixtures are `synthetic_demo`; active detection is uncalibrated (`is_trained_model: false`, `india_holdout: null`). Run `scripts/fetch_singrauli_demo.py --download` and Jasansky (2024) download/training outside the offline sandbox.
3. **Offline/uninstalled tools:** `npm audit --omit=dev` is blocked in sandbox (`403` to `registry.npmjs.org`); Docker/PostgreSQL are not installed locally, so `docker-compose.yml` and `002_postgis_target.sql` were not executed.
4. **Governance & production hardening:** Team must select a `LICENSE`, have specialists review all 11 metadata-only guidance sources, and complete the production checklist in [`docs/deployment.md`](deployment.md) (OIDC, PostGIS + WORM audit storage, Redis rate limiter, durable queue, KMS signing) before any non-local deployment.

---

## 6. Instructions for Next Team / P1 Agent

1. **Demo day / reviewer quickstart:** Follow [`docs/demo-script.md`](demo-script.md) (10-step walkthrough) and [`docs/deployment.md`](deployment.md) (setup & troubleshooting).
2. **P1 enhancements (outside offline hackathon MVP):**
   - Run Playwright against live Chromium/Firefox/Edge with Uvicorn + Vite running locally.
   - Fetch real Singrauli Sentinel-2 L2A COGs outside sandbox, evaluate an independent Indian holdout, and train `ml/train/train_mine_unet.py` only when GPU + verified labels are available.
   - Optionally add `GET /api/v1/tiles/{layer_id}/{z}/{x}/{y}`, replace `httpx` test warning if `httpx2` is adopted, and review dev-only npm advisories (`vitest`/`jsdom`).
3. **Regression commands:**
   ```bash
   uv run ruff check services geospatial ml restoration evidence scripts tests
   uv run pytest -v
   uv run python scripts/export_openapi.py
   # Frontend (use npm.cmd on Windows PowerShell if npm.ps1 is blocked):
   cd apps/web && npm run typecheck && npm test && npm run build
   ```
