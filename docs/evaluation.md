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
| Backend unit & API integration tests | `.venv\Scripts\pytest.exe -v` | **24 passed** in 6.52s (3 non-fatal warnings: Starlette `httpx`, 1 `shapely.ops.transform` in `pipeline.py`, intentional duplicate-ZIP test warning; **0 warnings inside `geospatial/`**) |
| Live STAC discovery (`--dry-run`) | `.venv\Scripts\python.exe scripts/fetch_singrauli_demo.py --dry-run` | Blocked by sandbox network policy (`earth-search.aws.element84.com` not reachable inside sandbox); mocked STAC tests pass |
| OpenAPI contract freshness | `scripts/export_openapi.py` + `git diff --exit-code docs/openapi.json` | Passed (32 paths / 37 HTTP operations, zero drift) |
| Python lockfile check | `uv lock --check` | Passed (90 packages resolved) |
| Frontend typecheck | `npm.cmd run typecheck` (in `apps/web`) | Passed (exit 0) |
| Frontend component tests | `npm.cmd test` (Vitest v3.2.7) | **1 passed** (1 test file, 76 ms) |
| Frontend production build | `npm.cmd run build` (Vite v6.4.6) | Passed (`dist/` built in 643 ms) |
| Frontend prod dependency audit | `npm.cmd audit --omit=dev` | **0 vulnerabilities** (`5` dev-only advisories documented in `docs/HANDOFF.md`) |
| Docker Compose / PostGIS migration | N/A | **Not executed** (Docker/PostgreSQL not installed locally) |

## Planned Evaluation Protocol (Milestone 3–5)
1. Download licensed labeled data (e.g., Jasansky et al. 2024) and confirm terms.
2. Apply spatial-block splits via `ml/splits/spatial.py` with an isolated Indian holdout.
3. Evaluate `spectral-baseline-screen` vs optional trained U-Net on valid-pixel intersection, including hard negatives (harvest, drought, fire, construction, bare rock, cloud shadow, existing mines).
4. Record dataset version, date range, resolution, sample size, coverage, and FP/km².
