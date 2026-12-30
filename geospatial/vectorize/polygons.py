"""Postprocessing, connected-component filtering, polygonization, and projected/geodesic area."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from pyproj import CRS, Transformer
from rasterio.features import shapes
from rasterio.transform import Affine
from scipy.ndimage import label as cc_label
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

from geospatial.ingestion.validation import compute_geodesic_area_m2, transform_geometry_crs


@dataclass
class VectorizedChange:
    cleaned_mask: np.ndarray
    geometry_projected: Polygon | MultiPolygon | None
    geometry_wgs84: dict[str, Any] | None
    area_m2: float
    area_ha: float
    pixel_area_m2: float
    changed_pixel_count: int
    component_count: int
    measurement_crs: str
    geodesic_area_ha: float = 0.0
    area_discrepancy_pct: float = 0.0


def filter_small_components(
    raw_mask: np.ndarray,
    both_valid: np.ndarray,
    min_component_pixels: int = 4,
    connectivity: int = 2,
) -> tuple[np.ndarray, int]:
    """Remove connected components smaller than min_component_pixels inside valid mask.

    Returns (cleaned_bool_mask, retained_component_count).
    """
    valid_change = np.asarray(raw_mask, dtype=bool) & np.asarray(both_valid, dtype=bool)
    if not np.any(valid_change):
        return np.zeros_like(valid_change, dtype=bool), 0

    structure = np.ones((3, 3), dtype=int) if connectivity == 2 else None
    labeled, num_features = cc_label(valid_change, structure=structure)
    if num_features == 0:
        return np.zeros_like(valid_change, dtype=bool), 0

    counts = np.bincount(labeled.ravel())
    keep_labels = np.nonzero(counts[1:] >= max(1, min_component_pixels))[0] + 1
    if len(keep_labels) == 0:
        return np.zeros_like(valid_change, dtype=bool), 0

    cleaned = np.isin(labeled, keep_labels)
    return cleaned.astype(bool), int(len(keep_labels))


def polygonize_and_measure(
    raw_mask: np.ndarray,
    both_valid: np.ndarray,
    transform: Affine,
    crs: CRS,
    min_component_pixels: int = 4,
    simplify_tolerance_m: float = 0.0,
) -> VectorizedChange:
    """Polygonize valid change pixels and measure exact area in hectares in a projected CRS.

    Preserves interior holes, prevents double-counting via unary_union, cross-checks against
    WGS84 geodesic area, and refuses to measure hectares directly in EPSG:4326 degrees.
    """
    if crs.is_geographic:
        raise ValueError(
            "Refusing to compute pixel area directly in geographic CRS (degrees). "
            "Reproject to a projected equal-area/UTM CRS first."
        )

    cleaned, comp_count = filter_small_components(
        raw_mask=raw_mask,
        both_valid=both_valid,
        min_component_pixels=min_component_pixels,
    )
    pixel_area_m2 = abs(float(transform.a * transform.e - transform.b * transform.d))
    changed_count = int(np.sum(cleaned))
    if changed_count == 0:
        return VectorizedChange(
            cleaned_mask=cleaned,
            geometry_projected=None,
            geometry_wgs84=None,
            area_m2=0.0,
            area_ha=0.0,
            pixel_area_m2=pixel_area_m2,
            changed_pixel_count=0,
            component_count=0,
            measurement_crs=crs.to_string(),
            geodesic_area_ha=0.0,
            area_discrepancy_pct=0.0,
        )

    polys: list[Polygon | MultiPolygon] = []
    for geom_dict, val in shapes(cleaned.astype(np.uint8), mask=cleaned, transform=transform):
        if int(val) != 1:
            continue
        geom = shape(geom_dict)
        if not geom.is_valid:
            geom = make_valid(geom)
        if isinstance(geom, (Polygon, MultiPolygon)) and not geom.is_empty:
            polys.append(geom)

    if not polys:
        return VectorizedChange(
            cleaned_mask=cleaned,
            geometry_projected=None,
            geometry_wgs84=None,
            area_m2=0.0,
            area_ha=0.0,
            pixel_area_m2=pixel_area_m2,
            changed_pixel_count=changed_count,
            component_count=0,
            measurement_crs=crs.to_string(),
            geodesic_area_ha=0.0,
            area_discrepancy_pct=0.0,
        )

    merged = unary_union(polys)
    if simplify_tolerance_m > 0.0:
        merged = merged.simplify(simplify_tolerance_m, preserve_topology=True)
    if not merged.is_valid:
        merged = make_valid(merged)
    area_m2 = float(merged.area)
    area_ha = area_m2 / 10_000.0

    to_wgs84 = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    geom_wgs84 = transform_geometry_crs(merged, to_wgs84)
    geod_ha = (
        compute_geodesic_area_m2(geom_wgs84) / 10_000.0
        if isinstance(geom_wgs84, (Polygon, MultiPolygon))
        else 0.0
    )
    discrepancy_pct = abs(area_ha - geod_ha) / area_ha * 100.0 if area_ha > 0 else 0.0

    return VectorizedChange(
        cleaned_mask=cleaned,
        geometry_projected=merged,
        geometry_wgs84=mapping(geom_wgs84),
        area_m2=area_m2,
        area_ha=area_ha,
        pixel_area_m2=pixel_area_m2,
        changed_pixel_count=changed_count,
        component_count=comp_count,
        measurement_crs=crs.to_string(),
        geodesic_area_ha=round(geod_ha, 6),
        area_discrepancy_pct=round(discrepancy_pct, 4),
    )


def extract_individual_polygons(vec: VectorizedChange) -> list[dict[str, Any]]:
    """Split a merged VectorizedChange into non-overlapping per-component polygon summaries."""
    if vec.geometry_projected is None:
        return []
    proj_crs = CRS.from_user_input(vec.measurement_crs)
    to_wgs84 = Transformer.from_crs(proj_crs, "EPSG:4326", always_xy=True)
    parts: list[Polygon]
    if isinstance(vec.geometry_projected, Polygon):
        parts = [vec.geometry_projected]
    else:
        parts = [g for g in vec.geometry_projected.geoms if isinstance(g, Polygon) and not g.is_empty]

    records: list[dict[str, Any]] = []
    for idx, part in enumerate(parts, start=1):
        area_m2 = float(part.area)
        wgs = transform_geometry_crs(part, to_wgs84)
        c = wgs.centroid
        records.append(
            {
                "part_index": idx,
                "area_m2": round(area_m2, 2),
                "area_ha": round(area_m2 / 10_000.0, 4),
                "hole_count": len(part.interiors),
                "centroid_wgs84": [round(float(c.x), 6), round(float(c.y), 6)],
                "bbox_wgs84": [round(float(b), 6) for b in wgs.bounds],
                "geometry_wgs84": mapping(wgs),
            }
        )
    return records


def build_change_geojson_feature(
    vec: VectorizedChange,
    properties: dict[str, Any],
) -> dict[str, Any]:
    """Wrap vectorized change polygon into a GeoJSON Feature in EPSG:4326."""
    props = dict(properties)
    props.update(
        {
            "area_m2": round(vec.area_m2, 2),
            "area_ha": round(vec.area_ha, 4),
            "geodesic_area_ha": round(vec.geodesic_area_ha, 4),
            "area_discrepancy_pct": round(vec.area_discrepancy_pct, 4),
            "changed_pixel_count": vec.changed_pixel_count,
            "component_count": vec.component_count,
            "measurement_crs": vec.measurement_crs,
            "geometry_crs": "EPSG:4326",
        }
    )
    return {
        "type": "Feature",
        "geometry": vec.geometry_wgs84,
        "properties": props,
    }
