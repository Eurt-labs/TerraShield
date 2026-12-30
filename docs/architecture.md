# TerraShield 2.0 — System Architecture

## Architectural Style
TerraShield is implemented as a **modular monolith** prioritizing reproducibility,
strict domain separation, and zero-credential offline demonstration, while preserving
clean interfaces to scale into PostgreSQL/PostGIS, object storage, Redis workers, and
trained ML models in P1+.

```mermaid
flowchart TD
    UI["apps/web (React + TS + Vite + MapLibre)"] -->|REST JSON + OpenAPI| API["services/api (FastAPI Modular Monolith)"]
    API --> AUTH["RBAC / Local Demo Auth"]
    API --> JOBS["BoundedJobRunner (ThreadPoolExecutor)"]
    API --> DB["TerraShieldRepository (SQLite WAL / target PostGIS)"]
    JOBS --> PIPE["pipeline.py Orchestrator"]
    PIPE --> GEO["geospatial/ (Providers, Align, Indices, Vectorize, Overlay)"]
    PIPE --> ML["ml/ (MineSegmentation Interface -> Spectral Baseline)"]
    API --> EV["evidence/ (Canonical Manifest, SHA-256, PDF/HTML, Audit Chain)"]
    API --> REST["restoration/ (Impact, Rules, Gates, BM25, MCDA, Plans, Monitoring)"]
    GEO --> DATA["data/demo/ (synthetic_demo GeoTIFFs) | data/raw/ (ignored)"]
```

## Module Boundaries & Data Flow
1. **Ingestion (`geospatial/ingestion/`)**: Validates EPSG:4326 GeoJSON AOIs, enforces area bounds,
   checks HTTPS host allowlists (SSRF defense), and exposes `LocalManifestProvider` (offline) and
   `EarthSearchSTACProvider` (live discovery).
2. **Preprocessing & Indices (`geospatial/preprocess/`, `geospatial/indices/`)**: Reads reflectance
   `scale`, `offset`, and `nodata` from metadata; applies SCL cloud/shadow/cirrus masking + dilation;
   reprojects onto a snapped UTM projected grid; computes NDVI, NBR, NDMI, MNDWI, BSI and `after - before`
   deltas strictly on `both_valid`.
3. **Inference (`ml/infer/`)**: Exposes `MineSegmentation`. Currently runs `SpectralBaselineAdapter`
   (`is_trained_model=False`, `calibrated=False`).
4. **Vectorization & Context (`geospatial/vectorize/`, `geospatial/overlay/`)**: Filters small noise
   components, refuses area math in EPSG:4326 degrees, measures hectares in UTM, exports WGS84 GeoJSON,
   and evaluates dated boundary overlays keeping missing layers `unavailable`.
5. **Evidence & Audit (`evidence/`)**: Produces canonical UTF-8 JSON manifests, streaming SHA-256
   digests, duplicate/traversal-safe ZIP bundles, HTML/PDF reports, optional Ed25519 signatures, and
   hash-chained append-only audit events.
6. **Restoration Intelligence (`restoration/`)**: Builds structured context features (`known`, `unknown`,
   `synthetic`, `not_applicable`), enforces deterministic hard eligibility gates *before* rule ranking,
   cites registered sources only, applies configurable MCDA scoring, drafts recovery plans/tasks, and
   checks monitoring comparability and recurrence.
7. **Persistence & API (`services/api/`)**: Exposes 32 typed OpenAPI paths with consistent
   `ErrorEnvelope`, request IDs, optimistic concurrency (`expected_revision` -> HTTP 409), and role checks.

## Strict Separation of Concerns
The system never conflates:
- Physical spectral change detection (`candidate`)
- Human review acceptance (`reviewed_disturbance`)
- Boundary/permit context (`unavailable`, `synthetic_demo`, `known_intersection`, `known_no_intersection`)
- Recommendation eligibility (`needs_verification` vs `draft` vs `approved`)
- Field implementation vs verified recovery closure
