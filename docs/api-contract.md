# TerraShield 2.0 — API Contract

The machine-readable OpenAPI 3.1 contract exported directly from FastAPI is committed at
[`docs/openapi.json`](openapi.json). Regenerate it after any schema or route change:

```bash
uv run python scripts/export_openapi.py
```

## Conventions
- **Versioned prefix:** `/api/v1` (system probes at `/health` and `/ready`).
- **Response error envelope (`ErrorEnvelope`):** `{code, message, request_id, retryable, details}`.
- **Request tracing:** Every response sets `X-Request-ID`.
- **Optimistic concurrency:** State-changing review/plan/task endpoints require `expected_revision`
  and return `409 Conflict` when stale.
- **Auth in `offline_demo`:** Pass `X-Demo-Role` (`demo_viewer`, `analyst`, `ecology_specialist`,
  `field_team`, `land_manager`, `admin`) or bearer token from `POST /api/v1/auth/demo-token`.
- **Geometry:** EPSG:4326 GeoJSON (`[longitude, latitude]`); projected CRS always disclosed in
  `measurement_crs`.

## Implemented Paths (35 paths / 40 HTTP operations)

| Group | Endpoints |
|---|---|
| System / Auth | `GET /health`, `GET /ready`, `GET /api/v1/config/public`, `POST /api/v1/auth/demo-token` |
| Sources & Demo | `GET /api/v1/sources`, `GET /api/v1/demo/sites` |
| Scenes & Jobs | `POST /api/v1/scenes/search`, `POST /api/v1/analyses` (202, optional `Idempotency-Key`), `GET /api/v1/analyses`, `GET /api/v1/analyses/{job_id}`, `POST /api/v1/analyses/{job_id}/cancel`, `GET /api/v1/analyses/{job_id}/results` |
| Cases & Reviews | `GET /api/v1/cases`, `GET /api/v1/cases/{case_id}`, `GET /api/v1/cases/{case_id}/context` (includes `receptor_overlays`, `persistence`, `impact_summary` & `what_to_check_next`), `POST /api/v1/cases/{case_id}/review`, `GET /api/v1/cases/{case_id}/reviews`, `GET /api/v1/cases/{case_id}/observations`, `POST /api/v1/cases/{case_id}/observations` |
| Evidence & Audit | `GET /api/v1/cases/{case_id}/evidence`, `POST /api/v1/cases/{case_id}/exports`, `GET /api/v1/artifacts/{artifact_id}/download`, `POST /api/v1/evidence/{bundle_id}/verify`, `POST /api/v1/evidence/verify-upload`, `GET /api/v1/cases/{case_id}/audit` |
| Recommendations | `GET /api/v1/cases/{case_id}/recommendations`, `POST /api/v1/cases/{case_id}/recommendations` (`rules-v1.1`, 7 gates, optional `strict_access_gate` & `jurisdiction`), `POST /api/v1/cases/{case_id}/recommendations/compare` (read-only MCDA what-if), `POST /api/v1/recommendations/{recommendation_id}/review` |
| Plans & Tasks | `GET /api/v1/cases/{case_id}/plans`, `POST /api/v1/cases/{case_id}/plans`, `GET /api/v1/plans`, `GET /api/v1/plans/{plan_id}`, `PATCH /api/v1/plans/{plan_id}`, `POST /api/v1/plans/{plan_id}/review`, `POST /api/v1/plans/{plan_id}/tasks`, `PATCH /api/v1/tasks/{task_id}` |
| Monitoring | `GET /api/v1/plans/{plan_id}/monitoring`, `POST /api/v1/plans/{plan_id}/monitoring/observations`, `POST /api/v1/plans/{plan_id}/monitoring/review` |

### Frontend TypeScript Contract Note (`v0.6.0-frontend`)
`apps/web/src/api/types.ts` and `apps/web/src/api/client.ts` now cover all **35 paths / 40 HTTP
operations** in `docs/openapi.json` (including scene search, `/cancel`, case detail/context/review/
field observations, evidence export/verify/`verify-upload`/audit, recommendations/`/compare`/review,
recovery plans/tasks, and monitoring observations/`monitoring_summary`/review).

### Final QA v1.0.0-qa-integration Compatibility Note
OpenAPI version bumped to `1.0.0` (synced with `GET /health`), `GET /api/v1/config/public` now
reports live `rec_service.mode` (`rules_plus_bm25`), and all `422` responses use
`status.HTTP_422_UNPROCESSABLE_CONTENT` with **35 paths / 40 HTTP operations** unchanged.

### Geospatial v0.2.0 Compatibility Note
All 32 paths / 37 HTTP operations remain unchanged with zero drift (`docs/openapi.json` matches
FastAPI output). `GET /api/v1/demo/sites` now serves all 3 `synthetic_demo` sites from
`data/demo/manifest.json` (`schema_version: "1.1"`).

### AI/ML v0.3.0 Compatibility Note
All 32 paths / 37 HTTP operations remain unchanged with zero drift (`docs/openapi.json` matches
FastAPI output). `GET /api/v1/config/public` continues to report `is_trained_model: false` and
`calibrated: false` for the active `spectral-baseline-screen (baseline-v1)` detector.

## Deferred Optional Routes (P1)
- `GET /api/v1/tiles/{layer_id}/{z}/{x}/{y}` (dynamic COG/TiTiler tile serving; P0 uses rendered RGBA PNG artifacts + `overlay_bounds_wgs84` via `/api/v1/artifacts/{id}/download`).

## Online Sentinel-2 analysis

`POST /api/v1/analyses` with `provider: "earth_search_stac"` discovers scenes and processes
clipped Sentinel-2 L2A bands through the same spectral pipeline as cached inputs. The before
and after windows must be ordered and disjoint. The configured scene count, date window and
area limits apply. Live grids are limited to 2.5 million cells and 50 km per side in UTM.
The job reports separate scene discovery, satellite window reading and compositing stages.
Use `GET /api/v1/analyses/{job_id}/results` for acquired scene IDs and UTC dates
(`source_acquisitions`), coverage, overlay bounds and preview artifacts. An
`insufficient_coverage` result provides imagery for inspection and produces zero candidates.
Permit boundaries and historical forest context remain unavailable for newly drawn areas.

### Backend & Security v0.4.0 Update
Added `POST /api/v1/analyses/{job_id}/cancel`, `POST /api/v1/evidence/verify-upload`, optional
`Idempotency-Key` header on `POST /api/v1/analyses`, and `receptor_overlays` + `persistence`
fields in `GET /api/v1/cases/{case_id}/context`. `docs/openapi.json` updated (34 paths / 39 ops).

### Environmental Intelligence v0.5.0 Update
Added `POST /api/v1/cases/{case_id}/recommendations/compare` (read-only MCDA what-if comparison),
`impact_summary` + `what_to_check_next` in `GET /api/v1/cases/{case_id}/context`,
`monitoring_summary` in `GET /api/v1/plans/{plan_id}/monitoring`, auto-computed `ndvi_delta_vs_baseline_used`
and `duplicate_alert_suppressed` in `POST /api/v1/plans/{plan_id}/monitoring/observations`,
`rag_optional` enum support (`LLM_PROVIDER=disabled` by default), `rank_position` / `is_tied` /
`criteria_provenance` on `RankingBreakdown`, and `409` rejection when adding rejected/ineligible
recommendations to a plan. `docs/openapi.json` updated (**35 paths / 40 HTTP operations**).
