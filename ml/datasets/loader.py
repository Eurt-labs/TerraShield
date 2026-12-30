"""Chip dataset loading, train-only normalization, and synthetic fixture benchmark loaders."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from geospatial.ingestion.providers import LocalManifestProvider
from geospatial.preprocess.alignment import (
    SPECTRAL_BANDS,
    align_categorical_mask,
    build_scl_valid_mask,
    build_target_grid,
)
from ml.splits.spatial import SiteRecord

CANONICAL_BAND_ORDER: tuple[str, ...] = SPECTRAL_BANDS  # ("B02","B03","B04","B08","B11","B12")
PREPROCESSING_CONTRACT = "sentinel2-l2a-6band-scaled-reflectance-20m"


@dataclass
class ChipSample:
    sample_id: str
    site_id: str
    block_key: str
    country: str
    stack: np.ndarray  # float32 (6, H, W) in CANONICAL_BAND_ORDER
    label_mask: np.ndarray  # bool (H, W)
    valid_mask: np.ndarray  # bool (H, W)
    data_origin: str
    pixel_area_m2: float
    acquired_date: str | None = None
    region: str = ""
    hard_negative: bool = False


@dataclass
class BenchmarkPair:
    """Before/after/optional-followup benchmark pair with explicit ground-truth mask."""

    pair_id: str
    task: str  # mine_candidate | forest_disturbance | hard_negative
    data_origin: str
    region: str
    before_window: str
    after_window: str
    before_bands: dict[str, np.ndarray]
    before_valid: np.ndarray
    after_bands: dict[str, np.ndarray]
    after_valid: np.ndarray
    after_scl: np.ndarray | None
    ref_mask: np.ndarray  # bool (H, W) ground-truth mask strictly for evaluation
    pixel_area_m2: float
    prior_forest_mask: np.ndarray | None = None
    followup_bands: dict[str, np.ndarray] | None = None
    followup_valid: np.ndarray | None = None
    ref_persistent_mask: np.ndarray | None = None
    note: str = ""


def stack_bands_array(bands: dict[str, np.ndarray]) -> np.ndarray:
    """Pack a canonical band dict into float32 array (6, H, W)."""
    missing = [b for b in CANONICAL_BAND_ORDER if b not in bands]
    if missing:
        raise KeyError(f"Missing required canonical bands: {missing}")
    return np.stack([np.asarray(bands[b], dtype=np.float32) for b in CANONICAL_BAND_ORDER], axis=0)


def fit_channel_normalization(train_samples: list[ChipSample]) -> dict[str, list[float]]:
    """Fit per-band mean and std strictly on VALID pixels of the TRAINING split only."""
    if not train_samples:
        raise ValueError("Cannot fit normalization on an empty training split.")
    sums = np.zeros(len(CANONICAL_BAND_ORDER), dtype=np.float64)
    sq_sums = np.zeros(len(CANONICAL_BAND_ORDER), dtype=np.float64)
    counts = np.zeros(len(CANONICAL_BAND_ORDER), dtype=np.int64)

    for sample in train_samples:
        if sample.stack.shape[0] != len(CANONICAL_BAND_ORDER):
            raise ValueError(
                f"Expected {len(CANONICAL_BAND_ORDER)} bands, got {sample.stack.shape[0]}"
            )
        vm = np.asarray(sample.valid_mask, dtype=bool)
        for c in range(len(CANONICAL_BAND_ORDER)):
            band = sample.stack[c]
            ok = vm & np.isfinite(band)
            vals = band[ok].astype(np.float64)
            sums[c] += float(np.sum(vals))
            sq_sums[c] += float(np.sum(vals * vals))
            counts[c] += int(vals.size)

    means: list[float] = []
    stds: list[float] = []
    for c in range(len(CANONICAL_BAND_ORDER)):
        if counts[c] == 0:
            means.append(0.0)
            stds.append(1.0)
        else:
            mean = sums[c] / counts[c]
            var = max(0.0, (sq_sums[c] / counts[c]) - mean * mean)
            std = float(np.sqrt(var))
            means.append(round(mean, 6))
            stds.append(round(std if std > 1e-6 else 1.0, 6))
    return {"bands": list(CANONICAL_BAND_ORDER), "mean": means, "std": stds}


def apply_channel_normalization(
    stack: np.ndarray, stats: dict[str, list[float]]
) -> np.ndarray:
    """Apply pre-fitted train-split normalization to a (6, H, W) reflectance tensor."""
    mean = np.asarray(stats["mean"], dtype=np.float32)[:, None, None]
    std = np.asarray(stats["std"], dtype=np.float32)[:, None, None]
    return (np.asarray(stack, dtype=np.float32) - mean) / np.maximum(std, 1e-6)


def load_chip_manifest(manifest_path: Path) -> tuple[list[ChipSample], dict[str, Any]]:
    """Load real or declared chip samples from a JSON manifest referencing .npz arrays.

    Never uses pickle (`allow_pickle=False`). Validates provenance fields.
    """
    mp = Path(manifest_path).resolve()
    raw = json.loads(mp.read_text(encoding="utf-8"))
    for req_key in ("dataset_id", "license", "data_origin", "preprocessing_contract", "samples"):
        if req_key not in raw:
            raise ValueError(f"Chip manifest missing required provenance field: {req_key!r}")
    if raw["preprocessing_contract"] != PREPROCESSING_CONTRACT:
        raise ValueError(
            f"Incompatible preprocessing_contract {raw['preprocessing_contract']!r}; "
            f"expected {PREPROCESSING_CONTRACT!r}."
        )

    samples: list[ChipSample] = []
    base = mp.parent
    for entry in raw["samples"]:
        npz_path = (base / entry["npz_path"]).resolve()
        if base not in npz_path.parents and npz_path != base:
            raise ValueError(f"Unsafe chip path rejected: {entry['npz_path']}")
        with np.load(npz_path, allow_pickle=False) as data:
            stack = data["stack"].astype(np.float32)
            label = data["label_mask"].astype(bool)
            valid = data["valid_mask"].astype(bool)
        if stack.shape[0] != 6:
            raise ValueError(f"Chip {entry['sample_id']} expected 6 bands, got {stack.shape[0]}")
        samples.append(
            ChipSample(
                sample_id=str(entry["sample_id"]),
                site_id=str(entry["site_id"]),
                block_key=str(entry["block_key"]),
                country=str(entry.get("country", "")),
                stack=stack,
                label_mask=label,
                valid_mask=valid,
                data_origin=str(raw["data_origin"]),
                pixel_area_m2=float(entry.get("pixel_area_m2", 400.0)),
                acquired_date=entry.get("acquired_date"),
                region=str(entry.get("region", "")),
                hard_negative=bool(entry.get("hard_negative", False)),
            )
        )
    meta = {k: v for k, v in raw.items() if k != "samples"}
    return samples, meta


def chips_to_site_records(samples: list[ChipSample]) -> list[SiteRecord]:
    """Extract deduplicated SiteRecords for leak-free spatial-block splitting."""
    seen: set[str] = set()
    out: list[SiteRecord] = []
    for s in samples:
        key = f"{s.site_id}:{s.block_key}"
        if key in seen:
            continue
        seen.add(key)
        out.append(SiteRecord(site_id=s.site_id, region=s.region, block_key=s.block_key, country=s.country))
    return out


def load_synthetic_benchmark_pairs(demo_manifest_path: Path) -> list[BenchmarkPair]:
    """Load bundled data/demo/ fixtures with exact synthetic reference masks.

    STRICTLY for offline code-path verification — NEVER report as real-world accuracy.
    """
    from pyproj import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling
    from shapely.geometry import shape

    from geospatial.preprocess.alignment import reproject_to_grid

    def _align_src_ref(
        src_mask: np.ndarray,
        origin_x: float,
        origin_y: float,
        epsg: int,
        target_grid: Any,
    ) -> np.ndarray:
        return reproject_to_grid(
            src_mask.astype(np.uint8),
            from_origin(origin_x, origin_y, 20.0, 20.0),
            CRS.from_epsg(epsg),
            target_grid,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        ).astype(bool)

    prov = LocalManifestProvider(demo_manifest_path)
    req_bands = list(CANONICAL_BAND_ORDER) + ["SCL"]
    pairs: list[BenchmarkPair] = []

    # 1. toy-grid-demo: exact 2x2 bare-soil block [8:10, 8:10] (0.16 ha) in source 20x20 grid
    toy = prov.get_site("toy-grid-demo")
    if toy:
        wb = prov.fetch_window(toy["cached_scene_ids"][0], toy["aoi_geojson"], req_bands)
        wa = prov.fetch_window(toy["cached_scene_ids"][1], toy["aoi_geojson"], req_bands)
        grid = build_target_grid(shape(toy["aoi_geojson"]), target_crs=wb.crs, resolution_m=20.0)
        src_ref = np.zeros((20, 20), dtype=np.uint8)
        src_ref[8:10, 8:10] = 1
        ref = _align_src_ref(src_ref, 650000.0, 2660400.0, 32644, grid)
        bv = wb.valid_mask & build_scl_valid_mask(wb.scl)
        av = wa.valid_mask & build_scl_valid_mask(wa.scl)
        pairs.append(
            BenchmarkPair(
                pair_id="toy-grid-demo",
                task="mine_candidate",
                data_origin="synthetic_demo",
                region=toy["region"],
                before_window=f"{toy['recommended_before']['start']}..{toy['recommended_before']['end']}",
                after_window=f"{toy['recommended_after']['start']}..{toy['recommended_after']['end']}",
                before_bands=wb.bands,
                before_valid=bv,
                after_bands=wa.bands,
                after_valid=av,
                after_scl=wa.scl,
                ref_mask=ref,
                pixel_area_m2=400.0,
                note="Exact 4x400m2=0.16ha block + 2 isolated noisy pixels + SCL=9 cloud corner.",
            )
        )

    # 2. synth-forest-persistence-demo: 3x3 persistent [4:7, 4:7] + 2x2 transient [12:14, 12:14]
    forest = prov.get_site("synth-forest-persistence-demo")
    if forest:
        wb = prov.fetch_window(forest["cached_scene_ids"][0], forest["aoi_geojson"], req_bands)
        w1 = prov.fetch_window(forest["cached_scene_ids"][1], forest["aoi_geojson"], req_bands)
        w2 = prov.fetch_window(forest["cached_scene_ids"][2], forest["aoi_geojson"], req_bands)
        grid = build_target_grid(shape(forest["aoi_geojson"]), target_crs=wb.crs, resolution_m=20.0)
        prior_mask = align_categorical_mask(
            demo_manifest_path.parent / forest["prior_forest_mask_path"], grid
        )
        src_init = np.zeros((20, 20), dtype=np.uint8)
        src_init[4:7, 4:7] = 1
        src_init[12:14, 12:14] = 1
        src_pers = np.zeros((20, 20), dtype=np.uint8)
        src_pers[4:7, 4:7] = 1
        ref_init = _align_src_ref(src_init, 652000.0, 2660400.0, 32644, grid)
        ref_pers = _align_src_ref(src_pers, 652000.0, 2660400.0, 32644, grid)
        pairs.append(
            BenchmarkPair(
                pair_id="synth-forest-persistence-demo",
                task="forest_disturbance",
                data_origin="synthetic_demo",
                region=forest["region"],
                before_window=f"{forest['recommended_before']['start']}..{forest['recommended_before']['end']}",
                after_window=f"{forest['recommended_after']['start']}..{forest['recommended_after']['end']}",
                before_bands=wb.bands,
                before_valid=wb.valid_mask & build_scl_valid_mask(wb.scl),
                after_bands=w1.bands,
                after_valid=w1.valid_mask & build_scl_valid_mask(w1.scl),
                after_scl=w1.scl,
                ref_mask=ref_init,
                pixel_area_m2=400.0,
                prior_forest_mask=prior_mask,
                followup_bands=w2.bands,
                followup_valid=w2.valid_mask & build_scl_valid_mask(w2.scl),
                ref_persistent_mask=ref_pers,
                note="3-epoch forest fixture: 9 persistent px (0.36 ha) + 4 transient px (0.16 ha).",
            )
        )

    # 3. synth-hard-negative-demo: water + shadow -> zero mine candidates expected
    neg = prov.get_site("synth-hard-negative-demo")
    if neg:
        wb = prov.fetch_window(neg["cached_scene_ids"][0], neg["aoi_geojson"], req_bands)
        wa = prov.fetch_window(neg["cached_scene_ids"][1], neg["aoi_geojson"], req_bands)
        pairs.append(
            BenchmarkPair(
                pair_id="synth-hard-negative-demo",
                task="hard_negative",
                data_origin="synthetic_demo",
                region=neg["region"],
                before_window=f"{neg['recommended_before']['start']}..{neg['recommended_before']['end']}",
                after_window=f"{neg['recommended_after']['start']}..{neg['recommended_after']['end']}",
                before_bands=wb.bands,
                before_valid=wb.valid_mask & build_scl_valid_mask(wb.scl),
                after_bands=wa.bands,
                after_valid=wa.valid_mask & build_scl_valid_mask(wa.scl),
                after_scl=wa.scl,
                ref_mask=np.zeros((wb.height, wb.width), dtype=bool),
                pixel_area_m2=400.0,
                note="Hard negative: seasonal water (high MNDWI) + SCL=3 cloud shadow (0 FP expected).",
            )
        )

    return pairs
