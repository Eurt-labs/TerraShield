# Data Card — TerraShield 2.0

## Bundled P0 Fixture: `toy-grid-demo` (`TS-DEMO-001`)
- **Origin:** `synthetic_demo` (NOT real satellite imagery).
- **Generator:** [`scripts/seed_demo.py`](../scripts/seed_demo.py) (deterministic).
- **Files:** `data/demo/manifest.json` + 14 deflated GeoTIFFs in `data/demo/toy_grid/` (~5.7 KB total).
- **CRS & grid:** `EPSG:32644` (UTM Zone 44N), `20 x 20` pixels at `20 m` resolution (`400 m x 400 m`).
- **Radiometric encoding:** Matches Sentinel-2 Collection 1 (`scale=0.0001`, `offset=-0.1`, `nodata=0`).
- **Embedded test scenarios:**
  - Exact `2 x 2` changed block (`4 x 400 m2 = 1,600 m2 = 0.16 ha`).
  - 2 isolated noisy pixels (verifies `min_component_pixels=4` filtering).
  - `2 x 2` high-probability cloud patch (`SCL=9`) covering a bare-soil signal (verifies SCL masking + 1 px dilation prevents false detection under clouds).
  - Synthetic permit boundary (`SYNTH-PERMIT-DEMO-01`, `synthetic: true`) — NOT an official concession lease.
- **Privacy / sensitivity:** Zero PII, zero real operator allegations.

## Planned Real Pilot Data (Not Yet Downloaded / Bundled)
- **Singrauli coalfield benchmark sector** (public Sentinel-2 L2A via Element 84 Earth Search STAC).
- **Jasansky et al. (2024)** mining label archive (Zenodo 14195737) — verify CC BY-SA 4.0 and keep Indian holdout isolated.
- **Maus et al. (2022)** historical footprint baseline — NOT legal authorization boundaries.
