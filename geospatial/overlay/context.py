"""Geospatial context overlays: boundary checks, receptor distances, and GeoJSON loaders."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import unary_union

from geospatial.ingestion.validation import transform_geometry_crs


def load_context_layer_geojson(
    path: Path,
    *,
    layer_id: str,
    layer_type: str,
    source_id: str | None = None,
    as_of: str | None = None,
    license_note: str = "Verify source terms before redistribution",
    synthetic: bool = False,
    stale: bool = False,
    redistribution_allowed: bool = False,
    max_bytes: int = 5_242_880,
) -> dict[str, Any]:
    """Safely load a GeoJSON context overlay file with mandatory provenance metadata."""
    p = Path(path).resolve()
    if p.stat().st_size > max_bytes:
        raise ValueError(f"Context GeoJSON exceeds max allowed size ({max_bytes} bytes): {p.name}")
    raw = json.loads(p.read_text(encoding="utf-8"))
    if raw.get("type") == "FeatureCollection":
        geoms = [shape(f["geometry"]) for f in raw.get("features", []) if f.get("geometry")]
        if not geoms:
            raise ValueError(f"Context layer {layer_id} contains zero geometries.")
        merged = unary_union(geoms)
        from shapely.geometry import mapping

        geom_dict = mapping(merged)
    elif raw.get("type") == "Feature" and raw.get("geometry"):
        geom_dict = raw["geometry"]
    else:
        geom_dict = raw
    return {
        "layer_id": layer_id,
        "layer_type": layer_type,
        "source_id": source_id,
        "as_of": as_of,
        "license": license_note,
        "synthetic": synthetic,
        "stale": stale,
        "redistribution_allowed": redistribution_allowed,
        "geometry": geom_dict,
    }


def evaluate_boundary_overlay(
    candidate_geom_wgs84: dict[str, Any] | None,
    boundary_layer: dict[str, Any] | None,
    measurement_crs: str,
) -> dict[str, Any]:
    """Evaluate overlap and distance between candidate geometry and a dated boundary overlay.

    Never labels an absent or synthetic boundary as legal proof or illegality.
    """
    if boundary_layer is None or not boundary_layer.get("geometry"):
        return {
            "status": "unavailable",
            "layer_id": None,
            "source_id": None,
            "as_of": None,
            "synthetic": False,
            "overlap_area_ha": None,
            "overlap_fraction": None,
            "distance_to_boundary_m": None,
            "measurement_crs": measurement_crs,
            "note": (
                "No authoritative dated concession/permit boundary is available for this case. "
                "Missing boundary remains unknown — never interpreted as illegal."
            ),
        }

    is_synthetic = bool(boundary_layer.get("synthetic", False))
    is_stale = bool(boundary_layer.get("stale", False))
    layer_id = boundary_layer.get("layer_id")
    source_id = boundary_layer.get("source_id")
    as_of = boundary_layer.get("as_of")

    if candidate_geom_wgs84 is None:
        return {
            "status": "synthetic_demo" if is_synthetic else "stale_or_uncertain",
            "layer_id": layer_id,
            "source_id": source_id,
            "as_of": as_of,
            "synthetic": is_synthetic,
            "overlap_area_ha": None,
            "overlap_fraction": None,
            "distance_to_boundary_m": None,
            "measurement_crs": measurement_crs,
            "note": "No candidate change geometry available for boundary overlay.",
        }

    proj_crs = CRS.from_user_input(measurement_crs)
    if proj_crs.is_geographic:
        raise ValueError("Boundary overlay requires a projected CRS for metre/hectare math.")

    tx = Transformer.from_crs("EPSG:4326", proj_crs, always_xy=True)
    cand_proj = transform_geometry_crs(shape(candidate_geom_wgs84), tx)
    bnd_proj = transform_geometry_crs(shape(boundary_layer["geometry"]), tx)

    cand_area = float(cand_proj.area)
    inter = cand_proj.intersection(bnd_proj)
    overlap_m2 = float(inter.area)
    overlap_ha = round(overlap_m2 / 10_000.0, 4)
    overlap_frac = round(overlap_m2 / cand_area, 4) if cand_area > 0 else 0.0
    distance_m = (
        0.0 if cand_proj.intersects(bnd_proj) else round(float(cand_proj.distance(bnd_proj)), 2)
    )

    if is_synthetic:
        status = "synthetic_demo"
        note = (
            "SYNTHETIC DEMO boundary overlay only — NOT an official government concession or "
            "permit boundary. Overlap/distance values illustrate geometric screening only."
        )
    elif is_stale:
        status = "stale_or_uncertain"
        note = (
            "Dated boundary layer may be stale or uncertain. Independent official verification "
            "is required before any authorization interpretation."
        )
    elif overlap_m2 > 0:
        status = "known_intersection"
        note = (
            "Candidate intersects the dated boundary overlay. Boundary overlay is NOT an "
            "authorization or legal-compliance determination."
        )
    else:
        status = "known_no_intersection"
        note = (
            "Candidate does not intersect the dated boundary overlay. Absence of overlap does "
            "NOT automatically prove violation; verify current authorization independently."
        )

    return {
        "status": status,
        "layer_id": layer_id,
        "source_id": source_id,
        "as_of": as_of,
        "synthetic": is_synthetic,
        "overlap_area_ha": overlap_ha,
        "overlap_fraction": overlap_frac,
        "distance_to_boundary_m": distance_m,
        "measurement_crs": proj_crs.to_string(),
        "note": note,
    }


def evaluate_receptor_overlays(
    candidate_geom_wgs84: dict[str, Any] | None,
    context_layers: list[dict[str, Any]],
    measurement_crs: str,
) -> list[dict[str, Any]]:
    """Compute projected distance & overlap for watercourses, ecosystems, and prior footprints.

    Explicitly separates historical mining footprints from legal concession boundaries and
    preserves redistribution restrictions on sensitive layers (e.g., Protected Planet).
    """
    proj_crs = CRS.from_user_input(measurement_crs)
    if proj_crs.is_geographic:
        raise ValueError("Receptor overlay requires a projected CRS for metre/hectare math.")
    if candidate_geom_wgs84 is None or not context_layers:
        return []

    tx = Transformer.from_crs("EPSG:4326", proj_crs, always_xy=True)
    cand_proj = transform_geometry_crs(shape(candidate_geom_wgs84), tx)
    cand_area = float(cand_proj.area)

    results: list[dict[str, Any]] = []
    for layer in context_layers:
        if not layer.get("geometry"):
            continue
        lyr_type = str(layer.get("layer_type", "context"))
        is_synthetic = bool(layer.get("synthetic", False))
        is_stale = bool(layer.get("stale", False))
        redistrib = bool(layer.get("redistribution_allowed", False))
        lyr_proj = transform_geometry_crs(shape(layer["geometry"]), tx)

        intersects = bool(cand_proj.intersects(lyr_proj))
        distance_m = 0.0 if intersects else round(float(cand_proj.distance(lyr_proj)), 2)
        overlap_m2 = float(cand_proj.intersection(lyr_proj).area) if intersects else 0.0
        overlap_ha = round(overlap_m2 / 10_000.0, 4)
        overlap_frac = round(overlap_m2 / cand_area, 4) if cand_area > 0 else 0.0

        if lyr_type == "prior_mine_footprint":
            limit_note = (
                "Historical mine footprint context ONLY — NOT an authorization or lease boundary."
            )
        elif lyr_type == "watercourse":
            limit_note = (
                "Geometric proximity to mapped water ONLY — NOT proof of contamination or runoff."
            )
        elif lyr_type == "protected_area":
            limit_note = (
                "Dated protected-area overlay — NOT a determination of unauthorized access; "
                "respect redistribution restrictions."
            )
        else:
            limit_note = "Contextual GIS screening only; verify source date and field status."

        if is_synthetic:
            limit_note = f"SYNTHETIC DEMO layer. {limit_note}"
        elif is_stale:
            limit_note = f"STALE/UNCERTAIN dated layer. {limit_note}"

        results.append(
            {
                "layer_id": layer.get("layer_id"),
                "layer_type": lyr_type,
                "source_id": layer.get("source_id"),
                "as_of": layer.get("as_of"),
                "synthetic": is_synthetic,
                "stale": is_stale,
                "redistribution_allowed": redistrib,
                "intersects": intersects,
                "distance_m": distance_m,
                "overlap_area_ha": overlap_ha,
                "overlap_fraction": overlap_frac,
                "measurement_crs": proj_crs.to_string(),
                "interpretation_limit": limit_note,
            }
        )
    return results
