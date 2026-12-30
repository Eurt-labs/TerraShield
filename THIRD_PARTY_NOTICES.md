# Third-Party Notices & Attributions

Original TerraShield code, schemas, rules summaries, and synthetic test fixtures are
developed for Greenovate 2027. External libraries, datasets, and references remain
governed by their own licenses and terms.

## Core Software Libraries
- **Backend:** FastAPI, Uvicorn, Pydantic / Pydantic Settings, PyYAML, NumPy, SciPy,
  Rasterio/GDAL, Shapely, PyProj, PySTAC Client, Pillow, ReportLab, HTTPX,
  python-multipart, cryptography (optional Ed25519 signing).
- **Frontend:** React, React DOM, TypeScript, Vite, MapLibre GL JS, Recharts, Vitest,
  Testing Library.

## Singrauli imagery

Contains modified Copernicus Sentinel data 2019 and 2026. Sentinel-2 Cloud-Optimized
GeoTIFFs accessed 30 December 2026 through Element 84 Earth Search. TerraShield clips,
resamples, masks and renders the imagery for comparison. See the [AWS registry and
Copernicus terms](https://registry.opendata.aws/sentinel-2-l2a-cogs/).

## Other referenced public datasets
- **Jasansky et al. (2024)** Global ML-ready mining areas (Zenodo 14195737) — reported CC BY-SA 4.0;
  verify before use/redistribution.
- **Maus et al. (2022)** Global mining polygons v2 (PANGAEA 942325) — reported CC BY-SA 4.0.
- **Hansen Global Forest Change 2025 v1.13** — reported CC BY 4.0.
- **ESA WorldCover, Dynamic World, HydroSHEDS, ISRIC SoilGrids, Copernicus DEM GLO-30** —
  verify respective licenses before bundling or redistribution.
- **Protected Planet (WDPCA)** — strict legal/redistribution terms; do not redistribute raw layers.

## Referenced Ecological & Regulatory Guidance (Metadata & Paraphrased Rules Only)
- Society for Ecological Restoration (SER), 3rd ed. (June 2026), DOI 10.1111/rec.70441.
- FAO Sustainable Forest Management Toolbox (Forest Restoration & FLR modules).
- Ministry of Coal, Government of India, Guidelines for Preparation of Mining Plan and Mine
  Closure Plan for Coal and Lignite Blocks (2025).
- Coal Controller's Organization (India), Mine Closure Overview (2025).

No copyrighted full texts, proprietary credentials, or restricted spatial layers are committed.
