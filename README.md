# TerraShield 2.0 — Environmental Crime & Recovery Intelligence

**Tagline:** Detect Change. Verify Evidence. Guide Recovery.  
**Event:** Greenovate 2027, Gautam Buddha University (20 January 2027)  
**Status:** Foundation & offline P0 vertical-slice architecture initialized (research prototype — NOT an official enforcement system).

> **Important Truthfulness Notice:** TerraShield is an environmental decision-support prototype.
> Satellite land-cover change candidates, boundary overlays, heuristic review priorities, and
> draft restoration recommendations do **not** prove illegality, environmental crime, site
> chemistry, or certified engineering designs. Human expert verification is mandatory.
> The bundled offline fixture (`toy-grid-demo`) is **synthetic demonstration data** (`synthetic_demo`)
> — NOT real satellite imagery.

## P0 Capabilities vs. Planned Enhancements

| Area | Status | Notes |
|---|---|---|
| Modular monorepo & shared contracts | **Implemented** | Pydantic v2 + FastAPI OpenAPI 3.1 (`32 paths / 37 operations` in `docs/openapi.json`) + TS overview types |
| Persistence & migrations | **Implemented (SQLite)** | `services/api/app/repositories/db.py` + `migrations/001_initial_sqlite.sql`; `002_postgis_target.sql` is design reference (P1) |
| Offline synthetic demo fixture | **Implemented** | Exact 4 × 20 m² = 0.16 ha grid, SCL cloud masking + dilation, synthetic permit overlay |
| Spectral baseline & polygonization | **Implemented** | NDVI, NBR, NDMI, MNDWI, BSI + UTM area math (`spectral-baseline-screen`, **not** trained AI) |
| Earth Search STAC discovery | **Adapter implemented** | Live discovery only; remote COG download delegated to future script extension |
| Evidence bundle & tamper check | **Implemented** | Canonical JSON, SHA-256, ZIP traversal/duplicate guards, PDF/HTML report, CLI verifier |
| Hash-chained audit log | **Implemented** | Append-only SHA-256 chained events verified via `/api/v1/cases/{id}/audit` |
| Deterministic restoration engine | **Implemented** | Hard gates before rules, source registry, BM25 retrieval, MCDA ranking, draft plans, monitoring checks |
| Web frontend shell (`apps/web/`) | **Foundation shell** | Accessible React + TypeScript + Vite workspace wired to live API; MapLibre swipe/charts planned |
| Trained 6-band U-Net / Siamese CD | **Planned (P1)** | Interface ready (`ml/infer/base.py`); no checkpoint bundled or evaluated |
| Sentinel-1 SAR / RAG LLM | **Planned (P1)** | LLM disabled by default (`LLM_PROVIDER=disabled`) |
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
uv run uvicorn app.main:app --app-dir services/api --reload --port 8000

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
