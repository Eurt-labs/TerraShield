"""Render RGBA PNG previews for RGB, false-color, spectral indices, quality masks, and bounds."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from pyproj import Transformer


def _stretch(arr: np.ndarray, vmin: float, vmax: float) -> np.ndarray:
    scaled = (arr - vmin) / max(vmax - vmin, 1e-6)
    return np.clip(scaled, 0.0, 1.0)


def render_rgb_png(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    valid_mask: np.ndarray,
    output_path: Path,
    vmin: float = 0.02,
    vmax: float = 0.30,
    gamma: float = 0.90,
) -> Path:
    """Render natural/false-color reflectance bands to RGBA PNG with transparent nodata."""
    h, w = red.shape
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[..., 0] = _stretch(np.nan_to_num(red, nan=0.0), vmin, vmax)
    rgb[..., 1] = _stretch(np.nan_to_num(green, nan=0.0), vmin, vmax)
    rgb[..., 2] = _stretch(np.nan_to_num(blue, nan=0.0), vmin, vmax)
    rgb = np.power(np.clip(rgb, 0.0, 1.0), gamma)
    alpha = np.where(valid_mask, 255, 0).astype(np.uint8)
    rgba = np.dstack([(rgb * 255.0).astype(np.uint8), alpha])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(output_path)
    return output_path


def render_scalar_png(
    arr: np.ndarray,
    valid_mask: np.ndarray,
    output_path: Path,
    vmin: float = -0.2,
    vmax: float = 0.85,
    mode: str = "ndvi",
) -> Path:
    """Render scalar index (ndvi, delta, bsi, nbr, mndwi) with readable accessible palette."""
    h, w = arr.shape
    val = np.nan_to_num(arr, nan=0.0)
    t = _stretch(val, vmin, vmax)
    rgb = np.zeros((h, w, 3), dtype=np.float32)

    if mode == "delta":
        # Diverging amber-red (loss) -> neutral cream -> deep teal (gain)
        neg = t < 0.5
        f_neg = t * 2.0
        f_pos = (t - 0.5) * 2.0
        rgb[..., 0] = np.where(neg, 0.80 + 0.15 * f_neg, 0.95 - 0.88 * f_pos)
        rgb[..., 1] = np.where(neg, 0.25 + 0.70 * f_neg, 0.95 - 0.45 * f_pos)
        rgb[..., 2] = np.where(neg, 0.12 + 0.80 * f_neg, 0.92 - 0.50 * f_pos)
    elif mode == "bsi":
        # Muted teal-green (vegetated) -> neutral sand -> dark terracotta (bare soil)
        rgb[..., 0] = 0.16 + 0.70 * t
        rgb[..., 1] = 0.48 - 0.12 * t
        rgb[..., 2] = 0.44 - 0.30 * t
    elif mode == "mndwi":
        # Dry neutral tan -> sky blue -> deep water navy
        rgb[..., 0] = 0.78 - 0.68 * t
        rgb[..., 1] = 0.74 - 0.26 * t
        rgb[..., 2] = 0.62 + 0.30 * t
    else:
        # ndvi / nbr: bare/earth tan -> muted sage -> forest green
        rgb[..., 0] = 0.78 - 0.68 * t
        rgb[..., 1] = 0.68 - 0.15 * (1.0 - t)
        rgb[..., 2] = 0.52 - 0.28 * t

    alpha = np.where(valid_mask & np.isfinite(arr), 255, 0).astype(np.uint8)
    rgba = np.dstack([(np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8), alpha])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(output_path)
    return output_path


def render_mask_png(
    mask: np.ndarray,
    output_path: Path,
    color_rgba: tuple[int, int, int, int] = (205, 122, 59, 210),
) -> Path:
    """Render binary candidate mask as translucent overlay PNG."""
    h, w = mask.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    m = np.asarray(mask, dtype=bool)
    rgba[m] = color_rgba
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(output_path)
    return output_path


def render_quality_png(
    valid_mask: np.ndarray,
    scl: np.ndarray | None,
    output_path: Path,
) -> Path:
    """Render pixel quality mask: transparent=valid, amber=shadow, gray=cloud/cirrus, dark=nodata."""
    vm = np.asarray(valid_mask, dtype=bool)
    h, w = vm.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    if scl is not None:
        s = np.asarray(scl)
        shadow = (~vm) & (s == 3)
        cloud = (~vm) & np.isin(s, [8, 9, 10, 11])
        other_invalid = (~vm) & ~shadow & ~cloud
        rgba[shadow] = (180, 110, 40, 210)
        rgba[cloud] = (210, 218, 222, 230)
        rgba[other_invalid] = (60, 68, 72, 215)
    else:
        rgba[~vm] = (110, 118, 122, 200)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(output_path)
    return output_path


def compute_image_overlay_bounds_wgs84(grid: Any) -> list[list[float]]:
    """Return MapLibre GL JS image-source corner coordinates [[w,n],[e,n],[e,s],[w,s]]."""
    left, bottom, right, top = grid.bounds
    tx = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
    nw = tx.transform(left, top)
    ne = tx.transform(right, top)
    se = tx.transform(right, bottom)
    sw = tx.transform(left, bottom)
    return [
        [round(float(nw[0]), 7), round(float(nw[1]), 7)],
        [round(float(ne[0]), 7), round(float(ne[1]), 7)],
        [round(float(se[0]), 7), round(float(se[1]), 7)],
        [round(float(sw[0]), 7), round(float(sw[1]), 7)],
    ]
