"""End-to-end geospatial + ML analysis orchestration service."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.features import rasterize

from app.config import Settings
from app.repositories.db import TerraShieldRepository
from evidence.manifest.builder import sha256_file
from geospatial.indices.spectral import (
    compute_index_deltas,
    compute_review_priority,
    compute_spectral_indices,
    compute_valid_coverage_fraction,
)
from geospatial.indices.temporal import check_same_season_compatibility
from geospatial.ingestion.cache import DatasetCacheManager
from geospatial.ingestion.providers import (
    EarthSearchSTACProvider,
    LocalManifestProvider,
)
from geospatial.ingestion.validation import (
    compute_aoi_hash,
    infer_utm_crs,
    transform_geometry_crs,
    validate_aoi_geojson,
)
from geospatial.overlay.context import (
    evaluate_boundary_overlay,
    evaluate_receptor_overlays,
    load_context_layer_geojson,
)
from geospatial.preprocess.alignment import (
    SPECTRAL_BANDS,
    align_categorical_mask,
    build_epoch_composite,
    build_target_grid,
    check_radiometric_compatibility,
    verify_grid_alignment,
)
from geospatial.tiles.render import (
    compute_image_overlay_bounds_wgs84,
    render_mask_png,
    render_quality_png,
    render_rgb_png,
    render_scalar_png,
)
from geospatial.vectorize.polygons import build_change_geojson_feature
from ml.infer.base import ForestBaselineAdapter, SpectralBaselineAdapter
from ml.infer.pipeline import InferencePipeline


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _check_cancelled(
    job_id: str,
    repo: TerraShieldRepository,
    cancel_event: threading.Event | None,
) -> bool:
    if cancel_event is not None and cancel_event.is_set():
        return True
    job = repo.get_job(job_id)
    return bool(job and job.get("status") == "cancelled")


def run_analysis_job(
    *,
    job_id: str,
    req_dict: dict[str, Any],
    settings: Settings,
    repo: TerraShieldRepository,
    local_provider: LocalManifestProvider,
    actor_id: str,
    actor_role: str,
    site_override_id: str | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Execute a bounded geospatial + ML change-screening job and persist truthful outputs."""
    thresholds = settings.load_yaml(settings.pipeline_config_path)
    quality_cfg = thresholds.get("quality", {})
    mine_cfg = dict(thresholds.get("baseline_mine_candidate", {}))
    forest_cfg = dict(thresholds.get("baseline_forest_disturbance", {}))
    priority_cfg = thresholds.get("review_priority", {})
    opts = req_dict.get("options", {})

    min_comp = int(opts.get("min_component_pixels", mine_cfg.get("min_component_pixels", 4)))
    dilation = int(opts.get("cloud_dilation_pixels", quality_cfg.get("cloud_dilation_pixels", 1)))
    target_res = float(
        opts.get("target_resolution_m", thresholds.get("grid", {}).get("target_resolution_m", 20))
    )
    max_cloud = float(opts.get("max_scene_cloud_percent", 20.0))
    invalid_scl = frozenset(quality_cfg.get("invalid_scl_classes", [0, 1, 3, 8, 9, 10, 11]))
    min_cov = float(quality_cfg.get("min_valid_coverage_fraction", 0.50))
    remote_stage: str | None = None

    try:
        if _check_cancelled(job_id, repo, cancel_event):
            return repo.get_job(job_id) or {}

        repo.update_job(job_id, status="running", stage="validating_aoi", progress=0.05)
        aoi_geom, area_km2, bbox = validate_aoi_geojson(
            req_dict["aoi"], max_area_km2=settings.max_aoi_km2
        )

        before_start = datetime.fromisoformat(req_dict["before"]["start"]).date()
        before_end = datetime.fromisoformat(req_dict["before"]["end"]).date()
        after_start = datetime.fromisoformat(req_dict["after"]["start"]).date()
        after_end = datetime.fromisoformat(req_dict["after"]["end"]).date()

        warnings: list[str] = []
        season_ok, season_gap, season_note = check_same_season_compatibility(
            [(before_start, before_end), (after_start, after_end)]
        )
        if not season_ok:
            warnings.append(season_note)

        provider_name = req_dict.get("provider", "local_demo")
        if provider_name == "local_demo":
            provider: LocalManifestProvider | EarthSearchSTACProvider = local_provider
        else:
            provider = EarthSearchSTACProvider(
                endpoint=settings.stac_endpoint,
                collection=settings.stac_collection,
                allowed_hosts=settings.allowed_stac_hosts,
            )

        repo.update_job(job_id, stage="discovering_scenes", progress=0.15)
        remote = isinstance(provider, EarthSearchSTACProvider)
        if remote:
            remote_stage = "stac_unavailable"
        before_scenes = provider.search(
            req_dict["aoi"], before_start, before_end, max_cloud, settings.max_scenes_per_window
        )
        if _check_cancelled(job_id, repo, cancel_event):
            return repo.get_job(job_id) or {}
        after_scenes = provider.search(
            req_dict["aoi"], after_start, after_end, max_cloud, settings.max_scenes_per_window
        )
        remote_stage = None
        if not before_scenes or not after_scenes:
            msg = (
                f"No matching scenes found (before={len(before_scenes)}, after={len(after_scenes)}). "
                "Try expanding the date window, relaxing max cloud cover, or selecting a cached demo site."
            )
            repo.update_job(
                job_id,
                status="failed",
                stage="no_scenes_found",
                error_code="NO_SCENES_FOUND",
                error_message=msg,
                completed=True,
            )
            return repo.get_job(job_id) or {}

        warnings.extend(check_radiometric_compatibility(before_scenes + after_scenes))

        for sc in before_scenes + after_scenes:
            repo.upsert_scene(sc)

        if _check_cancelled(job_id, repo, cancel_event):
            return repo.get_job(job_id) or {}

        # Match local site metadata (boundary overlay, optional prior forest mask, context, follow-up)
        matched_site = None
        if not remote:
            matched_site = local_provider.get_site(site_override_id) if site_override_id else None
        if not remote and matched_site is None:
            for s in local_provider.sites:
                if before_scenes[0]["item_id"] in s.get("cached_scene_ids", []):
                    matched_site = s
                    break

        origin = str(
            (matched_site or {}).get("data_origin")
            or before_scenes[0].get("data_origin")
            or "unknown"
        )
        if any(s.get("data_origin") == "synthetic_demo" for s in before_scenes + after_scenes):
            origin = "synthetic_demo"

        aoi_hash = compute_aoi_hash(req_dict["aoi"])[:12]
        repo.save_aoi(
            {
                "aoi_id": f"AOI-{aoi_hash.upper()}",
                "label": req_dict.get("site_label") or (matched_site or {}).get("label") or aoi_hash,
                "geometry_wgs84": req_dict["aoi"],
                "bbox": bbox,
                "area_ha": round(area_km2 * 100.0, 4),
                "data_origin": origin,
                "created_by": actor_id,
            }
        )

        req_bands = list(SPECTRAL_BANDS) + ["SCL"]
        source_scene_ids = [s["item_id"] for s in before_scenes + after_scenes]
        source_acquisitions = [
            {"epoch": epoch, "item_id": scene["item_id"], "acquired_at": scene["acquired_at"]}
            for epoch, scenes in (("before", before_scenes), ("after", after_scenes))
            for scene in scenes
        ]
        epsg = None if remote else before_scenes[0].get("epsg")
        target_crs = CRS.from_epsg(int(epsg)) if epsg else infer_utm_crs(aoi_geom)
        grid = build_target_grid(aoi_geom, target_crs=target_crs, resolution_m=target_res)
        if remote and (
            grid.width * grid.height > 2_500_000
            or max(grid.width, grid.height) * target_res > 50_000
        ):
            repo.update_job(
                job_id, status="failed", stage="area_too_large", error_code="GRID_TOO_LARGE",
                error_message="Draw a more compact area or choose a coarser target grid.", completed=True,
            )
            return repo.get_job(job_id) or {}
        overlay_bounds = compute_image_overlay_bounds_wgs84(grid)
        composite_options = {
            "invalid_scl_classes": invalid_scl,
            "cloud_dilation_pixels": dilation,
            "valid_min": float(quality_cfg.get("valid_reflectance_min", -0.05)),
            "valid_max": float(quality_cfg.get("valid_reflectance_max", 1.5)),
        }
        after_scl_preview = None
        if isinstance(provider, EarthSearchSTACProvider):
            repo.update_job(
                job_id, stage="reading_satellite_windows", progress=0.23,
                data_origin=origin, source_scene_ids=source_scene_ids,
            )
            remote_stage = "imagery_unavailable"
            # Keep clipped reflectance scoped to this job. Concurrent jobs never write the same files.
            with TemporaryDirectory(prefix="terrashield-sentinel-") as scratch:
                cache = DatasetCacheManager(Path(scratch))
                assets_by_scene = {}
                unique_scene_ids = list(dict.fromkeys(source_scene_ids))
                for index, scene_id in enumerate(unique_scene_ids):
                    if _check_cancelled(job_id, repo, cancel_event):
                        return repo.get_job(job_id) or {}
                    clip = provider.cache_clipped_scene(
                        scene_id, req_dict["aoi"], req_bands, cache,
                        target_crs=grid.crs, resolution_m=target_res,
                        cancelled=lambda: _check_cancelled(job_id, repo, cancel_event),
                    )
                    assets_by_scene[scene_id] = cache.resolve_cached_assets(clip["cache_key"])
                    repo.update_job(
                        job_id, progress=0.23 + 0.20 * (index + 1) / len(unique_scene_ids)
                    )
                remote_stage = None
                repo.update_job(job_id, stage="aligning_and_compositing", progress=0.44)
                before_comp = build_epoch_composite(
                    [(s["item_id"], assets_by_scene[s["item_id"]]) for s in before_scenes],
                    grid, **composite_options,
                )
                after_comp = build_epoch_composite(
                    [(s["item_id"], assets_by_scene[s["item_id"]]) for s in after_scenes],
                    grid, **composite_options,
                )
                if len(after_scenes) == 1:
                    with rasterio.open(assets_by_scene[after_scenes[0]["item_id"]]["SCL"]["resolved_path"]) as scl:
                        after_scl_preview = scl.read(1)
        else:
            repo.update_job(
                job_id, stage="aligning_and_compositing", progress=0.35,
                data_origin=origin, source_scene_ids=source_scene_ids,
            )
            before_comp = build_epoch_composite(
                [(s["item_id"], provider.resolve_assets(s["item_id"], req_bands)) for s in before_scenes],
                grid, **composite_options,
            )
            after_comp = build_epoch_composite(
                [(s["item_id"], provider.resolve_assets(s["item_id"], req_bands)) for s in after_scenes],
                grid, **composite_options,
            )
            after_scl_preview = local_provider.fetch_window(
                after_scenes[0]["item_id"], req_dict["aoi"], ["SCL"],
                target_crs=grid.crs, resolution_m=target_res,
            ).scl

        verify_grid_alignment(before_comp.grid, after_comp.grid)

        # Optional follow-up matched-season epoch for temporal persistence verification
        followup_epochs: list[tuple[dict[str, np.ndarray], np.ndarray]] = []
        followup_win = (matched_site or {}).get("monitoring_followup")
        if followup_win and followup_win.get("start") and followup_win.get("end"):
            f_start = datetime.fromisoformat(followup_win["start"]).date()
            f_end = datetime.fromisoformat(followup_win["end"]).date()
            f_ok, _, _ = check_same_season_compatibility([(before_start, before_end), (f_start, f_end)])
            if f_ok:
                f_scenes = local_provider.search(
                    req_dict["aoi"], f_start, f_end, max_cloud, settings.max_scenes_per_window
                )
                if f_scenes:
                    f_assets = [
                        (s["item_id"], local_provider.resolve_assets(s["item_id"], req_bands))
                        for s in f_scenes
                    ]
                    f_comp = build_epoch_composite(
                        f_assets,
                        grid,
                        invalid_scl_classes=invalid_scl,
                        cloud_dilation_pixels=dilation,
                    )
                    followup_epochs.append((f_comp.bands, f_comp.valid_mask))

        # Optional nearest-neighbor prior forest baseline mask
        prior_forest_mask: np.ndarray | None = None
        pf_rel = (matched_site or {}).get("prior_forest_mask_path")
        if pf_rel:
            pf_path = (local_provider.base_dir / pf_rel).resolve()
            if local_provider.base_dir in pf_path.parents and pf_path.exists():
                prior_forest_mask = align_categorical_mask(pf_path, grid)

        # Build AOI raster mask in projected CRS using Shapely 2.x vectorized transform
        tx = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)
        aoi_proj = transform_geometry_crs(aoi_geom, tx)
        aoi_mask = rasterize(
            [(aoi_proj, 1)],
            out_shape=(grid.height, grid.width),
            transform=grid.transform,
            fill=0,
            dtype=np.uint8,
        ).astype(bool)

        if _check_cancelled(job_id, repo, cancel_event):
            return repo.get_job(job_id) or {}

        repo.update_job(job_id, stage="computing_indices", progress=0.60)
        idx_before = compute_spectral_indices(before_comp.bands, before_comp.valid_mask & aoi_mask)
        idx_after = compute_spectral_indices(after_comp.bands, after_comp.valid_mask & aoi_mask)
        deltas, both_valid = compute_index_deltas(idx_before, idx_after)
        valid_coverage = compute_valid_coverage_fraction(both_valid, aoi_mask=aoi_mask)

        insufficient = valid_coverage < min_cov
        if insufficient:
            warnings.append(
                f"INSUFFICIENT_COVERAGE: valid both-epochs coverage {valid_coverage * 100:.1f}% "
                f"is below configured demo threshold {min_cov * 100:.0f}%. Do not interpret missing "
                "pixels as no change."
            )

        out_dir = settings.resolve_path(settings.data_root) / "runtime" / "jobs" / job_id
        out_dir.mkdir(parents=True, exist_ok=True)

        # Render shared preview layers + pixel quality mask PNG
        shared_pngs: list[tuple[str, str, Path]] = [
            (
                "before_rgb",
                f"{job_id}_before_rgb.png",
                render_rgb_png(
                    before_comp.bands["B04"],
                    before_comp.bands["B03"],
                    before_comp.bands["B02"],
                    before_comp.valid_mask & aoi_mask,
                    out_dir / f"{job_id}_before_rgb.png",
                ),
            ),
            (
                "after_rgb",
                f"{job_id}_after_rgb.png",
                render_rgb_png(
                    after_comp.bands["B04"],
                    after_comp.bands["B03"],
                    after_comp.bands["B02"],
                    after_comp.valid_mask & aoi_mask,
                    out_dir / f"{job_id}_after_rgb.png",
                ),
            ),
            (
                "before_false_color",
                f"{job_id}_before_swir_fc.png",
                render_rgb_png(
                    before_comp.bands["B12"],
                    before_comp.bands["B08"],
                    before_comp.bands["B04"],
                    before_comp.valid_mask & aoi_mask,
                    out_dir / f"{job_id}_before_swir_fc.png",
                    vmin=0.03,
                    vmax=0.45,
                ),
            ),
            (
                "after_false_color",
                f"{job_id}_after_swir_fc.png",
                render_rgb_png(
                    after_comp.bands["B12"],
                    after_comp.bands["B08"],
                    after_comp.bands["B04"],
                    after_comp.valid_mask & aoi_mask,
                    out_dir / f"{job_id}_after_swir_fc.png",
                    vmin=0.03,
                    vmax=0.45,
                ),
            ),
            (
                "ndvi_before",
                f"{job_id}_ndvi_before.png",
                render_scalar_png(
                    idx_before.ndvi,
                    before_comp.valid_mask & aoi_mask,
                    out_dir / f"{job_id}_ndvi_before.png",
                    vmin=-0.1,
                    vmax=0.8,
                    mode="ndvi",
                ),
            ),
            (
                "ndvi_after",
                f"{job_id}_ndvi_after.png",
                render_scalar_png(
                    idx_after.ndvi,
                    after_comp.valid_mask & aoi_mask,
                    out_dir / f"{job_id}_ndvi_after.png",
                    vmin=-0.1,
                    vmax=0.8,
                    mode="ndvi",
                ),
            ),
            (
                "delta_ndvi",
                f"{job_id}_delta_ndvi.png",
                render_scalar_png(
                    deltas["ndvi"],
                    both_valid,
                    out_dir / f"{job_id}_delta_ndvi.png",
                    vmin=-0.5,
                    vmax=0.5,
                    mode="delta",
                ),
            ),
            (
                "quality_mask_png",
                f"{job_id}_quality_mask.png",
                render_quality_png(
                    both_valid,
                    after_scl_preview,
                    out_dir / f"{job_id}_quality_mask.png",
                ),
            ),
        ]

        if _check_cancelled(job_id, repo, cancel_event):
            return repo.get_job(job_id) or {}

        repo.update_job(job_id, stage="vectorizing_and_triage", progress=0.82)
        pipeline_version = req_dict.get("pipeline_version", "baseline-v1")
        ml_pipeline = InferencePipeline(
            mine_adapter=SpectralBaselineAdapter(mine_cfg, version=pipeline_version),
            forest_adapter=ForestBaselineAdapter(forest_cfg, version="forest-baseline-v1"),
            min_valid_coverage=min_cov,
            min_component_pixels=min_comp,
        )

        # Load any declared local context GeoJSON overlays (watercourse, protected areas, etc.)
        loaded_context_layers: list[dict[str, Any]] = []
        for lyr in (matched_site or {}).get("context_layers", []):
            rel = lyr.get("geojson_path")
            if not rel:
                continue
            abs_p = (local_provider.base_dir / rel).resolve()
            if local_provider.base_dir in abs_p.parents and abs_p.exists():
                loaded_context_layers.append(
                    load_context_layer_geojson(
                        abs_p,
                        layer_id=str(lyr.get("layer_id", abs_p.stem)),
                        layer_type=str(lyr.get("layer_type", "context")),
                        source_id=lyr.get("source_id"),
                        as_of=lyr.get("as_of"),
                        synthetic=bool(lyr.get("synthetic", False)),
                        stale=bool(lyr.get("stale", False)),
                        redistribution_allowed=bool(lyr.get("redistribution_allowed", False)),
                    )
                )

        boundary_layer = (matched_site or {}).get("boundary_overlay")
        requested_types = req_dict.get("analysis_types", ["mine_candidate", "forest_disturbance"])
        site_label = (
            req_dict.get("site_label")
            or (matched_site or {}).get("label")
            or f"AOI ({bbox[0]:.3f}, {bbox[1]:.3f})"
        )
        case_ids: list[str] = []
        for atype in ([] if insufficient else requested_types):
            if atype == "mine_candidate":
                inf_res = ml_pipeline.run_mine_screening(
                    before_bands=before_comp.bands,
                    before_valid=before_comp.valid_mask & aoi_mask,
                    after_bands=after_comp.bands,
                    after_valid=after_comp.valid_mask & aoi_mask,
                    transform=grid.transform,
                    crs=grid.crs,
                    data_origin=origin,
                    effective_grid_resolution_m=target_res,
                )
                mask_color = (205, 122, 59, 220)
            else:
                inf_res = ml_pipeline.run_forest_screening(
                    before_bands=before_comp.bands,
                    before_valid=before_comp.valid_mask & aoi_mask,
                    after_bands=after_comp.bands,
                    after_valid=after_comp.valid_mask & aoi_mask,
                    transform=grid.transform,
                    crs=grid.crs,
                    prior_forest_mask=prior_forest_mask,
                    followup_epochs=followup_epochs or None,
                    data_origin=origin,
                    effective_grid_resolution_m=target_res,
                )
                mask_color = (186, 62, 48, 210)

            vec = inf_res.vectorized
            if vec is None or vec.changed_pixel_count == 0:
                continue

            case_id = f"TS-{uuid.uuid4().hex[:6].upper()}"
            boundary = evaluate_boundary_overlay(
                vec.geometry_wgs84, boundary_layer, vec.measurement_crs
            )
            receptor_overlays = evaluate_receptor_overlays(
                vec.geometry_wgs84, loaded_context_layers, vec.measurement_crs
            )
            pers_dict = inf_res.prediction.persistence or {}
            pers_status = str(pers_dict.get("status", "single_pair_unavailable"))
            pers_confirmed: bool | None = (
                True
                if pers_status == "persistent_disturbance"
                else (False if pers_status == "transient_or_recovered" else None)
            )
            priority = compute_review_priority(
                area_ha=vec.area_ha,
                valid_coverage_fraction=valid_coverage,
                persistence_confirmed=pers_confirmed,
                receptor_sensitivity_norm=None,
                cfg=priority_cfg,
            )

            cm = vec.cleaned_mask
            metrics_snapshot = {
                "before_mean_ndvi": round(float(np.nanmean(idx_before.ndvi[cm])), 4),
                "after_mean_ndvi": round(float(np.nanmean(idx_after.ndvi[cm])), 4),
                "mean_delta_ndvi": round(float(np.nanmean(deltas["ndvi"][cm])), 4),
                "mean_delta_nbr": round(float(np.nanmean(deltas["nbr"][cm])), 4),
                "mean_delta_bsi": round(float(np.nanmean(deltas["bsi"][cm])), 4),
                "mean_delta_mndwi": round(float(np.nanmean(deltas["mndwi"][cm])), 4),
                "changed_pixel_count": vec.changed_pixel_count,
                "component_count": vec.component_count,
                "pixel_area_m2": vec.pixel_area_m2,
                "geodesic_area_ha": round(vec.geodesic_area_ha, 4),
                "area_discrepancy_pct": round(vec.area_discrepancy_pct, 4),
                "individual_parts_count": len(inf_res.individual_parts),
                "aoi_area_km2": round(area_km2, 3),
                "grid_bounds_wgs84": bbox,
                "overlay_bounds_wgs84": overlay_bounds,
                "season_compatible": season_ok,
                "season_gap_days": season_gap,
                "persistence": pers_dict,
                "receptor_overlays": receptor_overlays,
                "before_scl_summary": before_comp.scl_summary,
                "after_scl_summary": after_comp.scl_summary,
                "inference_runtime_ms": round(inf_res.runtime_ms, 2),
            }

            case_warnings = [
                "Threshold-only spectral baseline candidate (NOT a trained U-Net model).",
                "Detected land-cover change is NOT proof of illegality or environmental crime.",
            ]
            if not season_ok:
                case_warnings.append(season_note)
            if origin == "synthetic_demo":
                case_warnings.append("Synthetic demonstration fixture — illustrative data only.")
            if boundary.get("synthetic"):
                case_warnings.append(
                    "Boundary overlay is SYNTHETIC DEMO only — NOT an official concession lease."
                )
            elif boundary.get("status") == "unavailable":
                case_warnings.append("Concession/permit boundary unavailable; legality unknown.")

            case_obj = {
                "case_id": case_id,
                "revision": 1,
                "analysis_job_id": job_id,
                "site_label": f"{site_label} — {atype.replace('_', ' ').title()}",
                "origin": origin,
                "candidate_type": atype,
                "geometry": vec.geometry_wgs84,
                "measurement_crs": vec.measurement_crs,
                "before_window": req_dict["before"],
                "after_window": req_dict["after"],
                "source_scene_ids": source_scene_ids,
                "effective_grid_resolution_m": int(target_res),
                "changed_area_ha": round(vec.area_ha, 4),
                "valid_coverage_fraction": round(valid_coverage, 4),
                "confidence": {
                    "value": None,
                    "type": "uncalibrated_spectral_baseline",
                    "calibrated": False,
                    "note": "Spectral baseline does not emit calibrated probabilities.",
                },
                "priority": priority,
                "boundary": boundary,
                "review_state": "candidate",
                "recommendation_status": "needs_verification",
                "algorithm_version": pipeline_version,
                "model_id": inf_res.prediction.model_id,
                "persistence_status": pers_status,
                "evidence_artifact_ids": [],
                "metrics_snapshot": metrics_snapshot,
                "warnings": case_warnings,
                "created_at": _utc_iso(),
                "updated_at": _utc_iso(),
            }
            repo.upsert_case(case_obj, actor_id=actor_id, actor_role=actor_role)

            mask_path = out_dir / f"{case_id}_mask.png"
            render_mask_png(cm, mask_path, color_rgba=mask_color)
            m_sha, m_size = sha256_file(mask_path)
            repo.save_artifact(
                {
                    "artifact_id": f"ART-{uuid.uuid4().hex[:10].upper()}",
                    "kind": "change_mask_png",
                    "case_id": case_id,
                    "job_id": job_id,
                    "filename": mask_path.name,
                    "storage_path": str(mask_path),
                    "mime_type": "image/png",
                    "bytes_size": m_size,
                    "sha256": m_sha,
                    "crs": "EPSG:4326",
                    "resolution_m": target_res,
                    "data_origin": "derived",
                    "source_refs": source_scene_ids,
                    "license": "Derived TerraShield mask",
                }
            )

            feat = build_change_geojson_feature(
                vec,
                {
                    "case_id": case_id,
                    "candidate_type": atype,
                    "origin": origin,
                    "algorithm_version": pipeline_version,
                    "model_id": inf_res.prediction.model_id,
                    "is_trained_model": inf_res.prediction.is_trained_model,
                    "persistence_status": pers_status,
                    "source_scene_ids": source_scene_ids,
                    "valid_coverage_fraction": round(valid_coverage, 4),
                    "boundary_status": boundary["status"],
                },
            )
            fc = {"type": "FeatureCollection", "features": [feat]}
            gj_path = out_dir / f"{case_id}_change.geojson"
            gj_path.write_text(json.dumps(fc, indent=2), encoding="utf-8")
            gj_sha, gj_size = sha256_file(gj_path)
            repo.save_artifact(
                {
                    "artifact_id": f"ART-{uuid.uuid4().hex[:10].upper()}",
                    "kind": "change_geojson",
                    "case_id": case_id,
                    "job_id": job_id,
                    "filename": gj_path.name,
                    "storage_path": str(gj_path),
                    "mime_type": "application/geo+json",
                    "bytes_size": gj_size,
                    "sha256": gj_sha,
                    "crs": "EPSG:4326",
                    "resolution_m": target_res,
                    "data_origin": "derived",
                    "source_refs": source_scene_ids,
                    "license": "Derived TerraShield vector candidate",
                }
            )
            case_ids.append(case_id)

        for case_id in case_ids or [None]:
            for kind, fname, path in shared_pngs:
                digest, size = sha256_file(path)
                repo.save_artifact(
                    {
                        "artifact_id": f"ART-{uuid.uuid4().hex[:10].upper()}",
                        "kind": kind,
                        "case_id": case_id,
                        "job_id": job_id,
                        "filename": fname,
                        "storage_path": str(path),
                        "mime_type": "image/png",
                        "bytes_size": size,
                        "sha256": digest,
                        "crs": "EPSG:4326",
                        "resolution_m": target_res,
                        "data_origin": "derived" if case_id else origin,
                        "source_refs": source_scene_ids,
                        "license": "Copernicus Sentinel data (display-stretched preview)"
                        if origin == "observed_public" else None,
                    }
                )

        repo.update_job(
            job_id,
            status="succeeded",
            stage="insufficient_coverage" if insufficient else "completed",
            progress=1.0,
            data_origin=origin,
            source_scene_ids=source_scene_ids,
            warnings=warnings,
            case_ids=case_ids,
            result_summary={
                "valid_coverage_fraction": round(valid_coverage, 4),
                "aoi_area_km2": round(area_km2, 3),
                "grid_shape": [grid.height, grid.width],
                "grid_bounds_wgs84": bbox,
                "overlay_bounds_wgs84": overlay_bounds,
                "measurement_crs": grid.crs.to_string(),
                "resolution_m": target_res,
                "candidates_created": len(case_ids),
                "source_acquisitions": source_acquisitions,
                "layer_files": {k: fname for k, fname, _ in shared_pngs},
                **({"note": "Insufficient cloud-free valid pixel coverage for reliable change screening."}
                   if insufficient else {}),
            },
            completed=True,
        )
        return repo.get_job(job_id) or {}
    except Exception as exc:  # noqa: BLE001
        if _check_cancelled(job_id, repo, cancel_event):
            return repo.get_job(job_id) or {}
        repo.update_job(
            job_id,
            status="failed",
            stage=remote_stage or "error",
            error_code=remote_stage.upper() if remote_stage else "PIPELINE_ERROR",
            error_message=(
                "Satellite data could not be retrieved. Check your connection and retry."
                if remote_stage else str(exc)[:500]
            ),
            completed=True,
        )
        return repo.get_job(job_id) or {}
