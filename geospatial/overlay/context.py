"""Geospatial context overlays: boundary checks, distances, and overlap in projected CRS."""

from __future__ import annotations

from typing import Any

from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform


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
    cand_proj = shapely_transform(tx.transform, shape(candidate_geom_wgs84))
    bnd_proj = shapely_transform(tx.transform, shape(boundary_layer["geometry"]))

    cand_area = float(cand_proj.area)
    inter = cand_proj.intersection(bnd_proj)
    overlap_m2 = float(inter.area)
    overlap_ha = round(overlap_m2 / 10_000.0, 4)
    overlap_frac = round(overlap_m2 / cand_area, 4) if cand_area > 0 else 0.0
    distance_m = 0.0 if cand_proj.intersects(bnd_proj) else round(float(cand_proj.distance(bnd_proj)), 2)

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
