"""Radiometric scaling, SCL quality masking, grid alignment, and median compositing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.transform import Affine, from_bounds
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_dilation
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import transform as shapely_transform

SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
DEFAULT_INVALID_SCL = frozenset({0, 1, 3, 8, 9, 10, 11})


@dataclass
class TargetGrid:
    crs: CRS
    transform: Affine
    width: int
    height: int
    resolution_m: float

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        left, top = self.transform.c, self.transform.f
        right = left + self.width * self.transform.a
        bottom = top + self.height * self.transform.e
        return (min(left, right), min(bottom, top), max(left, right), max(bottom, top))


@dataclass
class EpochComposite:
    bands: dict[str, np.ndarray]  # float32 arrays (H, W) with NaN for invalid
    valid_mask: np.ndarray  # bool array (H, W)
    obs_count: np.ndarray  # uint16 array (H, W)
    grid: TargetGrid
    source_scene_ids: list[str]
    scl_summary: dict[str, int]


def build_target_grid(
    aoi_wgs84: Polygon | MultiPolygon,
    target_crs: CRS,
    resolution_m: float = 20.0,
) -> TargetGrid:
    """Create a deterministic north-up projected grid covering the AOI bounds."""
    transformer = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)
    aoi_proj = shapely_transform(transformer.transform, aoi_wgs84)
    minx, miny, maxx, maxy = aoi_proj.bounds
    # Snap outward to exact pixel multiples for reproducible alignment
    left = np.floor(minx / resolution_m) * resolution_m
    bottom = np.floor(miny / resolution_m) * resolution_m
    right = np.ceil(maxx / resolution_m) * resolution_m
    top = np.ceil(maxy / resolution_m) * resolution_m
    width = max(1, int(round((right - left) / resolution_m)))
    height = max(1, int(round((top - bottom) / resolution_m)))
    transform = from_bounds(left, bottom, right, top, width, height)
    return TargetGrid(
        crs=target_crs,
        transform=transform,
        width=width,
        height=height,
        resolution_m=resolution_m,
    )


def scale_reflectance(
    raw: np.ndarray,
    scale: float,
    offset: float,
    nodata: float | None = 0.0,
    valid_min: float = -0.05,
    valid_max: float = 1.5,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert raw DN values to surface reflectance using explicit metadata scale & offset."""
    arr = raw.astype(np.float32)
    valid = np.isfinite(arr)
    if nodata is not None:
        valid &= arr != float(nodata)
    refl = arr * np.float32(scale) + np.float32(offset)
    valid &= (refl >= valid_min) & (refl <= valid_max)
    refl = np.where(valid, refl, np.nan).astype(np.float32)
    return refl, valid


def build_scl_valid_mask(
    scl: np.ndarray,
    invalid_classes: set[int] | frozenset[int] = DEFAULT_INVALID_SCL,
    dilation_pixels: int = 1,
) -> np.ndarray:
    """Return boolean valid mask from Sentinel-2 SCL with optional cloud-edge dilation."""
    invalid = np.isin(scl, list(invalid_classes))
    if dilation_pixels > 0 and np.any(invalid):
        struct = np.ones((2 * dilation_pixels + 1, 2 * dilation_pixels + 1), dtype=bool)
        invalid = binary_dilation(invalid, structure=struct)
    return ~invalid


def reproject_to_grid(
    src_data: np.ndarray,
    src_transform: Affine,
    src_crs: CRS,
    target: TargetGrid,
    resampling: Resampling,
    src_nodata: float | int | None = None,
    dst_nodata: float | int | None = np.nan,
) -> np.ndarray:
    """Reproject a 2D raster array onto TargetGrid with explicit resampling method."""
    dtype = np.float32 if resampling != Resampling.nearest else src_data.dtype
    if dtype == np.float32 and dst_nodata is None:
        dst_nodata = np.nan
    dst = np.full((target.height, target.width), dst_nodata if dst_nodata is not None else 0, dtype=dtype)
    reproject(
        source=src_data,
        destination=dst,
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=target.transform,
        dst_crs=target.crs,
        src_nodata=src_nodata,
        dst_nodata=dst_nodata,
        resampling=resampling,
    )
    return dst


def verify_grid_alignment(grid_a: TargetGrid, grid_b: TargetGrid, tol: float = 1e-6) -> None:
    """Verify two grids share exact CRS, shape, geotransform, and resolution."""
    if grid_a.crs != grid_b.crs:
        raise ValueError(f"CRS mismatch: {grid_a.crs} vs {grid_b.crs}")
    if grid_a.width != grid_b.width or grid_a.height != grid_b.height:
        raise ValueError(
            f"Grid dimension mismatch: ({grid_a.width},{grid_a.height}) vs "
            f"({grid_b.width},{grid_b.height})"
        )
    ta, tb = tuple(grid_a.transform)[:6], tuple(grid_b.transform)[:6]
    if any(abs(a - b) > tol for a, b in zip(ta, tb, strict=True)):
        raise ValueError(f"Geotransform mismatch: {ta} vs {tb}")


def build_epoch_composite(
    scene_assets_list: list[tuple[str, dict[str, dict[str, Any]]]],
    target: TargetGrid,
    invalid_scl_classes: set[int] | frozenset[int] = DEFAULT_INVALID_SCL,
    cloud_dilation_pixels: int = 1,
    valid_min: float = -0.05,
    valid_max: float = 1.5,
) -> EpochComposite:
    """Load local GeoTIFF band files, mask clouds/nodata, align, and median-composite."""
    if not scene_assets_list:
        raise ValueError("Cannot build epoch composite from zero scenes.")

    band_stacks: dict[str, list[np.ndarray]] = {b: [] for b in SPECTRAL_BANDS}
    valid_stack: list[np.ndarray] = []
    scene_ids: list[str] = []
    scl_counts: dict[str, int] = {}

    for scene_id, assets in scene_assets_list:
        scene_ids.append(scene_id)
        # Load SCL with nearest-neighbor resampling
        scl_meta = assets["SCL"]
        with rasterio.open(scl_meta["resolved_path"]) as src:
            scl_raw = src.read(1)
            scl_grid = reproject_to_grid(
                scl_raw,
                src.transform,
                src.crs,
                target,
                resampling=Resampling.nearest,
                src_nodata=0,
                dst_nodata=0,
            )
        unique_vals, counts = np.unique(scl_grid, return_counts=True)
        for u, c in zip(unique_vals.tolist(), counts.tolist(), strict=True):
            key = str(int(u))
            scl_counts[key] = scl_counts.get(key, 0) + int(c)

        scene_valid = build_scl_valid_mask(
            scl_grid,
            invalid_classes=invalid_scl_classes,
            dilation_pixels=cloud_dilation_pixels,
        )

        scene_bands: dict[str, np.ndarray] = {}
        for band in SPECTRAL_BANDS:
            meta = assets[band]
            scale = float(meta.get("scale", 1.0))
            offset = float(meta.get("offset", 0.0))
            nodata = meta.get("nodata", 0.0)
            with rasterio.open(meta["resolved_path"]) as src:
                raw = src.read(1)
                refl, band_valid = scale_reflectance(
                    raw, scale=scale, offset=offset, nodata=nodata,
                    valid_min=valid_min, valid_max=valid_max,
                )
                refl_reproj = reproject_to_grid(
                    refl,
                    src.transform,
                    src.crs,
                    target,
                    resampling=Resampling.bilinear,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                )
                valid_reproj = reproject_to_grid(
                    band_valid.astype(np.uint8),
                    src.transform,
                    src.crs,
                    target,
                    resampling=Resampling.nearest,
                    src_nodata=0,
                    dst_nodata=0,
                ).astype(bool)
            scene_valid &= valid_reproj & np.isfinite(refl_reproj)
            scene_bands[band] = refl_reproj

        for band in SPECTRAL_BANDS:
            band_stacks[band].append(np.where(scene_valid, scene_bands[band], np.nan))
        valid_stack.append(scene_valid)

    valid_arr = np.stack(valid_stack, axis=0)
    obs_count = np.sum(valid_arr, axis=0).astype(np.uint16)
    epoch_valid = obs_count > 0

    bands_out: dict[str, np.ndarray] = {}
    for band in SPECTRAL_BANDS:
        stacked = np.stack(band_stacks[band], axis=0)
        med = np.full((target.height, target.width), np.nan, dtype=np.float32)
        if np.any(epoch_valid):
            med[epoch_valid] = np.nanmedian(stacked[:, epoch_valid], axis=0).astype(np.float32)
        bands_out[band] = med

    return EpochComposite(
        bands=bands_out,
        valid_mask=epoch_valid,
        obs_count=obs_count,
        grid=target,
        source_scene_ids=scene_ids,
        scl_summary=scl_counts,
    )
