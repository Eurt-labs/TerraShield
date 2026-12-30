# TerraShield 2.0 — Engineering Handoff

**Date:** 30 December 2026  
**Role Completed:** Geospatial & Remote-Sensing Engineer (`v0.2.0-geospatial`, following Lead System Architect foundation `v0.1.0-foundation`)  
**Repository:** `https://github.com/Eurt-labs/TerraShield.git` (`main`)  
**Commit Chain:** `81024d5` (initial scaffold) → `8fa88e0` (`v0.1.0-foundation` handoff) → `dcb3a80` → `b26564f` → `ca0674e` (`v0.2.0-geospatial`)  

> **Mandatory Truthfulness Rule:** Everything bundled under `data/demo/` is **synthetic test data**
> (`data_origin: "synthetic_demo"`). Live STAC HTTPS access (`earth-search.aws.element84.com`) is
> blocked by this sandboxed coding environment's network policy, so no real Sentinel-2 imagery has
> been downloaded yet (`scripts/fetch_singrauli_demo.py --download` is implemented and mocked/unit-tested).
> No neural network checkpoint is trained or bundled, and **no real-world Indian holdout accuracy
> metrics exist yet**.

---

## 1. Completed Functionality

### Geospatial & Remote-Sensing Phase (`v0.2.0-geospatial`)
1. **STAC acquisition, safe COG windowing & SSRF guards (`geospatial/ingestion/`):**
   - `validation.py`: added Shapely 2.x vectorized `transform_geometry_crs()`, `compute_aoi_hash()`,
     `validate_geojson_feature_collection()`, and `validate_redirect_url()`.
   - `cache.py`: added content-addressed `DatasetCacheManager` with deterministic SHA-256 keys,
     checksum verification on read, path-traversal guards, and expiring-URL stripping.
   - `dataset_manager.py`: added `DatasetRecord` / `DatasetManager` enforcing provenance, licenses,
     redistribution flags, and blocking mine-footprint inventories from being marked legal boundaries.
   - `providers.py`: added `WindowReadResult` and `fetch_window()` across `SatelliteProvider`,
     `LocalManifestProvider`, and `EarthSearchSTACProvider` (safe `/vsicurl/` COG range reads,
     STAC `raster:bands` `scale`/`offset`/`nodata`, retry classification skipping non-429 4xx/policy
     errors, pagination cap, and `cache_clipped_scene()`).
2. **Preprocessing, alignment & multi-epoch persistence (`geospatial/preprocess/`, `geospatial/indices/`):**
   - `alignment.py`: added windowed source reading in `build_epoch_composite()`,
     `check_radiometric_compatibility()` (refuses mixing L1C + L2A), `read_band_scaling_from_dataset()`
     (GeoTIFF tag fallback; never blindly divides by 10000), nearest-neighbor `align_categorical_mask()`,
     `write_geotiff_cog()`, and `save_composite_bundle()`.
   - `spectral.py`: added `summarize_index_stats()` and `save_index_rasters()`.
   - `temporal.py`: added `check_same_season_compatibility()` and `evaluate_temporal_persistence()`
     (`single_pair_unavailable`, `insufficient_coverage`, `persistent_disturbance`,
     `transient_or_recovered`).
3. **Vectorization, receptor overlays & previews (`geospatial/vectorize/`, `geospatial/overlay/`, `geospatial/tiles/`):**
   - `polygons.py`: added WGS84 geodesic area cross-check (`geodesic_area_ha`, `area_discrepancy_pct`),
     optional topology-preserving simplify, and `extract_individual_polygons()` (hole count, no double count).
   - `context.py`: added `load_context_layer_geojson()` and `evaluate_receptor_overlays()`
     (projected metre distance/overlap for watercourses, protected areas with `redistribution_allowed`
     preserved, and prior mine footprints kept separate from legal leases).
   - `render.py`: added `bsi`/`mndwi` colormaps, `render_quality_png()`, and
     `compute_image_overlay_bounds_wgs84()` for MapLibre GL JS image sources.
4. **Expanded offline fixtures & Singrauli fetch script:**
   - `scripts/seed_demo.py` → `data/demo/manifest.json` (`schema_version: "1.1"`, **3 `synthetic_demo`
     sites / 8 scenes / 59 files, 55,200 bytes total**):
     - `toy-grid-demo` (exact `4 × 400 m² = 0.16 ha`, 2 isolated noisy pixels, `SCL=9` cloud patch, `SYNTH-PERMIT-DEMO-01`).
     - `synth-forest-persistence-demo` (3 matched-season epochs `2019/2025/2026`, `prior_forest_mask.tif`,
       persistent `0.36 ha` vs transient `0.16 ha`, `synthetic_watercourse.geojson`, missing boundary `unavailable`).
     - `synth-hard-negative-demo` (seasonal water `MNDWI = +0.60`, `SCL=3` cloud shadow, 96%-cloudy July scene).
   - `scripts/fetch_singrauli_demo.py`: upgraded to support `--download` clipped COG caching and
     manifest registration via `DatasetCacheManager` + `DatasetManager`.
5. **Warning cleanup & tests:**
   - Migrated all `shapely.ops.transform` calls in `geospatial/` and `scripts/seed_demo.py` to
     Shapely 2.x `shapely.transform`, cutting pytest warnings from 11 → 3 (**0 warnings inside `geospatial/`**).
   - Added `tests/test_geospatial_pipeline.py` (total suite: **24 pytest tests + 1 Vitest test**).

### Inherited Foundation (`v0.1.0-foundation`, `81024d5..8fa88e0`)
- FastAPI modular monolith (`services/api/app/main.py`, `routes.py` — **32 paths / 37 HTTP operations**,
  `BoundedJobRunner`, SQLite WAL repo + `migrations/001_initial_sqlite.sql` + target
  `migrations/002_postgis_target.sql`, `docs/openapi.json` exporter).
- Evidence manifest builder, duplicate-ZIP/traversal checks, PDF/HTML summary generator,
  optional Ed25519 signing adapter, `evidence/verify_cli.py`, and hash-chained audit events.
- Deterministic restoration engine (hard gates, `sources.yaml`, `rules.yaml`, BM25 retrieval,
  MCDA ranking, draft plans, monitoring comparability/recurrence).
- Accessible React 19 + TypeScript + Vite shell (`apps/web/`) with design tokens, typed API
  overview client, feature boundary READMEs, `uv.lock`, `package-lock.json`, `docker-compose.yml`,
  `.github/workflows/ci.yml`, and full `docs/` governance pack.

---

## 2. Files Created & Modified in Geospatial Phase (`8fa88e0..HEAD`)

### Created Files
- `geospatial/ingestion/cache.py` — content-addressed local cache + SHA-256 verification
- `geospatial/ingestion/dataset_manager.py` — dataset provenance/license manifest manager
- `geospatial/indices/temporal.py` — multi-epoch persistence & seasonal compatibility checks
- `tests/test_geospatial_pipeline.py` — STAC mock, cache, dataset manager, COG, persistence, overlay, and 3-site fixture tests
- `data/demo/forest_persistence/` (23 files: `before_2019_*`, `after_2025_*`, `followup_2026_*`, `prior_forest_mask.tif`, `synthetic_watercourse.geojson`)
- `data/demo/hard_negative/` (21 files: `before_2019_*`, `after_2026_*`, `after_cloudy_2026_07_*`)

### Modified Files
- `geospatial/ingestion/validation.py` — `transform_geometry_crs()`, AOI hash, FeatureCollection & redirect guards
- `geospatial/ingestion/providers.py` — `WindowReadResult`, `fetch_window()`, retry classification, COG `/vsicurl/`, `cache_clipped_scene()`
- `geospatial/preprocess/alignment.py` — windowed reads, L1C/L2A guard, scaling fallback, `align_categorical_mask()`, COG export
- `geospatial/indices/spectral.py` — `summarize_index_stats()`, `save_index_rasters()`
- `geospatial/vectorize/polygons.py` — geodesic cross-check, optional simplify, `extract_individual_polygons()`
- `geospatial/overlay/context.py` — `load_context_layer_geojson()`, `evaluate_receptor_overlays()`
- `geospatial/tiles/render.py` — `bsi`/`mndwi` modes, `render_quality_png()`, `compute_image_overlay_bounds_wgs84()`
- `scripts/seed_demo.py` — expanded to 3 `synthetic_demo` sites / 8 scenes (`schema_version: "1.1"`)
- `scripts/fetch_singrauli_demo.py` — added `--download` COG clipping/caching & provenance manifest writing
- `data/demo/manifest.json` & `data/demo/toy_grid/after_2026_B{02,03,04,08,11,12}.tif` — regenerated deterministically
- `README.md`, `CHANGELOG.md`, `docs/api-contract.md`, `docs/data-card.md`, `docs/evaluation.md`, `docs/HANDOFF.md`

---

## 3. Dependencies & Environment

- **No new runtime or dev dependencies were added in `v0.2.0-geospatial`.**
- **Runtime verified:** Windows, Python `3.12.14` (`uv 0.12.7`), Node.js `v24.18.0`, npm `11.16.0` (use `npm.cmd` in Windows PowerShell when `npm.ps1` execution policy is disabled).
- **Python lockfile:** [`uv.lock`](../uv.lock) (90 resolved packages; `uv lock --check` passed). Key versions: `fastapi==0.170.6`, `pydantic==2.14.4`, `numpy==2.6.0`, `scipy==1.18.1`, `rasterio==1.5.2`, `shapely==2.2.0`, `pyproj==3.8.0`, `pystac-client==0.9.1`, `reportlab==4.5.1`, `pillow==12.3.0`, `cryptography==46.0.7`, `pytest==9.2.0`, `ruff==0.17.8`.
- **Frontend lockfile:** [`apps/web/package-lock.json`](../apps/web/package-lock.json). Runtime: `react@^19.0.0`, `react-dom@^19.0.0`, `maplibre-gl@^5.0.0`, `recharts@^2.15.0`. Dev: `typescript@^5.7.3`, `vite@^6.1.0`, `vitest@^3.0.5`, `jsdom@^26.0.0`.
- **Secrets / restricted data check:** Zero `.env`, `*.pem`, `*.key`, `*.db`, `*.sqlite*`, checkpoints, `node_modules/`, `.venv/`, or `data/{raw,processed,runtime,exports}/*` content files tracked (only `.gitkeep` placeholders). Tracked secret-pattern scan returned **0 matches**.

---

## 4. Verification Results

See [`docs/evaluation.md`](evaluation.md) for full measured command outputs:
- **Ruff:** `All checks passed!` (exit 0)
- **Pytest:** **24 passed, 3 warnings** (0 warnings inside `geospatial/`)
- **OpenAPI drift check:** `32 paths / 37 HTTP operations`, zero drift (`openapi_diff=0`)
- **`uv lock --check`:** Passed (90 packages resolved)
- **Frontend (`apps/web`):** `typecheck` (exit 0), Vitest **1/1 passed**, `vite build` (exit 0), `npm audit --omit=dev` **0 vulnerabilities**
- **STAC dry-run in sandbox:** Blocked by sandbox policy (`earth-search.aws.element84.com`); retry/SSRF/scaling paths verified via mocks

---

## 5. Unresolved Issues, Warnings & Known Limitations

1. **No real cached satellite imagery yet:** All 3 sites in `data/demo/manifest.json` are `synthetic_demo`. Run `scripts/fetch_singrauli_demo.py --dry-run` / `--download` outside the offline sandbox to cache real public Singrauli Sentinel-2 L2A scenes.
2. **New geospatial helpers not yet wired into FastAPI pipeline:** `evaluate_receptor_overlays()`, `evaluate_temporal_persistence()`, `save_index_rasters()`, `render_quality_png()`, and `compute_image_overlay_bounds_wgs84()` are implemented and unit-tested, ready for integration inside `services/api/app/services/pipeline.py` (which also holds the 1 remaining `shapely.ops.transform` warning at line 201).
3. **No trained neural ML model or real holdout evaluation:** Active detector is `spectral-baseline-screen` (`is_trained_model: false`, `calibrated: false`); real-world Indian holdout metrics remain `null`.
4. **Dev-only npm vulnerabilities (5 total) & Recharts v2 deprecation:** `npm audit --omit=dev` has 0 vulnerabilities; full `npm audit` flags `vitest`/`@vitest/mocker`/`tinypool`/`jsdom`→`parse5` (major bumps `vitest@5.1.2`, `jsdom@31.3.0`). `recharts@2.15.4` is deprecated in favor of v3.
5. **Frontend scope still at shell level:** `apps/web/src/api/types.ts` covers overview contracts only; MapLibre swipe map, case detail/review drawer, evidence export/verify UI, MCDA comparison, recovery task board, and monitoring charts remain to be built in `apps/web/src/features/`.
6. **Deferred infra & auth:** Dynamic tile endpoint (`/api/v1/tiles/{layer_id}/{z}/{x}/{y}`) and job cancel route remain P1; `docker-compose.yml` and `002_postgis_target.sql` are untested locally; `X-Demo-Role` is strictly `offline_demo` only; `LICENSE` is a pending-team-decision placeholder; external guidance sources are `metadata_only_pending_specialist_review`.

---

## 6. Instructions for the Next Coding Agents

1. **Before writing code:** Read [`AGENTS.md`](../AGENTS.md), [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](TerraShield_Master_Coding_Agent_Prompt.md), [`docs/implementation-roadmap.md`](implementation-roadmap.md), and this file.
2. **Contract changes:** Whenever modifying `services/api/app/domain/{enums,schemas}.py` or `routes.py`, re-run `uv run python scripts/export_openapi.py`, update `apps/web/src/api/types.ts`, update `docs/api-contract.md`, and run `uv run pytest -v`.
3. **Recommended next agent tasks:**
   - **ML & Evaluation agent:** Download and verify license terms for Jasansky et al. (2024) labels (Zenodo 14195737); build dataset adapter using `align_categorical_mask()` and `ml/splits/spatial.py` (keeping an isolated Indian holdout); train compact 6-band U-Net only if compute/data allow, and benchmark vs `spectral-baseline-screen` with `ml/evaluate/metrics.py`.
   - **API / Integration agent:** Wire `evaluate_temporal_persistence()`, `evaluate_receptor_overlays()`, `render_quality_png()`, and `compute_image_overlay_bounds_wgs84()` into `services/api/app/services/pipeline.py`, and switch line 201 to `transform_geometry_crs()` to clear the final Shapely warning.
   - **Frontend agent:** Expand `apps/web/src/api/types.ts` and `client.ts` against `docs/openapi.json`; build the MapLibre GL JS layer/swipe viewer (`features/map/`), case detail & review panel (`features/cases/`), recommendations/MCDA table (`features/recommendations/`), and recovery/monitoring UI (`features/recovery/`). Review Recharts v3 and Vitest/jsdom upgrades in a dedicated dependency PR.
   - **Optional live data step (outside offline sandbox):** Run `uv run python scripts/fetch_singrauli_demo.py --dry-run` and `--download --max-scenes 1` to cache real public Sentinel-2 L2A imagery into `data/raw/cache/` and verify actual `raster:bands` scale/offset and cloud cover.
4. **Local setup & verification commands:**
   ```bash
   cp .env.example .env
   uv sync --extra dev --extra signing
   uv run python scripts/seed_demo.py
   uv run ruff check services geospatial ml restoration evidence scripts tests
   uv run pytest -v
   uv run uvicorn app.main:app --app-dir services/api --reload --port 8000
   # Frontend (use npm.cmd on Windows PowerShell if npm.ps1 is blocked):
   cd apps/web && npm ci && npm run typecheck && npm test && npm run build
   ```
5. **Commit hygiene:** Exclude `.env`, `*.pem`, `*.key`, `*.db`, checkpoints, `data/raw/*`, `data/processed/*`, `data/runtime/*`, `data/exports/*`, `.venv/`, and `node_modules/`. Record every change in `CHANGELOG.md` and push cleanly to `https://github.com/Eurt-labs/TerraShield.git`.
