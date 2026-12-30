# Evaluation Report (Foundation Stage — 2026-12-30)

> **Truthfulness notice:** No real-world satellite detection accuracy, F1, IoU, or ecological
> recovery metrics have been measured yet because no independent labeled Indian holdout dataset
> has been downloaded or annotated in this foundation step. Do **not** cite synthetic unit tests
> as real-world ML accuracy.

## Real-World Model Evaluation Status
| Model | Evaluated on Real Holdout? | Precision | Recall | F1 | IoU | Area Error | Notes |
|---|---|---|---|---|---|---|---|
| `spectral-baseline-screen` (`baseline-v1`) | **No** | `null` | `null` | `null` | `null` | `null` | Threshold heuristic only |
| Compact 6-band U-Net (planned P1) | **No** | `null` | `null` | `null` | `null` | `null` | Not yet trained |

## Automated Software Verification (Measured 2026-12-30, Windows / Python 3.12.14 / Node 24.18.0)
| Check | Command | Result |
|---|---|---|
| Backend lint | `.venv\Scripts\ruff.exe check services geospatial ml restoration evidence scripts tests` | Passed (`All checks passed!`) |
| Backend unit & API integration tests | `.venv\Scripts\pytest.exe -v` | **19 passed** in 2.94s (13 deprecation/zip/nanmedian warnings noted) |
| Frontend typecheck | `npm.cmd run typecheck` (in `apps/web`) | Passed (exit 0) |
| Frontend component tests | `npm.cmd test` (Vitest v3.2.7) | **1 passed** (1 test file) |
| Frontend production build | `npm.cmd run build` (Vite v6.4.6) | Passed (`dist/` built in 782ms) |
| OpenAPI contract export | `.venv\Scripts\python.exe scripts/export_openapi.py` | Exported 32 API paths to `docs/openapi.json` |
| Docker Compose / PostGIS migration | N/A | **Not executed** (Docker/PostgreSQL not installed locally) |

## Planned Evaluation Protocol (Milestone 3–5)
1. Download licensed labeled data (e.g., Jasansky et al. 2024) and confirm terms.
2. Apply spatial-block splits via `ml/splits/spatial.py` with an isolated Indian holdout.
3. Evaluate `spectral-baseline-screen` vs optional trained U-Net on valid-pixel intersection, including hard negatives (harvest, drought, fire, construction, bare rock, cloud shadow, existing mines).
4. Record dataset version, date range, resolution, sample size, coverage, and FP/km².
