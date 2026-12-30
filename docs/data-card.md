# Data Card — TerraShield 2.0

## Singrauli, India — observed_public

Contains modified Copernicus Sentinel data 2019 and 2026. The offline study area covers
82.565–82.660° E and 24.085–24.175° N in tile 44QPM. Earth Search supplied these L2A items.

| Acquisition UTC | Item | Tile cloud cover |
|---|---|---|
| 2019-11-27 05:12:11 | [S2A_44QPM_20191127_1_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_44QPM_20191127_1_L2A) | 0.001821% |
| 2026-11-25 05:12:14 | [S2B_44QPM_20261125_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_44QPM_20261125_0_L2A) | 0.064024% |

The clips use a common 20 m EPSG:32644 grid, six reflectance bands and nearest-neighbor
scene classification. Both items report `earthsearch:boa_offset_applied=true`. Their
COGs already include the offset, so rescaling uses the catalog scale and zero additional
offset. The [catalog](../data/demo/singrauli/catalog.json) retains source URLs, offsets
and checksums. The default run had 99.41% valid coverage across both dates. Residual
haze and processing baseline differences (05.00 and 05.13) can affect the comparison.
No independent labels, prior forest layer, third date or authoritative permit layer are
included for this site. Interpret changes as screening candidates.

To rebuild from Earth Search, run `uv run python scripts/prepare_singrauli.py` and then
`uv run python scripts/seed_demo.py`. The latter also works offline with the bundled clips.

## Synthetic offline fixtures

- **Origin:** `synthetic_demo` for the three sites below.
- **Generator:** [`scripts/seed_demo.py`](../scripts/seed_demo.py) (deterministic).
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

## Planned independent labels
- **Jasansky et al. (2024)** mining label archive (Zenodo 14195737) — verify CC BY-SA 4.0 and keep Indian holdout isolated.
- **Maus et al. (2022)** historical footprint baseline — NOT legal authorization boundaries (enforced by `DatasetRecord.validate()`).
