# Evaluation & Final QA Report (`v1.0.0-qa-integration` — 2026-12-30)

> **Truthfulness notice:** No real-world satellite detection accuracy, F1, IoU, calibration curve,
> or ecological recovery metrics have been measured yet because no independent labeled Indian
> holdout dataset has been downloaded or annotated. **Never cite synthetic code-verification
> numbers below as real-world accuracy.**

## 1. Real-World Model Evaluation Status (`india_holdout`)
| Model | Evaluated on Real Holdout? | Precision | Recall | F1 | IoU | Dice | Area Error | FP/km² |
|---|---|---|---|---|---|---|---|---|
| `spectral-baseline-screen` (`baseline-v1`) | **No** | `null` | `null` | `null` | `null` | `null` | `null` | `null` |
| `spectral-forest-baseline` (`forest-baseline-v1`) | **No** | `null` | `null` | `null` | `null` | `null` | `null` | `null` |
| `numpy-logistic-mine-baseline` (`linear-v1`) | **No** | `null` | `null` | `null` | `null` | `null` | `null` | `null` |
| `compact-unet-6band` (planned P1) | **No** | `null` | `null` | `null` | `null` | `null` | `null` | `null` |

## 2. Synthetic Code Verification ONLY (`ml/evaluate/latest_synthetic_verification.json`)
Measured via `.venv\Scripts\python.exe ml/evaluate/run_benchmark.py` (`evaluation_kind: "synthetic_code_verification_only"`, `real_world_accuracy_evaluated: false`):

| Adapter / Fixture | Origin | Precision | Recall | F1 | IoU | Area Error (ha) | Notes |
|---|---|---:|---:|---:|---:|---:|---|
| `spectral-baseline-screen` — `toy-grid-demo` (pre-MMU) | `synthetic_demo` | 0.6667 | 1.0000 | 0.8000 | 0.6667 | +0.08 | `InferencePipeline` MMU=4 outputs exact `0.16 ha` |
| `spectral-baseline-screen` — `synth-hard-negative-demo` | `synthetic_demo` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.00 | High-MNDWI water & `SCL=3` shadow excluded (`0` FP events) |
| `spectral-forest-baseline` — `synth-forest-persistence-demo` | `synthetic_demo` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.00 | `9` persistent / `4` transient px (`MNDWI <= 0.10` guard added in `v1.0.0`) |

## 3. Automated QA & Integration Verification Matrix (Measured 2026-12-30, Windows / Python 3.12.14 / Node 24.18.0)
| Check | Command | Result |
|---|---|---|
| Backend lint | `.venv\Scripts\ruff.exe check services geospatial ml restoration evidence scripts tests` | **Passed** (`All checks passed!`) |
| Backend unit, API, security, restoration & 10-step E2E suite | `.venv\Scripts\pytest.exe -v` | **44 passed, 2 warnings in 15.02s** (`0` app deprecation warnings; `0` Shapely warnings; 2 remaining: Starlette `httpx`, intentional duplicate-ZIP entry test) |
| Live FastAPI Uvicorn server probe | `uvicorn app.main:app --port 8013` + loopback probe | **Passed** (`version: 1.0.0`, `ready`, 3 sites, 11 sources, 11 rules, `rules_plus_bm25`, all security headers + `Cache-Control: no-store`) |
| Evidence CLI verifier (intact & tampered) | `python -m evidence.verify_cli` (inside `test_e2e_acceptance_demo.py`) | **Passed** (intact exit `0`, `verified: true`; tampered exit `1`, `verified: false`, `mismatched_files: ["README.txt"]`) |
| Synthetic ML benchmark CLI | `.venv\Scripts\python.exe ml/evaluate/run_benchmark.py` | **Passed** (`mine_micro_f1_synthetic: 0.8`, `forest_micro_f1_synthetic: 1.0`, `real_world_accuracy_evaluated: false`) |
| OpenAPI contract freshness | `.venv\Scripts\python.exe scripts/export_openapi.py` | **Passed** (**35 paths / 40 HTTP operations**, zero drift) |
| Python lockfile check | `uv lock --check` | **Passed** (`90` resolved packages) |
| Frontend typecheck / tests / build | `npm.cmd --prefix apps/web run typecheck && npm.cmd --prefix apps/web test && npm.cmd --prefix apps/web run build` | **Passed** (`typecheck` exit `0`, Vitest **6/6 passed** in 5.49s, `vite build` **7.65s**: `index` `111.76 kB`, `react-vendor` `253.82 kB`, `charts-vendor` `377.09 kB`, lazy `maplibre-gl` `1,059.47 kB`) |
| Frontend `npm audit --omit=dev` | `npm.cmd --prefix apps/web audit --omit=dev` | **Blocked by offline sandbox policy** (`403` to `registry.npmjs.org`; prior `v0.1.0` run reported `0` prod vulns / `5` dev-only advisories) |
| Real-browser Playwright E2E | N/A | **Not executed** (`playwright` not installed locally; API 10-step E2E + `jsdom` UI tests executed) |
| Live STAC discovery (`--dry-run`) | `scripts/fetch_singrauli_demo.py --dry-run` | **Blocked by sandbox network policy** (mocked STAC paths pass) |
| Docker Compose / PostGIS migration | N/A | **Not executed** (Docker/PostgreSQL not installed locally) |

## 4. Security & Integrity Bugs Caught and Fixed During QA (`v1.0.0-qa-integration`)
1. **Forest disturbance seasonal-water false positive (`geospatial/indices/spectral.py`, `configs/thresholds.yaml`):** `screen_forest_disturbance()` omitted `after_mndwi_max: 0.10`, causing `synth-hard-negative-demo` water pixels (`ΔMNDWI +0.9846`) to emit a false `0.36 ha` candidate. Fixed; all 3 hard-negative/demo fixtures now behave accurately (`0` false positives).
2. **JSON log injection (`services/api/app/api/security.py`, `main.py`):** Replaced string-interpolated JSON logging with `json.dumps()` and added `sanitize_request_id()` stripping quotes/newlines/control chars from incoming `X-Request-ID`.
3. **Header control-char sanitization (`services/api/app/api/auth.py`):** Sanitized `X-Demo-Actor` against control chars, quotes, and backslashes.
4. **Zip-bomb streamed byte guard & malformed signature handling (`evidence/manifest/builder.py`):** Enforced actual streamed decompressed byte count `<= max_total_uncompressed_bytes` (defending against forged ZIP headers) and caught malformed `manifest.sig.json` cleanly (`signature_checked=True, signature_valid=False`).
5. **Version/mode contract drift & artifact BOLA (`services/api/app/api/routes.py`, `main.py`):** Synced `health().version` with `app.version` (`1.0.0`), exposed live `rec_service.mode` (`rules_plus_bm25`) on `/api/v1/config/public`, added `_origin_visible_to` guard for job-level artifacts without `case_id`, and migrated all 11 deprecated `HTTP_422_UNPROCESSABLE_ENTITY` constants to `HTTP_422_UNPROCESSABLE_CONTENT`.
6. **Frontend bundle code-splitting (`apps/web/vite.config.ts`):** Added `manualChunks` for `react-vendor` and `charts-vendor`, cutting entry chunk `index-*.js` from `744.96 kB` to `111.76 kB` (`28.54 kB` gzip).

## 5. Master Brief §16 P0 Definition of Done Checklist
- [x] Pinned repository setup (`uv.lock`, `package-lock.json`), `.env.example`, zero tracked secrets/weights/restricted data.
- [x] Offline `synthetic_demo` fixtures execute end-to-end across AOI, screening, case generation, review, evidence, recommendations, draft plans, and monitoring.
- [x] Exact `0.16 ha` area check, cloud/nodata mask, alignment, missing/synthetic boundary, and hard-negative water exclusion tests pass.
- [x] Original map-first React UI (`TerraMap` + `BeforeAfterSwipe`) connected to all `35 paths / 40 ops` with explicit `synthetic_demo` / uncalibrated disclosures.
- [x] Review state machine, optimistic concurrency (`409`), RBAC/BOLA, and append-only audit hash chain enforced server-side.
- [x] Evidence bundle export, SHA-256 verification, CLI verifier, upload tamper check, and streamed zip-bomb guards pass.
- [x] Impact screening distinguishes known/unknown/synthetic/stale/not_applicable receptors and `"What must be checked next"`.
- [x] Deterministic cited recommendations (`rules-v1.1`, 11 rules, 7 hard gates) work offline; optional RAG disabled by default with strict fallback validation.
- [x] Draft recovery plans start unverified tasks as `blocked`, require `prerequisites_verified` to approve, and track `rejected_alternatives`.
- [x] Monitoring compares semantic method/season/coverage/targets, suppresses duplicate 30-day recurrence alerts, never auto-closes, and routes reopening to reviewers.
- [x] Truthful documentation complete: `README.md`, `architecture.md`, `api-contract.md`, `source-registry.md`, `data-card.md`, `model-card.md`, `knowledge-card.md`, `privacy-security.md`, `evaluation.md`, `demo-script.md`, `deployment.md`, `decision-log.md`, `CHANGELOG.md`, `HANDOFF.md`.
- [ ] **P1 / external-network follow-ups (explicitly disclosed):** Real Singrauli Sentinel-2 L2A COG download, Jasansky (2024) real-world Indian holdout ML evaluation, live Playwright browser run, Docker/PostGIS execution, and team `LICENSE` selection.
