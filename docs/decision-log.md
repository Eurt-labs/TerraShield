# Architectural Decision Log (ADR)

## ADR-001: Modular Monolith over Microservices (2026-12-30)
- **Decision:** Keep FastAPI, geospatial pipeline, restoration engine, evidence builder, and SQLite WAL adapter in one modular monolith with explicit package boundaries.
- **Rationale:** Minimizes deployment friction for an offline hackathon demo while preserving clean adapters (`SatelliteProvider`, `MineSegmentation`, `TerraShieldRepository`, `BoundedJobRunner`) for future scaling.

## ADR-002: Preserve Existing Remote Scaffold (`81024d5`) & Fix Bugs (2026-12-30)
- **Decision:** Sync workspace to existing `origin/main` (`81024d5`) rather than force-pushing or discarding existing modules; merge local `Agents.md` instructions into `AGENTS.md`.
- **Bugs fixed:**
  - `services/api/app/config.py`: `parents[4]` -> `parents[3]` (`PROJECT_ROOT`).
  - `services/api/app/repositories/db.py`: `INSERT OR REPLACE` -> `ON CONFLICT DO UPDATE` for FK integrity; added missing tables (`schema_migrations`, `users`, `aois`, `source_registry`, `scenes`) and status guards on plan/recommendation approval.
  - `evidence/manifest/builder.py`: added duplicate ZIP entry rejection.

## ADR-003: Synthetic-Only Default Offline Fixture (2026-12-30)
- **Decision:** Ship `scripts/seed_demo.py` generating tiny `toy_grid` GeoTIFFs (~5.7 KB) labeled `synthetic_demo` rather than pretending un-downloaded Sentinel-2 scenes exist.
- **Rationale:** Guarantees truthful offline reproducibility for the exact `0.16 ha` check, cloud masking, and evidence verification without violating network or licensing boundaries.

## ADR-004: Python 3.12 + `uv.lock` and React 19 + Vite + `package-lock.json` (2026-12-30)
- **Decision:** Target CPython 3.12 via `uv` (wheels verified for `rasterio 1.5.2`, `shapely 2.2.0`, `pyproj 3.8.0`, `numpy 2.6.0`) and Node 22 / React 19 / TypeScript / Vite / MapLibre GL JS / Recharts in `apps/web/`.
- **Rationale:** Matches Master Brief preferred stack while delivering reproducible lockfiles.

## ADR-005: Defer Open-Source License Choice to Team (2026-12-30)
- **Decision:** Place a pending-team-decision notice in `LICENSE` rather than unilaterally choosing MIT/Apache or mislicensing external datasets.

## ADR-006: Deterministic-First Restoration Engine with Optional Validated RAG (2026-12-30)
- **Decision:** Keep offline `rules-v1.1` + BM25 (`BM25KnowledgeIndex`) as the default recommendation engine and ship `restoration/retrieval/rag.py` behind an injectable `LLMExplanationProvider` (`DisabledLLMProvider` default; zero network/API keys).
- **Rationale:** Satisfies Master Brief §9.3–§9.4 while guaranteeing hard eligibility gates run prior to any LLM call, strict citation/evidence/unsafe-claim validation blocks hallucinations and gate overrides, and malformed/unsafe outputs fall back deterministically.
- **Safety trade-off:** `access_safety_gate` is always disclosed in `gate_trace` and `missing_evidence`; `strict_access_gate=True` additionally blocks draft assessment options when land access permission is absent, while plan tasks derived from `needs_verification` items always start with `status="blocked"`.

## ADR-007: Offline-First MapLibre GL JS with SVG Grid Fallback & Authenticated Blob Previews (2026-12-30)
- **Decision:** Configure MapLibre GL JS with a blank inline style (zero external tile dependencies) and dynamically import it with a georeferenced WGS84 SVG coordinate-grid fallback when WebGL is unavailable (e.g., headless environments / `jsdom`). Fetch preview PNG layers via `fetchArtifactBlob()` with `X-Demo-Role` headers and revocable `URL.createObjectURL()` handles.
- **Rationale:** Guarantees full offline demo reliability without fabricated basemaps, keeps role headers out of URLs, code-splits `maplibre-gl` (`1,059 kB` lazy chunk), and lets component tests run cleanly in `jsdom`.

## ADR-008: Final QA Security, Water-Mask Parity & Chunk-Splitting Fixes (2026-12-30)
- **Decision:** Enforce `after_mndwi_max: 0.10` in `screen_forest_disturbance()` (matching `screen_mine_candidate()`), serialize structured HTTP logs with `json.dumps()` plus `sanitize_request_id()`, enforce streamed uncompressed byte limits in `verify_evidence_bundle()`, catch malformed `manifest.sig.json` cleanly, align `health().version` / `public_config().recommendation_mode` with live app state, remove all deprecated `HTTP_422_UNPROCESSABLE_ENTITY` constants, and split `react-vendor` / `charts-vendor` chunks in Vite.
- **Rationale:** Eliminated a genuine seasonal-water false positive (`0.36 ha`) caught by the 10-step E2E acceptance test, hardened JSON logging and ZIP verification against crafted inputs, eliminated every application Starlette warning, and reduced the entry JS bundle from `744.96 kB` to `111.76 kB`.

## ADR-009 — Analysis job creation and cancellation

SQLite reserves the write transaction before looking up a keyed analysis request. The same
transaction stores the new job, its idempotency mapping, and its creation audit event. Newly
stored keys are scoped by actor using a reserved separator stripped from client keys. Existing
mappings are still accepted for their original actors. Only the request that creates the job
submits it to the worker pool.

The cancellation endpoint commits the terminal state before signalling the worker. The runner
registers callbacks and cancels futures outside its lock because both operations can invoke the
callback synchronously. Worker updates preserve the persisted cancelled state.

## ADR-010 — Singrauli offline imagery

The local manifest lists the public Singrauli clips separately from synthetic fixtures.
Each date has a single acquisition on the same 20 m UTM grid. The overview uses georeferenced
PNG previews so viewing the dates requires no analysis job. The analysis reads the clipped
GeoTIFFs and generates its own previews and masks. The importer records the catalog offset
and respects Earth Search's applied-offset flag when scaling the source pixels.

## ADR-011 — Online Sentinel-2 analysis of drawn areas

MapLibre draws a GeoJSON outline for the existing analysis request. The server resolves public
Earth Search scenes, clips their approved assets to a common UTM grid, and stages intermediate
bands in a per-job temporary directory. Results persist acquisition metadata and previews.
Keeping clips local to a job isolates concurrent analyses and limits retained imagery to the
artifacts needed for viewing and evidence. The optical coverage check gates candidate generation.
