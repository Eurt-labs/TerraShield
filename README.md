# TerraShield 2.0 — Environmental Crime & Recovery Intelligence

**Tagline:** Detect Change. Verify Evidence. Guide Recovery.  
**Event:** Greenovate 2027, Gautam Buddha University (20 January 2027)  
**Status:** `v1.0.0-qa-integration` — P0 offline end-to-end prototype verified (44 backend tests + 6 frontend tests + live Uvicorn probe; research prototype — NOT an official enforcement system).

> **Important Truthfulness Notice:** TerraShield is an environmental decision-support prototype.
> Satellite land-cover change candidates, boundary overlays, heuristic review priorities, and
> draft restoration recommendations do **not** prove illegality, environmental crime, site
> chemistry, or certified engineering designs. Human expert verification is mandatory.
> The bundled offline fixtures (`toy-grid-demo`, `synth-forest-persistence-demo`, and
> `synth-hard-negative-demo`) are **synthetic demonstration data** (`synthetic_demo`)
> — NOT real satellite imagery.

## Project flowcharts

[View all four charts (PDF)](output/pdf/TerraShield-Flowcharts.pdf) ·
[Interactive guide (HTML)](docs/flowcharts.html) · [Video walkthrough](#video-walkthrough) ·
[System architecture](docs/architecture.md)

![TerraShield flow from area selection through imagery analysis, human review, recovery tasks and monitoring, with a path back to case review](docs/project-flow.svg)

Open `docs/flowcharts.html` in a browser after cloning, or use **Download raw file** on
the [GitHub file page](docs/flowcharts.html) and open the saved copy. The guide works offline.
Select a step or use **Follow the flow** to explore a decision without changing any project data.

| Chart | What to explore |
|---|---|
| 01 · Project | How the web app, FastAPI jobs, local storage and audit trail work together |
| 02 · User journey | How to run an analysis, inspect imagery, verify a ZIP and submit a case review |
| 03 · Analysis | Why no matching scenes, poor coverage and zero detected candidates lead to different next steps |
| 04 · Recovery | How specialists review plans and verify tasks, and how monitoring can lead back to case review |

## Video walkthrough

Start TerraShield on Windows after [initial setup](#prerequisites), then follow a synthetic
case through analysis, evidence verification, recovery planning and monitoring.

**Press play and unmute for English narration.** · 5 min 20 sec · [Download the original MP4 (1080p)](TerraShield-Step-by-Step.mp4?raw=true)

https://github.com/user-attachments/assets/8cd8bcde-4263-461a-8891-e25a901c40a6

## Singrauli satellite comparison

Select **Singrauli, India · Sentinel-2 L2A** on Overview. Toggle **Before** and **After**
to compare 27 November 2019 with 25 November 2026. Choose **New Analysis**, keep the
cached imagery provider and preset dates, and run the analysis as Analyst. Open the resulting
case for the swipe comparison and change mask. The exposed-surface screen flags candidates
for human review. Site permissions and independent accuracy measurements are unavailable.

Contains modified Copernicus Sentinel data 2019 and 2026. The [data card](docs/data-card.md)
records acquisition, scaling and quality details. Both clips work offline.

## Analyze a new study area

1. As Analyst, open **Investigate** and select **Draw on the map**. Pan and zoom, or
   enter longitude and latitude and click **Center map**.
2. Click at least three corners and select **Finish outline**.
3. Enter the before and after date ranges. Use the same start and end date to search one
   day. The before range must end before the after range begins.
4. Use **Inspect Scene Availability** to check acquisitions and tile cloud cover, then
   click **Run Analysis Job**. **View imagery** opens the georeferenced layers, swipe
   comparison, actual acquisition dates, and valid coverage even when a run creates zero cases.

Drawing tiles and Sentinel-2 acquisition require internet access. Earth Search supplies the
imagery, and OpenStreetMap supplies the drawing basemap. The app screens public Sentinel-2
surface reflectance using the existing spectral baseline. See [analysis limits](docs/api-contract.md).

## P0 Capabilities vs. Planned Enhancements

| Area | Status | Notes |
|---|---|---|
| Modular monorepo & shared contracts | **Implemented** | Pydantic v2 + FastAPI OpenAPI 3.1 (`35 paths / 40 operations` in `docs/openapi.json`) + TS overview types |
| Persistence & migrations | **Implemented (SQLite)** | `services/api/app/repositories/db.py` + `migrations/001_initial_sqlite.sql` & `002_backend_security_sqlite.sql` (idempotency keys + append-only audit triggers); `002_postgis_target.sql` is design reference (P1) |
| Backend security & bounded jobs | **Implemented** | Startup posture check, sliding-window rate limit (`429`), BOLA scoping, `Idempotency-Key`, cooperative `/cancel`, safe JSON logging, `attachment`/`nosniff` downloads |
| Offline synthetic demo fixtures | **Implemented** | 3 `synthetic_demo` sites / 8 scenes (~55.2 KB total): exact `0.16 ha` grid, 3-epoch forest persistence vs transient recovery + watercourse, and hard-negative water/shadow/cloudy scenes |
| Spectral baseline & polygonization | **Implemented** | NDVI, NBR, NDMI, MNDWI, BSI + water exclusion (`MNDWI <= 0.10` on both mine & forest screens) + UTM/geodesic cross-check + temporal persistence + hole-preserving polygons (`spectral-baseline-screen`, **not** trained AI) |
| Earth Search STAC & dataset cache | **Implemented** | Online scene discovery, clipped COG reads, temporary analysis staging, and a local offline Singrauli cache |
| Evidence bundle & tamper check | **Implemented** | Canonical JSON, SHA-256, ZIP traversal/duplicate guards, optional Ed25519 sign/verify, `POST /api/v1/evidence/verify-upload`, PDF/HTML report, CLI verifier |
| Hash-chained audit log | **Implemented** | Append-only SHA-256 chained events verified via `/api/v1/cases/{id}/audit` |
| Deterministic restoration engine & optional RAG | **Implemented** | `rules-v1.1` (11 rules, 7 hard gates before rules/MCDA/RAG), source registry, BM25 knowledge index, tie-aware MCDA + `/compare` what-if, gated draft plans, semantic/seasonal monitoring checks; `LLM_PROVIDER=disabled` default |
| Web frontend (`apps/web/`) | **Implemented (map-first)** | Original React 19 + TypeScript + Vite + MapLibre GL JS (offline grid + SVG fallback) + Recharts UI wired to all `35 paths / 40 ops`: swipe comparison, case review, evidence upload tamper check, impact/`what_to_check_next`, 7-gate recommendations + MCDA `/compare`, draft plans/`blocked` tasks, comparable/synthetic monitoring charts |
| Trained 6-band U-Net / Siamese CD | **Interfaces & CLI ready (P1)** | `ml/infer/{base,mine_unet,linear_baseline,pipeline}.py` + `ml/train/` + `ml/evaluate/run_benchmark.py`; **no trained checkpoint bundled** and real Indian holdout not yet evaluated |
| Sentinel-1 SAR / live LLM | **Planned (P1)** | Optional RAG adapter implemented with strict validation/fallback, disabled by default (`LLM_PROVIDER=disabled`) |
| Waste dumps / riverbed / carbon | **Future research (P2)** | Explicitly out of P0 scope |

## Prerequisites
- Python 3.12+ (or 3.11+) and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ / npm 10+ (on Windows PowerShell with restricted script policy, use `npm.cmd`)

## Quick Start (Offline Demo, Zero Credentials Required)

```bash
# 1. Copy safe local config template
cp .env.example .env

# 2. Install locked Python environment
uv sync --extra dev --extra signing

# 3. Generate deterministic synthetic offline fixture (already seeded in data/demo/)
uv run python scripts/seed_demo.py

# 4. Run FastAPI backend (http://localhost:8000, OpenAPI docs at /docs)
uv run python -m uvicorn app.main:app --app-dir services/api --port 8000

# 5. In a second terminal, install & start React + Vite frontend (http://localhost:5173)
cd apps/web
npm ci
npm run dev
```

*(Windows PowerShell note: use `npm.cmd` if `npm.ps1` execution is disabled.)*

## Useful Commands

```bash
# Backend lint & tests
uv run ruff check services geospatial ml restoration evidence scripts tests
uv run pytest

# Re-export OpenAPI contract
uv run python scripts/export_openapi.py

# Run synthetic baseline code-verification benchmark (NOT real-world accuracy)
uv run python ml/evaluate/run_benchmark.py

# Verify an exported evidence bundle ZIP from CLI
uv run python -m evidence.verify_cli path/to/BND-XXXX.zip

# Frontend typecheck, tests & production build
cd apps/web && npm run typecheck && npm test && npm run build
```

## Demo Roles & Authentication
In `APP_MODE=offline_demo` with `DEMO_AUTH_ENABLED=true`, requests may pass `X-Demo-Role`
(`demo_viewer`, `analyst`, `ecology_specialist`, `field_team`, `land_manager`, `admin`) or obtain
a signed local bearer token via `POST /api/v1/auth/demo-token`. Local demo roles never represent
official government approvals.

## Documentation Map
- [Master Project Specification](docs/TerraShield_Master_Coding_Agent_Prompt.md)
- [Agent Handoff](docs/HANDOFF.md)
- [Architecture](docs/architecture.md)
- [API Contract](docs/api-contract.md) & [OpenAPI JSON](docs/openapi.json)
- [Database Schema](docs/database-schema.md)
- [Implementation Roadmap](docs/implementation-roadmap.md)
- [Source Registry](docs/source-registry.md)
- [Data Card](docs/data-card.md) · [Model Card](docs/model-card.md) · [Knowledge Card](docs/knowledge-card.md)
- [Privacy & Security](docs/privacy-security.md)
- [Evaluation Report](docs/evaluation.md)
- [Demo Script](docs/demo-script.md)
- [Deployment Guide](docs/deployment.md)
- [Decision Log](docs/decision-log.md)
- [Changelog](CHANGELOG.md)
- [Third-Party Notices](THIRD_PARTY_NOTICES.md)
