# TerraShield 2.0 — Implementation Roadmap & Agent Handoff Plan

**Event target:** Greenovate 2027, Gautam Buddha University — **20 January 2027**  
**Revision:** 30 December 2026

## Workstreams & Module Ownership (Parallel Coding Agents)

| Workstream | Owns | Shared Contract Dependencies | Next Deliverable |
|---|---|---|---|
| **Coordinator / Integration** | `services/api/app/domain/`, `docs/openapi.json`, `migrations/`, `apps/web/src/api/`, CI, `CHANGELOG.md` | Owns schema evolution & PR integration | Keep contracts synced; freeze release on Jan 19 |
| **Geospatial / Data** | `geospatial/`, `data/demo/`, `data/labels/`, `scripts/fetch_singrauli_demo.py` | `SceneDescriptor`, `EpochComposite`, `VectorizedChange` | Add real cached public Singrauli Sentinel-2 L2A pair (with license/date manifest) + hard-negative control |
| **ML & Evaluation** | `ml/` | `MineSegmentation` (`ml/infer/base.py`), `compute_binary_segmentation_metrics` | Download licensed Jasansky 2024 labels (verify terms), train compact 6-band U-Net if compute allows, evaluate vs baseline on Indian holdout |
| **API / Security / Evidence** | `services/api/`, `evidence/` | `ErrorEnvelope`, `EvidenceVerificationResult`, hash-chained audit | Add cooperative job cancel, optional Ed25519 demo test key workflow, dynamic PNG/COG tile route if needed |
| **Restoration Intelligence** | `restoration/` | `RecommendationSet`, `RecoveryPlan`, `MonitoringIndicator` | Expand specialist-reviewed rule coverage, optional local BM25/pgvector document excerpts, optional SAR/context enrichment |
| **Frontend (Web GIS)** | `apps/web/src/features/` | `apps/web/src/api/types.ts` (aligned to `docs/openapi.json`) | Build MapLibre GL JS before/after swipe viewer, case detail review drawer, evidence export/verify UI, MCDA comparison table, recovery plan task board, Recharts same-season monitoring chart |
| **QA & Docs** | `tests/`, `docs/` | End-to-end offline acceptance script | Playwright E2E tests, clean-clone verification, backup demo recording of real implemented flows |

## Dependency Ordering
1. **Completed (Foundation — Dec 30):** Repo setup, pinned `uv.lock` & `package-lock.json`, shared Pydantic/OpenAPI/TS contracts, SQLite schema + PostGIS target migration, bounded job runner, offline synthetic `toy-grid-demo` fixture (exact 0.16 ha), evidence bundler + CLI verifier, deterministic restoration engine, accessible web shell, CI workflow, unit + integration tests.
2. **Milestone 2 (Jan 3–6):** Real cached Singrauli Sentinel-2 L2A dry-season pair via `scripts/fetch_singrauli_demo.py` (COG clipping), forest baseline context, hard-negative controls (agriculture/construction/shadow), MapLibre layer overlay UI.
3. **Milestone 3 (Jan 7–11):** Map swipe comparison, full case review UI + evidence tamper demo UI, optional compact 6-band U-Net training & spatial holdout evaluation (keep baseline fallback if compute/labels constrained), optional COPERNICUS DEM / HydroSHEDS receptor enrichment.
4. **Milestone 4 (Jan 12–15):** Complete recommendation dashboard, MCDA comparison table, draft recovery plan builder, task execution board, Recharts monitoring timeline with recurrence flow.
5. **Milestone 5 (Jan 16–18):** Independent QA across missing boundaries, low cloud coverage, prompt injection, RBAC denial, offline mode (network disconnected), accessibility & keyboard navigation check.
6. **Milestone 6 (Jan 19):** Freeze dependencies, regenerate `docs/openapi.json`, verify clean clone startup, record clearly labeled backup walkthrough, finalize evaluation report.
7. **Milestone 7 (Jan 20):** Greenovate 2027 live demonstration with explicit limitations and measured metrics only.

## Rules for Subsequent Coding Agents
1. Read `AGENTS.md` and `docs/TerraShield_Master_Coding_Agent_Prompt.md` first.
2. Work strictly inside your assigned module boundary; never alter shared API schemas without updating `docs/openapi.json`, `apps/web/src/api/types.ts`, and `tests/test_api_integration.py`.
3. Never replace unknown/missing data with fabricated imagery, lease polygons, citations, or accuracy percentages.
4. Record every completed task in `CHANGELOG.md` and commit cleanly to `https://github.com/Eurt-labs/TerraShield.git` with the Task Completion Template from Section 19 of the Master Brief.
