"""Radiometric scaling, SCL quality masking, windowed grid alignment, COG export, and compositing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.transform import Affine, from_bounds
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window
from rasterio.windows import from_bounds as window_from_bounds
from scipy.ndimage import binary_dilation
from shapely.geometry import MultiPolygon, Polygon

from geospatial.ingestion.validation import transform_geometry_crs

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
    if target_crs.is_geographic:
        raise ValueError("Target grid CRS must be projected (metres), not geographic (degrees).")
    if resolution_m <= 0:
        raise ValueError("resolution_m must be strictly positive.")
    transformer = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)
    aoi_proj = transform_geometry_crs(aoi_wgs84, transformer)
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


def check_radiometric_compatibility(scenes: list[dict[str, Any]]) -> list[str]:
    """Reject mixing L1C (TOA) with L2A (SR) scenes; warn on baseline differences."""
    warnings: list[str] = []
    levels = {
        str(s.get("processing_level", "")).upper().strip()
        for s in scenes
        if s.get("processing_level")
    }
    has_l1c = any("L1C" in lv for lv in levels)
    has_l2a = any("L2A" in lv for lv in levels)
    if has_l1c and has_l2a:
        raise ValueError(
            f"Refusing to mix L1C top-of-atmosphere with L2A surface reflectance scenes: {sorted(levels)}"
        )
    baselines = {
        str(s.get("processing_baseline")).strip()
        for s in scenes
        if s.get("processing_baseline") is not None
    }
    if len(baselines) > 1:
        warnings.append(
            f"Mixed processing baselines detected ({sorted(baselines)}); verify raster:bands "
            "scale/offset consistency across scenes."
        )
    return warnings


def read_band_scaling_from_dataset(
    src: rasterio.DatasetReader,
    meta: dict[str, Any] | None = None,
) -> tuple[float, float, float | None]:
    """Read scale, offset, and nodata from explicit metadata, falling back to GeoTIFF tags.

    Never blindly divides by 10000.
    """
    m = meta or {}
    if "scale" in m and m["scale"] is not None:
        scale = float(m["scale"])
        offset = float(m.get("offset", 0.0) if m.get("offset") is not None else 0.0)
        nodata = m["nodata"] if "nodata" in m else src.nodata
        return scale, offset, (float(nodata) if nodata is not None else None)

    ds_scale = float(src.scales[0]) if src.scales else 1.0
    ds_offset = float(src.offsets[0]) if src.offsets else 0.0
    ds_nodata = float(src.nodata) if src.nodata is not None else None
    return ds_scale, ds_offset, ds_nodata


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
    if nodata is not None and np.isfinite(nodata):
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
    fill_val = dst_nodata if dst_nodata is not None else 0
    dst = np.full((target.height, target.width), fill_val, dtype=dtype)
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


def _read_source_window(
    src: rasterio.DatasetReader,
    target: TargetGrid,
    pad_pixels: int = 2,
) -> tuple[np.ndarray, Affine] | None:
    """Read only the minimal source window intersecting target grid bounds."""
    t_left, t_bottom, t_right, t_top = target.bounds
    if src.crs != target.crs:
        tx = Transformer.from_crs(target.crs, src.crs, always_xy=True)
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
        raw_win.col_off - pad_pixels,
        raw_win.row_off - pad_pixels,
        raw_win.width + 2 * pad_pixels,
        raw_win.height + 2 * pad_pixels,
    )
    try:
        win = padded.intersection(full_win).round_offsets().round_lengths()
    except rasterio.errors.WindowError:
        return None
    if win.width <= 0 or win.height <= 0:
        return None
    return src.read(1, window=win), src.window_transform(win)


def align_categorical_mask(
    mask_path: Path,
    target: TargetGrid,
    *,
    positive_classes: set[int] | frozenset[int] | None = None,
    nodata: int = 0,
) -> np.ndarray:
    """Align a historical forest/land-cover or label mask using nearest-neighbor resampling."""
    with rasterio.open(mask_path) as src:
        win_data = _read_source_window(src, target)
        if win_data is None:
            return np.zeros((target.height, target.width), dtype=bool)
        arr, win_transform = win_data
        reproj = reproject_to_grid(
            arr,
            win_transform,
            src.crs,
            target,
            resampling=Resampling.nearest,
            src_nodata=src.nodata if src.nodata is not None else nodata,
            dst_nodata=nodata,
        )
    if positive_classes is not None:
        return np.isin(reproj, list(positive_classes)).astype(bool)
    return (reproj > 0).astype(bool)


def build_epoch_composite(
    scene_assets_list: list[tuple[str, dict[str, dict[str, Any]]]],
    target: TargetGrid,
    invalid_scl_classes: set[int] | frozenset[int] = DEFAULT_INVALID_SCL,
    cloud_dilation_pixels: int = 1,
    valid_min: float = -0.05,
    valid_max: float = 1.5,
) -> EpochComposite:
    """Window-read local GeoTIFF band files, mask clouds/nodata, align, and median-composite."""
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
            win_data = _read_source_window(src, target)
            if win_data is None:
                scl_grid = np.zeros((target.height, target.width), dtype=np.uint8)
            else:
                scl_raw, scl_win_transform = win_data
                scl_grid = reproject_to_grid(
                    scl_raw,
                    scl_win_transform,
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
            with rasterio.open(meta["resolved_path"]) as src:
                scale, offset, nodata = read_band_scaling_from_dataset(src, meta)
                win_data = _read_source_window(src, target)
                if win_data is None:
                    refl_reproj = np.full((target.height, target.width), np.nan, dtype=np.float32)
                    valid_reproj = np.zeros((target.height, target.width), dtype=bool)
                else:
                    raw, win_transform = win_data
                    refl, band_valid = scale_reflectance(
                        raw,
                        scale=scale,
                        offset=offset,
                        nodata=nodata,
                        valid_min=valid_min,
                        valid_max=valid_max,
                    )
                    refl_reproj = reproject_to_grid(
                        refl,
                        win_transform,
                        src.crs,
                        target,
                        resampling=Resampling.bilinear,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                    )
                    valid_reproj = reproject_to_grid(
                        band_valid.astype(np.uint8),
                        win_transform,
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


def write_geotiff_cog(
    output_path: Path,
    array: np.ndarray,
    *,
    crs: CRS,
    transform: Affine,
    nodata: float | int | None = np.nan,
    tags: dict[str, str] | None = None,
) -> Path:
    """Write a single-band deflated tiled GeoTIFF (COG-compatible layout for small/medium grids)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    h, w = array.shape
    profile: dict[str, Any] = {
        "driver": "GTiff",
        "height": h,
        "width": w,
        "count": 1,
        "dtype": array.dtype,
        "crs": crs,
        "transform": transform,
        "compress": "deflate",
        "nodata": nodata,
    }
    if h >= 256 and w >= 256:
        profile.update({"tiled": True, "blockxsize": 256, "blockysize": 256})
    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(array, 1)
        if tags:
            dst.update_tags(**tags)
    return output_path


def save_composite_bundle(composite: EpochComposite, output_dir: Path, prefix: str) -> dict[str, Path]:
    """Persist aligned reflectance bands, valid mask, obs_count, and metadata JSON."""
    output_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, Path] = {}
    for band, arr in composite.bands.items():
        saved[band] = write_geotiff_cog(
            output_dir / f"{prefix}_{band}.tif",
            arr.astype(np.float32),
            crs=composite.grid.crs,
            transform=composite.grid.transform,
            nodata=np.nan,
            tags={"band": band, "units": "surface_reflectance"},
        )
    saved["valid_mask"] = write_geotiff_cog(
        output_dir / f"{prefix}_valid_mask.tif",
        composite.valid_mask.astype(np.uint8),
        crs=composite.grid.crs,
        transform=composite.grid.transform,
        nodata=255,
    )
    saved["obs_count"] = write_geotiff_cog(
        output_dir / f"{prefix}_obs_count.tif",
        composite.obs_count.astype(np.uint16),
        crs=composite.grid.crs,
        transform=composite.grid.transform,
        nodata=65535,
    )
    meta_path = output_dir / f"{prefix}_composite_meta.json"
    meta_path.write_text(
        json.dumps(
            {
                "crs": composite.grid.crs.to_string(),
                "width": composite.grid.width,
                "height": composite.grid.height,
                "resolution_m": composite.grid.resolution_m,
                "bounds_projected": list(composite.grid.bounds),
                "source_scene_ids": composite.source_scene_ids,
                "scl_summary": composite.scl_summary,
                "valid_pixel_count": int(np.sum(composite.valid_mask)),
                "total_pixel_count": int(composite.valid_mask.size),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    saved["metadata"] = meta_path
    return saved
