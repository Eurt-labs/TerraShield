# AGENTS.md — TerraShield 2.0 Development & Architecture Rules

## Mandatory Reading
Read [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](docs/TerraShield_Master_Coding_Agent_Prompt.md)
before starting any development task. It is the authoritative cross-team specification
(Parts I–VI override any older scope in Appendix A).

## Operating Rules
- Follow the master project specification and respect assigned module boundaries.
- Inspect existing code before making changes; preserve compatibility with other modules.
- Coordinate shared contract changes (`services/api/app/domain/{enums,schemas}.py`,
  `docs/openapi.json`, `apps/web/src/api/types.ts`, migrations) through the integration lead.
- Run tests (`pytest`, `ruff`, frontend `typecheck`/`test`/`build`) after implementation.
- Record every change in `CHANGELOG.md`, `docs/decision-log.md` (for architectural decisions),
  and clean commits pushed to `https://github.com/Eurt-labs/TerraShield.git`.
- Never fabricate datasets, imagery, model results, approvals, or functionality.

## Module Boundaries
- `geospatial/`: STAC/local scene providers, preprocessing, cloud masking, spectral indices,
  vectorization, projected/geodesic area calculation, context overlays, preview rendering.
- `ml/`: Datasets, spatial-block splits, model/baseline inference adapters, metrics, model cards.
- `restoration/`: Impact feature screening, source registry, deterministic eligibility rules,
  lexical BM25 retrieval, multi-criteria ranking, recommendation generation, recovery plans,
  monitoring indicators and recurrence checks.
- `evidence/`: Canonical JSON manifest, SHA-256 verification, duplicate/traversal guards,
  CLI verifier (`evidence/verify_cli.py`), optional Ed25519 adapter, PDF/HTML report generation,
  append-only hash-chained audit event helpers.
- `services/api/`: FastAPI modular monolith (`app/main.py`, `app/api/routes.py`, `app/jobs/runner.py`),
  Pydantic v2 contracts, SQLite WAL persistence + SQL migration files (`migrations/`),
  RBAC auth/demo roles, bounded background jobs, safe artifact downloads.
- `apps/web/`: Original React + TypeScript + Vite + MapLibre GL JS + Recharts map-first UI,
  accessible semantic landmarks, typed API client (`src/api/`), feature modules (`src/features/`).
- `scripts/`: Deterministic offline seed (`seed_demo.py`), OpenAPI exporter (`export_openapi.py`),
  optional live STAC discovery helper (`fetch_singrauli_demo.py`).
- `docs/`: Architecture, API contract, OpenAPI JSON, DB schema, roadmap, data/model/knowledge cards,
  security/privacy, evaluation, demo script, deployment, and decision log.

## Non-Negotiable Truthfulness & Safety Rules
1. Never claim satellite change detection proves illegality or attribute blame.
2. Distinguish `observed_public`, `observed_authorized`, `derived`, `synthetic_demo`, and `unknown`.
3. Never treat missing permit/lease boundaries as illegal — keep status `unavailable` or `synthetic_demo`.
4. Read reflectance `scale`/`offset` from scene metadata (`raster:bands`). Never blindly divide by 10000.
5. Never compute hectares from EPSG:4326 degrees; always use projected equal-area/UTM CRS or geodesic math.
6. Never label a threshold-only baseline mask as a trained neural AI model.
7. Deterministic eligibility gates always run before any optional LLM/RAG explanation.
8. Never commit secrets, private signing keys, restricted raw layers, or large model checkpoints.
9. Report only measured test results and real dataset metadata; mark unevaluated metrics explicitly.

## Browser Support (Modern Web Guidance)
Target modern evergreen browsers (Baseline Widely Available by default; use graceful fallbacks
for Newly Available CSS/HTML features such as `@starting-style`, native popovers, or anchor positioning).
