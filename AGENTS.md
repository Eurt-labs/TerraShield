# AGENTS.md — TerraShield 2.0 Engineering Rules

## Authoritative Specification
The TerraShield 2.0 Master Coding-Agent Brief (30 Dec 2026) governs scope, architecture,
API contracts, truthfulness, security, and evaluation standards.

## Module Boundaries
- `geospatial/`: STAC/local scene providers, preprocessing, cloud masking, spectral indices,
  vectorization, projected/geodesic area calculation, context overlays, preview rendering.
- `ml/`: Datasets, spatial-block splits, model/baseline inference adapters, metrics, model cards.
- `restoration/`: Impact feature screening, source registry, deterministic eligibility rules,
  lexical BM25 retrieval, multi-criteria ranking, recommendation generation, recovery plans,
  monitoring indicators and recurrence checks.
- `evidence/`: Canonical JSON manifest, SHA-256 verification, optional Ed25519 adapter,
  PDF/HTML report generation, append-only audit event helpers.
- `services/api/`: FastAPI modular monolith, Pydantic v2 contracts, SQLite persistence,
  RBAC auth/demo roles, bounded background jobs, safe artifact downloads.
- `apps/web/`: Original React + TypeScript + Vite + MapLibre GL JS + Recharts map-first UI.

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
for Newly Available CSS/HTML features such as `@starting-style` or native popovers).
