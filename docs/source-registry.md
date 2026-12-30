# TerraShield 2.0 — Source Registry Overview

Authoritative machine-readable registry: [`restoration/knowledge/registry/sources.yaml`](../restoration/knowledge/registry/sources.yaml)  
Served live via `GET /api/v1/sources`.

| Source ID | Type | Verification Status | Redistribution |
|---|---|---|---|
| `S2-L2A-EARTHSEARCH` | `satellite_imagery` | `verified_api_live` (metadata note in YAML) | Allowed with Copernicus attribution |
| `SER-2026` | `ecological_standard` | `metadata_only_pending_specialist_review` | Citation / paraphrase only |
| `FAO-RESTORATION` | `ecological_guidance` | `metadata_only_pending_specialist_review` | Link & citation only |
| `FAO-FLR` | `ecological_guidance` | `metadata_only_pending_specialist_review` | Link & citation only |
| `MOC-INDIA-2025` | `regulatory_guidance` | `metadata_only_pending_specialist_review` | Link & citation only (coal/lignite only) |
| `CCO-CLOSURE-2025` | `regulatory_guidance` | `metadata_only_pending_specialist_review` | Link & citation only (coal/lignite only) |
| `JASANSKY-2024` | `labeled_dataset` | `catalogued_not_downloaded` | Confirm CC BY-SA 4.0 terms |
| `MAUS-2022` | `historical_inventory` | `catalogued_not_downloaded` | Confirm CC BY-SA 4.0 terms |
| `COPERNICUS-DEM-GLO30` | `terrain_context` | `catalogued_not_downloaded` | Not bundled in P0 |
| `SOILGRIDS-250M` | `soil_context` | `catalogued_not_downloaded` | Not bundled in P0 |
| `HYDROSHEDS` | `hydrology_context` | `catalogued_not_downloaded` | Verify terms before bundling |

No copyrighted full texts, protected boundaries (e.g., WDPCA raw polygons), or restricted datasets are committed.
