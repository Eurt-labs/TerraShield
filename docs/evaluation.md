# Evaluation Report (`v0.4.0-backend-security` — 2026-12-30)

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

| Adapter / Fixture | Origin | TP | FP | FN | TN | Precision | Recall | F1 | IoU | Area Error (ha) | Runtime (ms) | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `spectral-baseline-screen` — `toy-grid-demo` (raw pre-MMU) | `synthetic_demo` | 4 | 2 | 0 | 327 | 0.6667 | 1.0000 | 0.8000 | 0.6667 | +0.08 | 0.28 | 2 isolated noisy px present before `min_component_pixels=4` filtering (`InferencePipeline` outputs exact `0.16 ha`) |
| `spectral-baseline-screen` — `synth-hard-negative-demo` | `synthetic_demo` | 0 | 0 | 0 | 317 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.00 | 0.19 | High-MNDWI water & `SCL=3` cloud shadow excluded (`0` FP events); empty-union IoU convention |
| `spectral-baseline-screen` — micro total (2 synthetic scenes) | `synthetic_demo` | 4 | 2 | 0 | 644 | 0.6667 | 1.0000 | 0.8000 | 0.6667 | +0.08 | 0.24 avg | **Code verification only — NOT real accuracy** |
| `spectral-forest-baseline` — `synth-forest-persistence-demo` | `synthetic_demo` | 13 | 0 | 0 | 329 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.00 | 0.29 | Persistence confirmed (`9` persistent / `4` transient px, followup coverage `1.0`) |

## 3. Automated Software Verification (Measured 2026-12-30, Windows / Python 3.12.14 / Node 24.18.0)
| Check | Command | Result |
|---|---|---|
| Backend lint | `.venv\Scripts\ruff.exe check services geospatial ml restoration evidence scripts tests` | Passed (`All checks passed!`) |
| Backend unit & API/security integration tests | `.venv\Scripts\pytest.exe -v` | **34 passed** in 6.67s (3 non-fatal warnings: Starlette `httpx`, `HTTP_422_UNPROCESSABLE_ENTITY` deprecation, intentional duplicate-ZIP test warning; **0 Shapely warnings** anywhere) |
| Synthetic ML benchmark CLI | `.venv\Scripts\python.exe ml/evaluate/run_benchmark.py` | Passed (wrote `ml/evaluate/latest_synthetic_verification.json`, `real_world_accuracy_evaluated: false`) |
| Live STAC discovery (`--dry-run`) | `.venv\Scripts\python.exe scripts/fetch_singrauli_demo.py --dry-run` | Blocked by sandbox network policy (`earth-search.aws.element84.com`); mocked STAC tests pass |
| OpenAPI contract freshness | `scripts/export_openapi.py` + `git diff --exit-code docs/openapi.json` | Passed (**34 paths / 39 HTTP operations**, zero drift) |
| Python lockfile check | `uv lock --check` | Passed (90 packages resolved) |
| Frontend typecheck / test / build | `npm.cmd --prefix apps/web run typecheck && npm.cmd --prefix apps/web test && npm.cmd --prefix apps/web run build` | Passed (`typecheck` exit 0, Vitest **1/1 passed** in 2.48s, `vite build` **1.03s**; no `apps/web/` edits in `v0.2.0`–`v0.4.0`; prod `npm audit --omit=dev`: **0 vulnerabilities**, `5` dev-only advisories) |
| Docker Compose / PostGIS migration | N/A | **Not executed** (Docker/PostgreSQL not installed locally) |

## 4. Planned Real-World Evaluation Protocol
1. Download licensed labeled data (e.g., Jasansky et al. 2024, Zenodo `14195737`) and verify terms + annotation dates.
2. Apply spatial-block splits via `ml/splits/spatial.py` + `verify_no_spatial_leakage()` with an isolated Indian holdout.
3. Fit normalization strictly on `train` split; tune thresholds strictly on `val` split (`calibrate_threshold_on_val`).
4. Report micro/macro precision, recall, F1, IoU, Dice, area error (ha), FP/km², ECE (`compute_expected_calibration_error`), valid coverage, and runtime separately for global test vs Indian holdout, including hard negatives.
