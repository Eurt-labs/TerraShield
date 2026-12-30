# External Labeled Datasets (Download Instructions Only)

Large external datasets and raw satellite imagery are **NOT** committed to git.
Download only permitted datasets after verifying current terms, checksums, and licenses.

| Source ID | Dataset | Reference URL | Reported License | Status |
|---|---|---|---|---|
| `JASANSKY-2024` | Global ML-ready mining areas (1,210 sites, ~35.6 MB labels; raw imagery excluded) | https://zenodo.org/records/14195737 | CC BY-SA 4.0 (verify) | Catalogued, not downloaded |
| `MAUS-2022` | Global mining polygons v2 (2019 baseline, GeoPackage) | https://doi.org/10.1594/PANGAEA.942325 | CC BY-SA 4.0 (verify) | Catalogued, not downloaded |
| `HANSEN-GFC-2025` | Tree cover and yearly loss v1.13 (30 m) | https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/download.html | CC BY 4.0 (verify) | Catalogued, not downloaded |
| `ESA-WORLDCOVER` | ESA WorldCover 2021 (10 m static baseline) | https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200 | Verify current terms | Catalogued, not downloaded |

## Mandatory Rules
1. Keep **mine footprints** distinct from **legal concession/lease boundaries**.
2. Split datasets by **site/region/spatial block and date** *before* chipping (use `ml/splits/spatial.py`).
3. Keep an **independent Indian holdout** untouched during training and threshold calibration.
4. Record retrieval date, archive checksum, and license terms in `data/manifests/`.
