"""AOI GeoJSON validation, geodesic area computation, CRS transforms, and URL allowlist checks."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from urllib.parse import urlparse

import numpy as np
import shapely
from pyproj import CRS, Geod, Transformer
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry

_WGS84_GEOD = Geod(ellps="WGS84")


class AOIValidationError(ValueError):
    """Raised when an AOI geometry or provider URL violates safety constraints."""


def transform_geometry_crs(geom: BaseGeometry, transformer: Transformer) -> BaseGeometry:
    """Reproject a Shapely geometry using Shapely 2.x vectorized transform (no deprecation)."""
    if geom.is_empty:
        return geom

    def _transform_coords(coords: np.ndarray) -> np.ndarray:
        x, y = transformer.transform(coords[:, 0], coords[:, 1])
        if coords.shape[1] > 2:
            return np.column_stack([x, y, coords[:, 2:]])
        return np.column_stack([x, y])

    return shapely.transform(geom, _transform_coords, include_z=geom.has_z)


def compute_geodesic_area_m2(geom: Polygon | MultiPolygon) -> float:
    """Compute surface area in square metres on the WGS84 ellipsoid."""
    area, _ = _WGS84_GEOD.geometry_area_perimeter(geom)
    return abs(float(area))


def compute_aoi_hash(aoi_geojson: dict[str, Any]) -> str:
    """Deterministic SHA-256 digest of a canonicalized GeoJSON geometry."""
    canonical = json.dumps(aoi_geojson, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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
        if not np.isfinite(lon) or not np.isfinite(lat):
            raise AOIValidationError("AOI coordinates must be finite numbers.")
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


def validate_geojson_feature_collection(
    payload: dict[str, Any],
    *,
    max_features: int = 500,
    max_area_km2: float = 250.0,
) -> list[dict[str, Any]]:
    """Validate an imported GeoJSON FeatureCollection safely for context/AOI ingestion."""
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise AOIValidationError("Expected a GeoJSON FeatureCollection object.")
    features = payload.get("features")
    if not isinstance(features, list) or not features:
        raise AOIValidationError("FeatureCollection must contain a non-empty 'features' list.")
    if len(features) > max_features:
        raise AOIValidationError(
            f"FeatureCollection has {len(features)} features; max allowed is {max_features}."
        )
    validated: list[dict[str, Any]] = []
    for idx, feat in enumerate(features):
        if not isinstance(feat, dict) or feat.get("type") != "Feature":
            raise AOIValidationError(f"Invalid Feature object at index {idx}.")
        geom_raw = feat.get("geometry")
        if not isinstance(geom_raw, dict):
            raise AOIValidationError(f"Missing geometry in Feature at index {idx}.")
        gtype = geom_raw.get("type")
        if gtype in {"Polygon", "MultiPolygon"}:
            validate_aoi_geojson(geom_raw, max_area_km2=max_area_km2, min_area_ha=0.001)
        else:
            parsed = shape(geom_raw)
            if parsed.is_empty or not parsed.is_valid:
                raise AOIValidationError(f"Invalid {gtype} geometry at Feature index {idx}.")
        validated.append(feat)
    return validated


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


def validate_redirect_url(url: str, allowed_hosts: set[str]) -> str:
    """Validate an HTTP redirect target against HTTPS and the host allowlist."""
    return validate_allowlisted_url(url, allowed_hosts)
