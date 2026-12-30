"""AOI GeoJSON validation, geodesic area computation, and URL allowlist checks."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from pyproj import CRS, Geod
from shapely.geometry import MultiPolygon, Polygon, shape

_WGS84_GEOD = Geod(ellps="WGS84")


class AOIValidationError(ValueError):
    """Raised when an AOI geometry or provider URL violates safety constraints."""


def compute_geodesic_area_m2(geom: Polygon | MultiPolygon) -> float:
    """Compute surface area in square metres on the WGS84 ellipsoid."""
    area, _ = _WGS84_GEOD.geometry_area_perimeter(geom)
    return abs(float(area))


def validate_ring_closure(ring: list[list[float]]) -> None:
    if len(ring) < 4:
        raise AOIValidationError("Polygon linear ring must have at least 4 coordinates.")
    first, last = ring[0], ring[-1]
    if len(first) < 2 or len(last) < 2:
        raise AOIValidationError("Coordinates must include [longitude, latitude].")
    if first[0] != last[0] or first[1] != last[1]:
        raise AOIValidationError("Polygon linear ring is not closed (first != last).")
    for pt in ring:
        if len(pt) < 2:
            raise AOIValidationError("Invalid coordinate tuple.")
        lon, lat = float(pt[0]), float(pt[1])
        if not (-180.0 <= lon <= 180.0) or not (-90.0 <= lat <= 90.0):
            raise AOIValidationError(f"Coordinate out of EPSG:4326 range: [{lon}, {lat}].")


def validate_aoi_geojson(
    geojson: dict[str, Any],
    max_area_km2: float = 250.0,
    min_area_ha: float = 0.01,
) -> tuple[Polygon | MultiPolygon, float, list[float]]:
    """Validate EPSG:4326 Polygon/MultiPolygon GeoJSON and return (geom, area_km2, bbox)."""
    if not isinstance(geojson, dict):
        raise AOIValidationError("AOI must be a GeoJSON geometry object.")
    geom_type = geojson.get("type")
    coords = geojson.get("coordinates")
    if geom_type not in {"Polygon", "MultiPolygon"} or not coords:
        raise AOIValidationError("AOI type must be Polygon or MultiPolygon with coordinates.")

    if geom_type == "Polygon":
        for ring in coords:
            validate_ring_closure(ring)
    else:
        for poly_coords in coords:
            if not poly_coords:
                raise AOIValidationError("MultiPolygon contains an empty polygon.")
            for ring in poly_coords:
                validate_ring_closure(ring)

    geom = shape(geojson)
    if not isinstance(geom, (Polygon, MultiPolygon)):
        raise AOIValidationError("Parsed geometry is not a Polygon or MultiPolygon.")
    if geom.is_empty or not geom.is_valid:
        raise AOIValidationError("AOI geometry is invalid or self-intersecting.")

    area_m2 = compute_geodesic_area_m2(geom)
    area_ha = area_m2 / 10_000.0
    area_km2 = area_m2 / 1_000_000.0
    if area_ha < min_area_ha:
        raise AOIValidationError(f"AOI area ({area_ha:.4f} ha) is below minimum {min_area_ha} ha.")
    if area_km2 > max_area_km2:
        raise AOIValidationError(
            f"AOI area ({area_km2:.2f} km2) exceeds maximum allowed {max_area_km2:.2f} km2."
        )

    minx, miny, maxx, maxy = geom.bounds
    bbox = [float(minx), float(miny), float(maxx), float(maxy)]
    return geom, area_km2, bbox


def infer_utm_crs(geom: Polygon | MultiPolygon) -> CRS:
    """Choose an appropriate UTM projected CRS from the geometry centroid."""
    centroid = geom.centroid
    lon, lat = centroid.x, centroid.y
    zone = int((lon + 180.0) // 6.0) + 1
    zone = max(1, min(60, zone))
    epsg = (32600 + zone) if lat >= 0 else (32700 + zone)
    return CRS.from_epsg(epsg)


def validate_allowlisted_url(url: str, allowed_hosts: set[str]) -> str:
    """Reject non-HTTPS URLs and hosts outside the configured allowlist (SSRF defense)."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise AOIValidationError(f"Disallowed URL scheme: {parsed.scheme!r}. HTTPS required.")
    host = (parsed.hostname or "").lower()
    if host not in {h.lower() for h in allowed_hosts}:
        raise AOIValidationError(f"Disallowed host {host!r}; not in provider allowlist.")
    if parsed.username or parsed.password:
        raise AOIValidationError("Credentials in URLs are prohibited.")
    return url
