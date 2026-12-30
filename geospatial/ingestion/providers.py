"""Satellite data provider abstraction: LocalManifestProvider & EarthSearchSTACProvider."""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pystac_client import Client
from shapely.geometry import shape

from geospatial.ingestion.validation import validate_allowlisted_url, validate_aoi_geojson

CANONICAL_BAND_MAP: dict[str, tuple[str, int]] = {
    # canonical_name -> (earth_search_asset_key, native_resolution_m)
    "B02": ("blue", 10),
    "B03": ("green", 10),
    "B04": ("red", 10),
    "B08": ("nir", 10),
    "B11": ("swir16", 20),
    "B12": ("swir22", 20),
    "SCL": ("scl", 20),
}


def extract_band_scaling(asset_dict: dict[str, Any]) -> tuple[float, float, float | None]:
    """Read scale, offset, and nodata from STAC raster:bands metadata.

    Never blindly assume DN / 10000: Collection 1 / Sentinel-2 baseline 05.xx
    uses scale=0.0001 and offset=-0.1.
    """
    rb_list = asset_dict.get("raster:bands") or []
    if rb_list and isinstance(rb_list[0], dict):
        rb = rb_list[0]
        scale = float(rb.get("scale", 1.0))
        offset = float(rb.get("offset", 0.0))
        nodata = rb.get("nodata")
        return scale, offset, float(nodata) if nodata is not None else None
    return 1.0, 0.0, None


class SatelliteProvider(ABC):
    """Abstract interface for satellite scene discovery and asset resolution."""

    @abstractmethod
    def search(
        self,
        aoi_geojson: dict[str, Any],
        start: date,
        end: date,
        max_cloud_percent: float = 20.0,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search scenes intersecting AOI and date window."""

    @abstractmethod
    def resolve_assets(
        self, scene_id: str, required_bands: list[str]
    ) -> dict[str, dict[str, Any]]:
        """Resolve authorized local paths or allowlisted asset handles by canonical band."""


class LocalManifestProvider(SatelliteProvider):
    """Offline demo provider backed by a local manifest.json and clipped GeoTIFF files.

    Never synthesizes fake satellite observations: returns only scenes explicitly
    registered in the manifest whose AOI intersects the requested geometry and window.
    """

    def __init__(self, manifest_path: Path) -> None:
        self.manifest_path = Path(manifest_path).resolve()
        self.base_dir = self.manifest_path.parent
        self._manifest: dict[str, Any] = {}
        self._scenes_by_id: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        if not self.manifest_path.exists():
            self._manifest = {"sites": [], "scenes": []}
            self._scenes_by_id = {}
            return
        with self.manifest_path.open("r", encoding="utf-8") as fh:
            self._manifest = json.load(fh)
        self._scenes_by_id = {
            s["item_id"]: s for s in self._manifest.get("scenes", []) if "item_id" in s
        }

    @property
    def sites(self) -> list[dict[str, Any]]:
        return list(self._manifest.get("sites", []))

    def get_site(self, site_id: str) -> dict[str, Any] | None:
        for site in self._manifest.get("sites", []):
            if site.get("site_id") == site_id:
                return site
        return None

    def get_scene(self, scene_id: str) -> dict[str, Any] | None:
        return self._scenes_by_id.get(scene_id)

    def search(
        self,
        aoi_geojson: dict[str, Any],
        start: date,
        end: date,
        max_cloud_percent: float = 20.0,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        aoi_geom, _, _ = validate_aoi_geojson(aoi_geojson, max_area_km2=500.0, min_area_ha=0.01)
        matches: list[dict[str, Any]] = []
        for scene in self._manifest.get("scenes", []):
            acq_raw = scene.get("acquired_at", "")
            if not acq_raw:
                continue
            acq_dt = datetime.fromisoformat(acq_raw.replace("Z", "+00:00"))
            acq_date = acq_dt.date()
            if not (start <= acq_date <= end):
                continue
            cloud = scene.get("cloud_cover_percent")
            if cloud is not None and float(cloud) > max_cloud_percent:
                continue
            scene_geom_dict = scene.get("geometry")
            if scene_geom_dict:
                scene_geom = shape(scene_geom_dict)
                if not aoi_geom.intersects(scene_geom):
                    continue
            matches.append(dict(scene, cache_state="cached_local"))
        matches.sort(key=lambda s: (s.get("cloud_cover_percent") or 0.0, s.get("acquired_at", "")))
        return matches[:limit]

    def resolve_assets(
        self, scene_id: str, required_bands: list[str]
    ) -> dict[str, dict[str, Any]]:
        scene = self._scenes_by_id.get(scene_id)
        if not scene:
            raise KeyError(f"Scene not found in local manifest: {scene_id}")
        assets = scene.get("assets", {})
        resolved: dict[str, dict[str, Any]] = {}
        for band in required_bands:
            if band not in assets:
                raise KeyError(f"Required band {band} missing for local scene {scene_id}")
            meta = dict(assets[band])
            rel_path = meta.get("local_path")
            if not rel_path:
                raise ValueError(f"No local_path registered for {scene_id}:{band}")
            abs_path = (self.base_dir / rel_path).resolve()
            # Prevent path traversal outside demo manifest directory
            if self.base_dir not in abs_path.parents and abs_path != self.base_dir:
                raise ValueError(f"Unsafe local asset path rejected: {rel_path}")
            if not abs_path.exists():
                raise FileNotFoundError(f"Cached local asset missing on disk: {abs_path}")
            meta["resolved_path"] = str(abs_path)
            resolved[band] = meta
        return resolved


class EarthSearchSTACProvider(SatelliteProvider):
    """Live STAC discovery adapter for Element 84 Earth Search Sentinel-2 L2A COGs."""

    def __init__(
        self,
        endpoint: str = "https://earth-search.aws.element84.com/v1",
        collection: str = "sentinel-2-l2a",
        allowed_hosts: set[str] | None = None,
        timeout_s: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        self.allowed_hosts = allowed_hosts or {
            "earth-search.aws.element84.com",
            "sentinel-cogs.s3.us-west-2.amazonaws.com",
        }
        self.endpoint = validate_allowlisted_url(endpoint, self.allowed_hosts)
        self.collection = collection
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self._items_cache: dict[str, dict[str, Any]] = {}

    def search(
        self,
        aoi_geojson: dict[str, Any],
        start: date,
        end: date,
        max_cloud_percent: float = 20.0,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        _, _, bbox = validate_aoi_geojson(aoi_geojson, max_area_km2=500.0)
        date_range = f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z"

        last_err: Exception | None = None
        items = []
        for attempt in range(self.max_retries + 1):
            try:
                catalog = Client.open(self.endpoint)
                search = catalog.search(
                    collections=[self.collection],
                    bbox=bbox,
                    datetime=date_range,
                    query={"eo:cloud_cover": {"lt": max_cloud_percent}},
                    max_items=limit,
                )
                items = list(search.items())
                last_err = None
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2**attempt))

        if last_err is not None:
            raise RuntimeError(f"STAC search failed after retries: {last_err}") from last_err

        now_iso = datetime.now(UTC).isoformat()
        results: list[dict[str, Any]] = []
        for item in items:
            raw_dict = item.to_dict()
            props = raw_dict.get("properties", {})
            assets_out: dict[str, dict[str, Any]] = {}
            native_res: dict[str, int] = {}
            for band, (asset_key, default_res) in CANONICAL_BAND_MAP.items():
                asset = raw_dict.get("assets", {}).get(asset_key)
                if not asset:
                    continue
                href = asset.get("href", "")
                validate_allowlisted_url(href, self.allowed_hosts)
                scale, offset, nodata = extract_band_scaling(asset)
                assets_out[band] = {
                    "href": href,
                    "asset_key": asset_key,
                    "scale": scale,
                    "offset": offset,
                    "nodata": nodata,
                    "native_resolution_m": default_res,
                    "media_type": asset.get("type", "image/tiff; application=geotiff"),
                }
                native_res[band] = default_res

            desc = {
                "provider": "earth_search_stac",
                "collection": self.collection,
                "item_id": raw_dict["id"],
                "acquired_at": props.get("datetime"),
                "bbox": raw_dict.get("bbox", bbox),
                "geometry": raw_dict.get("geometry"),
                "epsg": props.get("proj:epsg"),
                "cloud_cover_percent": props.get("eo:cloud_cover"),
                "processing_baseline": props.get("s2:processing_baseline"),
                "processing_level": "L2A",
                "native_resolution_m": native_res,
                "assets": assets_out,
                "license": "Copernicus Sentinel Data Terms (open public access)",
                "data_origin": "observed_public",
                "cache_state": "remote_available",
                "retrieved_at": now_iso,
                "notes": [
                    "Read reflectance scale/offset directly from raster:bands metadata.",
                    "Do not persist expiring signed URLs as identity.",
                ],
            }
            self._items_cache[desc["item_id"]] = desc
            results.append(desc)

        results.sort(key=lambda s: (s.get("cloud_cover_percent") or 0.0, s.get("acquired_at", "")))
        return results

    def resolve_assets(
        self, scene_id: str, required_bands: list[str]
    ) -> dict[str, dict[str, Any]]:
        desc = self._items_cache.get(scene_id)
        if not desc:
            raise KeyError(f"Scene {scene_id} must be searched before resolving assets.")
        resolved: dict[str, dict[str, Any]] = {}
        for band in required_bands:
            if band not in desc["assets"]:
                raise KeyError(f"Band {band} unavailable for remote scene {scene_id}")
            resolved[band] = dict(desc["assets"][band])
        return resolved
