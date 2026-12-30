# Data Card — TerraShield 2.0

## Bundled P0 Offline Fixtures (`data/demo/manifest.json`, schema `1.1`)
- **Origin:** `synthetic_demo` for ALL bundled sites (NOT real satellite imagery).
- **Generator:** [`scripts/seed_demo.py`](../scripts/seed_demo.py) (deterministic).
- **Total size:** 59 files, **55,200 bytes (~54 KB)** total (deflated GeoTIFFs + GeoJSON + manifest).
- **CRS & grid:** `EPSG:32644` (UTM Zone 44N), `20 x 20` pixels at `20 m` resolution (`400 m x 400 m`).
- **Radiometric encoding:** Matches Sentinel-2 Collection 1 (`scale=0.0001`, `offset=-0.1`, `nodata=0`).

### 1. `toy-grid-demo` (`TS-DEMO-001` — `data/demo/toy_grid/`)
- `2` matched-season epochs (`2019-11-15`, `2026-11-15`).
- Exact `2 x 2` changed block (`4 x 400 m² = 1,600 m² = 0.16 ha`).
- 2 isolated noisy pixels (verifies `min_component_pixels=4` filtering).
- `2 x 2` high-probability cloud patch (`SCL=9`) covering a bare-soil signal (verifies SCL masking + 1 px dilation).
- Partial synthetic permit boundary (`SYNTH-PERMIT-DEMO-01`, `synthetic: true`) — NOT an official concession lease.

### 2. `synth-forest-persistence-demo` (`data/demo/forest_persistence/`)
- `3` matched-season epochs (`2019-11-15`, `2025-11-15`, `2026-11-15`).
- `prior_forest_mask.tif` (nearest-neighbor alignment test, southernmost 2 rows excluded).
- `3 x 3` persistent clearing (`0.36 ha`, stays declined in 2026) vs `2 x 2` transient harvest-like rebound (`0.16 ha`, recovers in 2026).
- `synthetic_watercourse.geojson` (`SYNTH-STREAM-01`, `synthetic: true`) for projected distance checks.
- **No** concession boundary attached (status stays `unavailable`).

### 3. `synth-hard-negative-demo` (`data/demo/hard_negative/`)
- `2` clear dry-season epochs (`2019-11-15`, `2026-11-15`) containing seasonal water expansion (`MNDWI = +0.60`, excluded from mine candidates) and cloud shadow (`SCL=3`) covering bare soil.
- `1` alternate heavily cloudy monsoon scene (`2026-07-15`, 96% clouds, 4% clear pixels) testing `insufficient_coverage` and mismatched-season warnings (`Nov` vs `Jul`).

- **Privacy / sensitivity:** Zero PII, zero real operator allegations.

## Planned Real Pilot Data (Not Yet Downloaded / Bundled)
- **Singrauli coalfield benchmark sector** (public Sentinel-2 L2A via Element 84 Earth Search STAC). Tooling ready in [`scripts/fetch_singrauli_demo.py`](../scripts/fetch_singrauli_demo.py) (`--dry-run` / `--download`); live network access is blocked inside the sandboxed coding environment.
- **Jasansky et al. (2024)** mining label archive (Zenodo 14195737) — verify CC BY-SA 4.0 and keep Indian holdout isolated.
- **Maus et al. (2022)** historical footprint baseline — NOT legal authorization boundaries (enforced by `DatasetRecord.validate()`).
