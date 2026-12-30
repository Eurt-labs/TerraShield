"""Satellite data provider abstraction: LocalManifestProvider & EarthSearchSTACProvider."""

from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import CRS
from pystac_client import Client
from pystac_client.exceptions import APIError
from pystac_client.stac_api_io import StacApiIO
from rasterio.warp import Resampling
from shapely.geometry import shape

from geospatial.ingestion.cache import DatasetCacheManager, compute_cache_key
from geospatial.ingestion.validation import (
    infer_utm_crs,
    validate_allowlisted_url,
    validate_aoi_geojson,
)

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


@dataclass
class WindowReadResult:
    """Clipped, aligned multi-band AOI raster window returned by fetch_window."""

    scene_id: str
    bands: dict[str, np.ndarray]  # continuous reflectance (float32, NaN=invalid)
    scl: np.ndarray | None  # categorical SCL array (uint8) if requested
    valid_mask: np.ndarray  # boolean validity intersection across read bands
    crs: CRS
    transform: Any  # rasterio.transform.Affine
    width: int
    height: int
    resolution_m: float
    scaling_used: dict[str, dict[str, float | None]]
    data_origin: str


def extract_band_scaling(asset_dict: dict[str, Any]) -> tuple[float, float, float | None]:
    """Read scale, offset, and nodata from STAC raster:bands metadata.

    Never blindly assume DN / 10000: Collection 1 / Sentinel-2 baseline 04.00+
    uses scale=0.0001 and offset=-0.1, whereas older baselines used offset=0.0.
    """
    rb_list = asset_dict.get("raster:bands") or []
    if rb_list and isinstance(rb_list[0], dict):
        rb = rb_list[0]
        scale = float(rb.get("scale", 1.0))
        offset = float(rb.get("offset", 0.0))
        nodata = rb.get("nodata")
        return scale, offset, float(nodata) if nodata is not None else None
    return 1.0, 0.0, None


def _is_retryable_stac_error(exc: Exception) -> bool:
    """Retry timeouts, 429 throttling, and 5xx errors; never retry hard 4xx client errors."""
    if isinstance(exc, APIError):
        status_code = getattr(exc, "status_code", None)
        if status_code is not None and 400 <= int(status_code) < 500 and int(status_code) != 429:
            return False
    msg = str(exc).lower()
    if "not allowed by policy" in msg or "403" in msg or "404" in msg or "401" in msg:
        return False
    return True


def _read_clipped_band_to_grid(
    src_path_or_url: str,
    target_grid: Any,
    *,
    scale: float,
    offset: float,
    nodata: float | None,
    is_categorical: bool,
    valid_min: float = -0.05,
    valid_max: float = 1.5,
) -> tuple[np.ndarray, np.ndarray, dict[str, float | None]]:
    """Window-read a band from a local GeoTIFF or HTTPS COG and reproject onto target_grid."""
    from rasterio.windows import Window
    from rasterio.windows import from_bounds as window_from_bounds

    from geospatial.preprocess.alignment import (
        read_band_scaling_from_dataset,
        reproject_to_grid,
        scale_reflectance,
    )

    is_remote = src_path_or_url.startswith("https://")
    open_target = f"/vsicurl/{src_path_or_url}" if is_remote else src_path_or_url
    env_opts: dict[str, Any] = {}
    if is_remote:
        env_opts = {
            "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
            "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.tiff",
            "GDAL_HTTP_TIMEOUT": "20",
            "GDAL_HTTP_MAX_RETRY": "2",
        }

    with rasterio.Env(**env_opts), rasterio.open(open_target) as src:
        # Compute minimal read window covering target_grid bounds (with 2-pixel padding)
        from pyproj import Transformer

        t_left, t_bottom, t_right, t_top = target_grid.bounds
        if src.crs != target_grid.crs:
            tx = Transformer.from_crs(target_grid.crs, src.crs, always_xy=True)
            xs, ys = tx.transform(
                [t_left, t_right, t_right, t_left],
                [t_bottom, t_bottom, t_top, t_top],
            )
            s_left, s_bottom, s_right, s_top = min(xs), min(ys), max(xs), max(ys)
        else:
            s_left, s_bottom, s_right, s_top = t_left, t_bottom, t_right, t_top

        full_win = Window(0, 0, src.width, src.height)
        raw_win = window_from_bounds(s_left, s_bottom, s_right, s_top, transform=src.transform)
        padded = Window(
            raw_win.col_off - 2,
            raw_win.row_off - 2,
            raw_win.width + 4,
            raw_win.height + 4,
        )
        try:
            win = padded.intersection(full_win).round_offsets().round_lengths()
        except rasterio.errors.WindowError:
            win = None

        if win is None or win.width <= 0 or win.height <= 0:
            if is_categorical:
                empty_cat = np.zeros((target_grid.height, target_grid.width), dtype=np.uint8)
                return empty_cat, np.zeros_like(empty_cat, dtype=bool), {
                    "scale": 1.0, "offset": 0.0, "nodata": nodata
                }
            empty_f = np.full((target_grid.height, target_grid.width), np.nan, dtype=np.float32)
            return empty_f, np.zeros_like(empty_f, dtype=bool), {
                "scale": scale, "offset": offset, "nodata": nodata
            }

        arr = src.read(1, window=win)
        win_transform = src.window_transform(win)

        if is_categorical:
            cat_grid = reproject_to_grid(
                arr.astype(np.uint8),
                win_transform,
                src.crs,
                target_grid,
                resampling=Resampling.nearest,
                src_nodata=int(nodata) if nodata is not None else 0,
                dst_nodata=0,
            )
            return cat_grid.astype(np.uint8), (cat_grid != 0), {
                "scale": 1.0,
                "offset": 0.0,
                "nodata": nodata if nodata is not None else 0.0,
            }

        eff_scale, eff_offset, eff_nodata = read_band_scaling_from_dataset(
            src, {"scale": scale, "offset": offset, "nodata": nodata}
        )
        refl, valid = scale_reflectance(
            arr,
            scale=eff_scale,
            offset=eff_offset,
            nodata=eff_nodata,
            valid_min=valid_min,
            valid_max=valid_max,
        )
        refl_reproj = reproject_to_grid(
            refl,
            win_transform,
            src.crs,
            target_grid,
            resampling=Resampling.bilinear,
            src_nodata=np.nan,
            dst_nodata=np.nan,
        )
        valid_reproj = reproject_to_grid(
            valid.astype(np.uint8),
            win_transform,
            src.crs,
            target_grid,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        ).astype(bool)
        ok = valid_reproj & np.isfinite(refl_reproj)
        return np.where(ok, refl_reproj, np.nan).astype(np.float32), ok, {
            "scale": eff_scale,
            "offset": eff_offset,
            "nodata": eff_nodata,
        }


class SatelliteProvider(ABC):
    """Abstract interface for satellite scene discovery, asset resolution, and window reads."""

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

    @abstractmethod
    def fetch_window(
        self,
        scene_id: str,
        aoi_geojson: dict[str, Any],
        required_bands: list[str],
        *,
        target_crs: CRS | None = None,
        resolution_m: float = 20.0,
    ) -> WindowReadResult:
        """Read and align a clipped AOI window for the requested bands."""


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

    def fetch_window(
        self,
        scene_id: str,
        aoi_geojson: dict[str, Any],
        required_bands: list[str],
        *,
        target_crs: CRS | None = None,
        resolution_m: float = 20.0,
    ) -> WindowReadResult:
        from geospatial.preprocess.alignment import build_target_grid

        scene = self.get_scene(scene_id)
        if not scene:
            raise KeyError(f"Scene not found in local manifest: {scene_id}")
        aoi_geom, _, _ = validate_aoi_geojson(aoi_geojson, max_area_km2=500.0, min_area_ha=0.01)
        crs = target_crs or (
            CRS.from_epsg(int(scene["epsg"])) if scene.get("epsg") else infer_utm_crs(aoi_geom)
        )
        grid = build_target_grid(aoi_geom, target_crs=crs, resolution_m=resolution_m)
        assets = self.resolve_assets(scene_id, required_bands)

        bands_out: dict[str, np.ndarray] = {}
        scl_out: np.ndarray | None = None
        valid_mask = np.ones((grid.height, grid.width), dtype=bool)
        scaling_used: dict[str, dict[str, float | None]] = {}

        for band in required_bands:
            meta = assets[band]
            arr, ok, used = _read_clipped_band_to_grid(
                meta["resolved_path"],
                grid,
                scale=float(meta.get("scale", 1.0)),
                offset=float(meta.get("offset", 0.0)),
                nodata=meta.get("nodata"),
                is_categorical=(band.upper() == "SCL"),
            )
            scaling_used[band] = used
            if band.upper() == "SCL":
                scl_out = arr
            else:
                bands_out[band] = arr
                valid_mask &= ok

        return WindowReadResult(
            scene_id=scene_id,
            bands=bands_out,
            scl=scl_out,
            valid_mask=valid_mask,
            crs=grid.crs,
            transform=grid.transform,
            width=grid.width,
            height=grid.height,
            resolution_m=resolution_m,
            scaling_used=scaling_used,
            data_origin=str(scene.get("data_origin", "unknown")),
        )


class EarthSearchSTACProvider(SatelliteProvider):
    """Live STAC discovery and bounded COG window-read adapter for Element 84 Earth Search."""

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

    def _open_and_search(self, bbox: list[float], date_range: str, max_cloud: float, limit: int):
        catalog = Client.open(self.endpoint, stac_io=StacApiIO(timeout=self.timeout_s, max_retries=0))
        search = catalog.search(
            collections=[self.collection],
            bbox=bbox,
            datetime=date_range,
            query={"eo:cloud_cover": {"lt": max_cloud}},
            max_items=limit,
        )
        # Collect page-by-page safely without exceeding limit
        items = []
        for item in search.items():
            items.append(item)
            if len(items) >= limit:
                break
        return items

    def search(
        self,
        aoi_geojson: dict[str, Any],
        start: date,
        end: date,
        max_cloud_percent: float = 20.0,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        aoi, _, bbox = validate_aoi_geojson(aoi_geojson, max_area_km2=500.0)
        date_range = f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z"

        last_err: Exception | None = None
        items = []
        for attempt in range(self.max_retries + 1):
            try:
                items = self._open_and_search(bbox, date_range, max_cloud_percent, limit)
                last_err = None
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if not _is_retryable_stac_error(exc) or attempt >= self.max_retries:
                    break
                time.sleep(0.5 * (2**attempt))

        if last_err is not None:
            raise RuntimeError(f"STAC search failed: {last_err}") from last_err

        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        by_acquisition: dict[tuple[str, str], dict[str, Any]] = {}
        for item in items:
            raw_dict = item.to_dict()
            props = raw_dict.get("properties", {})
            geometry = raw_dict.get("geometry")
            if not geometry or shape(geometry).intersection(aoi).area <= 0:
                continue
            assets_out: dict[str, dict[str, Any]] = {}
            native_res: dict[str, int] = {}
            for band, (asset_key, default_res) in CANONICAL_BAND_MAP.items():
                asset = raw_dict.get("assets", {}).get(asset_key)
                if not asset:
                    continue
                href = asset.get("href", "")
                validate_allowlisted_url(href, self.allowed_hosts)
                scale, offset, nodata = extract_band_scaling(asset)
                # The legacy Earth Search COGs can already include the BOA correction
                # even when raster:bands retains the original product offset.
                corrected = props.get("earthsearch:boa_offset_applied") is True and band != "SCL"
                assets_out[band] = {
                    "href": href,
                    "asset_key": asset_key,
                    "scale": scale,
                    "offset": 0.0 if corrected else offset,
                    "catalog_offset": offset,
                    "boa_offset_applied": corrected,
                    "nodata": nodata,
                    "native_resolution_m": default_res,
                    "media_type": asset.get("type", "image/tiff; application=geotiff"),
                }
                native_res[band] = default_res
            if assets_out.keys() != CANONICAL_BAND_MAP.keys():
                continue

            desc = {
                "provider": "earth_search_stac",
                "collection": self.collection,
                "item_id": raw_dict["id"],
                "acquired_at": props.get("datetime"),
                "bbox": raw_dict.get("bbox", bbox),
                "geometry": geometry,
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
            tile = props.get("grid:code")
            datatake = props.get("s2:datatake_id")
            key = (tile, datatake.rsplit("_N", 1)[0]) if tile and datatake else ("item", desc["item_id"])
            previous = by_acquisition.get(key)
            if previous is None or str(desc["processing_baseline"] or "") > str(previous["processing_baseline"] or ""):
                by_acquisition[key] = desc

        results = list(by_acquisition.values())
        results.sort(key=lambda s: (s.get("cloud_cover_percent") or 0.0, s.get("acquired_at", "")))
        self._items_cache.update((scene["item_id"], scene) for scene in results)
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
            meta = dict(desc["assets"][band])
            validate_allowlisted_url(meta["href"], self.allowed_hosts)
            resolved[band] = meta
        return resolved

    def fetch_window(
        self,
        scene_id: str,
        aoi_geojson: dict[str, Any],
        required_bands: list[str],
        *,
        target_crs: CRS | None = None,
        resolution_m: float = 20.0,
        cancelled: Callable[[], bool] | None = None,
    ) -> WindowReadResult:
        from geospatial.preprocess.alignment import build_target_grid

        desc = self._items_cache.get(scene_id)
        if not desc:
            raise KeyError(f"Scene {scene_id} must be searched before calling fetch_window.")
        aoi_geom, _, _ = validate_aoi_geojson(aoi_geojson, max_area_km2=250.0)
        crs = target_crs or (
            CRS.from_epsg(int(desc["epsg"])) if desc.get("epsg") else infer_utm_crs(aoi_geom)
        )
        grid = build_target_grid(aoi_geom, target_crs=crs, resolution_m=resolution_m)
        assets = self.resolve_assets(scene_id, required_bands)

        bands_out: dict[str, np.ndarray] = {}
        scl_out: np.ndarray | None = None
        valid_mask = np.ones((grid.height, grid.width), dtype=bool)
        scaling_used: dict[str, dict[str, float | None]] = {}

        for band in required_bands:
            if cancelled and cancelled():
                raise InterruptedError("Satellite read cancelled.")
            meta = assets[band]
            arr, ok, used = _read_clipped_band_to_grid(
                meta["href"],
                grid,
                scale=float(meta.get("scale", 1.0)),
                offset=float(meta.get("offset", 0.0)),
                nodata=meta.get("nodata"),
                is_categorical=(band.upper() == "SCL"),
            )
            scaling_used[band] = used
            if band.upper() == "SCL":
                scl_out = arr
            else:
                bands_out[band] = arr
                valid_mask &= ok

        return WindowReadResult(
            scene_id=scene_id,
            bands=bands_out,
            scl=scl_out,
            valid_mask=valid_mask,
            crs=grid.crs,
            transform=grid.transform,
            width=grid.width,
            height=grid.height,
            resolution_m=resolution_m,
            scaling_used=scaling_used,
            data_origin="observed_public",
        )

    def cache_clipped_scene(
        self,
        scene_id: str,
        aoi_geojson: dict[str, Any],
        required_bands: list[str],
        cache_manager: DatasetCacheManager,
        *,
        target_crs: CRS | None = None,
        resolution_m: float = 20.0,
        pipeline_version: str = "baseline-v1",
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Clip remote Sentinel-2 L2A bands to AOI and store checksummed GeoTIFFs in local cache."""
        from geospatial.preprocess.alignment import write_geotiff_cog

        desc = self._items_cache.get(scene_id)
        if not desc:
            raise KeyError(f"Scene {scene_id} must be searched before caching.")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", scene_id):
            raise ValueError("Invalid Sentinel-2 scene identifier.")
        if any(desc["assets"][band].get("boa_offset_applied") for band in required_bands):
            pipeline_version += "-boa-precorrected"
        cache_key = compute_cache_key(
            item_id=scene_id,
            aoi_geojson=aoi_geojson,
            bands=required_bands,
            resolution_m=resolution_m,
            pipeline_version=pipeline_version,
        )
        ok, _ = cache_manager.verify_entry(cache_key)
        if ok:
            cached_meta = cache_manager.load_entry(cache_key)
            if cached_meta is not None:
                return cached_meta

        win_res = self.fetch_window(
            scene_id,
            aoi_geojson,
            required_bands,
            target_crs=target_crs,
            resolution_m=resolution_m,
            cancelled=cancelled,
        )
        entry_dir = cache_manager.entry_dir(cache_key)
        entry_dir.mkdir(parents=True, exist_ok=True)
        saved_bands: dict[str, dict[str, Any]] = {}

        for band in required_bands:
            out_path = entry_dir / f"{scene_id}_{band}.tif"
            if band.upper() == "SCL" and win_res.scl is not None:
                write_geotiff_cog(
                    out_path,
                    win_res.scl,
                    crs=win_res.crs,
                    transform=win_res.transform,
                    nodata=0,
                    tags={"scene_id": scene_id, "band": "SCL", "data_origin": "observed_public"},
                )
                saved_bands["SCL"] = {
                    "resolved_path": str(out_path),
                    "scale": 1.0,
                    "offset": 0.0,
                    "nodata": 0,
                    "native_resolution_m": 20,
                }
            elif band in win_res.bands:
                # Save aligned floating-point reflectance directly (scale=1.0, offset=0.0)
                write_geotiff_cog(
                    out_path,
                    win_res.bands[band].astype(np.float32),
                    crs=win_res.crs,
                    transform=win_res.transform,
                    nodata=np.nan,
                    tags={
                        "scene_id": scene_id,
                        "band": band,
                        "data_origin": "observed_public",
                        "units": "surface_reflectance",
                        "source_scale": str(win_res.scaling_used[band]["scale"]),
                        "source_offset": str(win_res.scaling_used[band]["offset"]),
                    },
                )
                saved_bands[band] = {
                    "resolved_path": str(out_path),
                    "scale": 1.0,
                    "offset": 0.0,
                    "nodata": None,
                    "native_resolution_m": desc.get("native_resolution_m", {}).get(band, 20),
                }

        return cache_manager.write_entry_metadata(
            cache_key,
            scene_descriptor=desc,
            band_files=saved_bands,
            aoi_geojson=aoi_geojson,
            resolution_m=resolution_m,
            pipeline_version=pipeline_version,
        )
