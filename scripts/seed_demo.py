"""Generate deterministic, prominently labeled SYNTHETIC offline demo fixtures for TerraShield.

Creates under data/demo/:
1. toy-grid-demo (toy_grid/)
   - Exact 4 x 400 m2 = 0.16 ha changed block, 2 isolated noisy pixels (filtered by MMU=4),
     SCL=9 cloud patch hiding bare soil, and partial SYNTH-PERMIT-DEMO-01 boundary.
2. synth-forest-persistence-demo (forest_persistence/)
   - 3 matched-season epochs (2019-11-15, 2025-11-15, 2026-11-15), synthetic prior_forest_mask.tif,
     one persistent vegetation-loss block (remains declined in 2026), one transient/recovered block
     (harvest-like rebound in 2026), synthetic watercourse overlay, and NO permit boundary (unavailable).
3. synth-hard-negative-demo (hard_negative/)
   - Seasonal water expansion (high MNDWI, must NOT trigger mine candidate), SCL=3 cloud-shadow
     patch, and a >70% cloud-covered mismatched-season scene (2026-07-15) demonstrating
     insufficient_coverage and seasonal mismatch detection.

IMPORTANT:
Every raster produced by this script is tagged `data_origin: "synthetic_demo"`.
It is NOT genuine satellite imagery and NOT evidence of any real site or violation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.transform import from_origin
from shapely.geometry import LineString, box, mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geospatial.ingestion.validation import transform_geometry_crs  # noqa: E402

DEMO_DIR = ROOT / "data" / "demo"

EPSG = 32644
WIDTH = 20
HEIGHT = 20
RES_M = 20.0
SCALE = 0.0001
OFFSET = -0.1


def _reflectance_to_dn(refl: np.ndarray) -> np.ndarray:
    dn = np.round((refl - OFFSET) / SCALE)
    return np.clip(dn, 1, 65534).astype(np.uint16)


def _write_tif(path: Path, data: np.ndarray, crs: CRS, transform: Any, nodata: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype=data.dtype,
        crs=crs,
        transform=transform,
        nodata=nodata,
        compress="deflate",
    ) as dst:
        dst.write(data, 1)


def _healthy_veg() -> dict[str, np.ndarray]:
    # NDVI = 0.75, NBR = 0.556, BSI = -0.324, MNDWI = -0.385
    return {
        "B02": np.full((HEIGHT, WIDTH), 0.05, dtype=np.float32),
        "B03": np.full((HEIGHT, WIDTH), 0.08, dtype=np.float32),
        "B04": np.full((HEIGHT, WIDTH), 0.06, dtype=np.float32),
        "B08": np.full((HEIGHT, WIDTH), 0.42, dtype=np.float32),
        "B11": np.full((HEIGHT, WIDTH), 0.18, dtype=np.float32),
        "B12": np.full((HEIGHT, WIDTH), 0.12, dtype=np.float32),
    }


def _apply_bare_soil(bands: dict[str, np.ndarray], r0: int, r1: int, c0: int, c1: int) -> None:
    # NDVI = -0.128, NBR = -0.244, BSI = +0.284, MNDWI = -0.333
    bands["B02"][r0:r1, c0:c1] = 0.12
    bands["B03"][r0:r1, c0:c1] = 0.15
    bands["B04"][r0:r1, c0:c1] = 0.22
    bands["B08"][r0:r1, c0:c1] = 0.17
    bands["B11"][r0:r1, c0:c1] = 0.30
    bands["B12"][r0:r1, c0:c1] = 0.28


def _apply_water(bands: dict[str, np.ndarray], r0: int, r1: int, c0: int, c1: int) -> None:
    # High MNDWI = (0.12 - 0.03) / (0.12 + 0.03) = +0.60 (> 0.10 exclusion threshold)
    bands["B02"][r0:r1, c0:c1] = 0.09
    bands["B03"][r0:r1, c0:c1] = 0.12
    bands["B04"][r0:r1, c0:c1] = 0.07
    bands["B08"][r0:r1, c0:c1] = 0.04
    bands["B11"][r0:r1, c0:c1] = 0.03
    bands["B12"][r0:r1, c0:c1] = 0.02


def _write_scene(
    *,
    subdir: str,
    scene_id: str,
    epoch_key: str,
    acq_at: str,
    cloud_pct: float,
    bands: dict[str, np.ndarray],
    scl: np.ndarray,
    origin_x: float,
    origin_y: float,
    crs: CRS,
    extra_notes: list[str] | None = None,
) -> dict[str, Any]:
    transform = from_origin(origin_x, origin_y, RES_M, RES_M)
    out_dir = DEMO_DIR / subdir
    assets: dict[str, Any] = {}
    for band, arr in bands.items():
        fname = f"{epoch_key}_{band}.tif"
        _write_tif(out_dir / fname, _reflectance_to_dn(arr), crs, transform, nodata=0)
        assets[band] = {
            "local_path": f"{subdir}/{fname}",
            "scale": SCALE,
            "offset": OFFSET,
            "nodata": 0,
            "native_resolution_m": 20,
        }
    scl_name = f"{epoch_key}_SCL.tif"
    _write_tif(out_dir / scl_name, scl, crs, transform, nodata=0)
    assets["SCL"] = {
        "local_path": f"{subdir}/{scl_name}",
        "scale": 1.0,
        "offset": 0.0,
        "nodata": 0,
        "native_resolution_m": 20,
    }
    to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    proj_box = box(origin_x, origin_y - HEIGHT * RES_M, origin_x + WIDTH * RES_M, origin_y)
    wgs_box = transform_geometry_crs(proj_box, to_wgs)
    return {
        "provider": "local_demo",
        "collection": "synthetic-sentinel2-grid",
        "item_id": scene_id,
        "acquired_at": acq_at,
        "bbox": [round(float(x), 6) for x in wgs_box.bounds],
        "geometry": mapping(wgs_box),
        "epsg": EPSG,
        "cloud_cover_percent": cloud_pct,
        "processing_level": "SYNTHETIC_L2A_FIXTURE",
        "native_resolution_m": {b: 20 for b in ["B02", "B03", "B04", "B08", "B11", "B12", "SCL"]},
        "assets": assets,
        "license": "Synthetic test fixture generated by scripts/seed_demo.py",
        "data_origin": "synthetic_demo",
        "cache_state": "cached_local",
        "notes": [
            "SYNTHETIC FIXTURE ONLY — NOT genuine Sentinel-2 imagery.",
            "Reflectance uses scale=0.0001, offset=-0.1 matching Sentinel-2 Collection 1.",
            *(extra_notes or []),
        ],
    }


def generate_toy_grid() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    crs = CRS.from_epsg(EPSG)
    origin_x, origin_y = 650000.0, 2660400.0
    before = _healthy_veg()
    after = _healthy_veg()
    _apply_bare_soil(after, 8, 10, 8, 10)  # Exact 4 valid cells = 0.16 ha
    for rr, cc in [(2, 2), (2, 16)]:  # 2 isolated noisy pixels (filtered out by MMU=4)
        after["B04"][rr, cc] = 0.22
        after["B08"][rr, cc] = 0.17
        after["B11"][rr, cc] = 0.30
        after["B12"][rr, cc] = 0.28

    scl_before = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)
    scl_after = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)
    scl_after[17:19, 17:19] = 9  # Cloud high prob
    _apply_bare_soil(after, 17, 19, 17, 19)  # Hidden under cloud — must NOT be detected

    s_before = _write_scene(
        subdir="toy_grid",
        scene_id="SYNTH-TS-DEMO-001-BEFORE_2019",
        epoch_key="before_2019",
        acq_at="2019-11-15T05:10:00Z",
        cloud_pct=0.0,
        bands=before,
        scl=scl_before,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
    )
    s_after = _write_scene(
        subdir="toy_grid",
        scene_id="SYNTH-TS-DEMO-001-AFTER_2026",
        epoch_key="after_2026",
        acq_at="2026-11-15T05:10:00Z",
        cloud_pct=1.0,
        bands=after,
        scl=scl_after,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
    )

    to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    proj_box = box(origin_x, origin_y - HEIGHT * RES_M, origin_x + WIDTH * RES_M, origin_y)
    wgs_box = transform_geometry_crs(proj_box, to_wgs)
    synth_bnd_proj = box(origin_x + 60, origin_y - 300, origin_x + 180, origin_y - 120)
    synth_bnd_wgs = transform_geometry_crs(synth_bnd_proj, to_wgs)

    site = {
        "site_id": "toy-grid-demo",
        "label": "Synthetic 4-Cell Grid Fixture (TS-DEMO-001)",
        "region": "Synthetic Test Harness (EPSG:32644 — NOT a real site claim)",
        "data_origin": "synthetic_demo",
        "description": (
            "Controlled synthetic 20x20 grid at 20 m resolution reproducing the exact "
            "4 x 400 m2 = 0.16 ha area verification, isolated-pixel filtering, SCL cloud "
            "masking with dilation, and synthetic permit boundary check. Not real imagery."
        ),
        "bbox": [round(float(x), 6) for x in wgs_box.bounds],
        "aoi_geojson": mapping(wgs_box),
        "recommended_before": {"start": "2019-11-01", "end": "2019-11-30"},
        "recommended_after": {"start": "2026-11-01", "end": "2026-11-30"},
        "monitoring_followup": None,
        "cached_scene_ids": [s_before["item_id"], s_after["item_id"]],
        "boundary_note": (
            "Includes a SYNTHETIC DEMO boundary polygon to illustrate geometric screening. "
            "NOT an official government lease or permit boundary."
        ),
        "boundary_overlay": {
            "layer_id": "SYNTH-PERMIT-DEMO-01",
            "source_id": None,
            "as_of": "2026-12-30",
            "synthetic": True,
            "stale": False,
            "geometry": mapping(synth_bnd_wgs),
        },
    }
    return site, [s_before, s_after]


def generate_forest_persistence_demo() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    crs = CRS.from_epsg(EPSG)
    origin_x, origin_y = 652000.0, 2660400.0
    transform = from_origin(origin_x, origin_y, RES_M, RES_M)

    t0 = _healthy_veg()
    t1 = _healthy_veg()
    t2 = _healthy_veg()
    # Persistent forest clearing block: 3x3 = 9 cells (0.36 ha) stays bare in t1 AND t2
    _apply_bare_soil(t1, 4, 7, 4, 7)
    _apply_bare_soil(t2, 4, 7, 4, 7)
    # Transient harvest-like block: 2x2 = 4 cells (0.16 ha) bare in t1, recovers in t2
    _apply_bare_soil(t1, 12, 14, 12, 14)

    scl_clear = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)
    s0 = _write_scene(
        subdir="forest_persistence",
        scene_id="SYNTH-FOREST-2019",
        epoch_key="before_2019",
        acq_at="2019-11-15T05:10:00Z",
        cloud_pct=0.0,
        bands=t0,
        scl=scl_clear,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
    )
    s1 = _write_scene(
        subdir="forest_persistence",
        scene_id="SYNTH-FOREST-2025",
        epoch_key="after_2025",
        acq_at="2025-11-15T05:10:00Z",
        cloud_pct=0.0,
        bands=t1,
        scl=scl_clear,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
        extra_notes=["Contains persistent clearing (3x3) and transient harvest-like patch (2x2)."],
    )
    s2 = _write_scene(
        subdir="forest_persistence",
        scene_id="SYNTH-FOREST-2026",
        epoch_key="followup_2026",
        acq_at="2026-11-15T05:10:00Z",
        cloud_pct=0.0,
        bands=t2,
        scl=scl_clear,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
        extra_notes=["Follow-up matched-season epoch confirming persistent vs recovered blocks."],
    )

    # Synthetic historical forest mask covering entire grid except southernmost 2 rows
    prior_forest = np.ones((HEIGHT, WIDTH), dtype=np.uint8)
    prior_forest[18:, :] = 0
    _write_tif(DEMO_DIR / "forest_persistence" / "prior_forest_mask.tif", prior_forest, crs, transform, nodata=0)

    to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    proj_box = box(origin_x, origin_y - HEIGHT * RES_M, origin_x + WIDTH * RES_M, origin_y)
    wgs_box = transform_geometry_crs(proj_box, to_wgs)

    # Synthetic watercourse line running east of clearing
    stream_proj = LineString([(origin_x + 340, origin_y), (origin_x + 340, origin_y - 400)])
    stream_wgs = transform_geometry_crs(stream_proj, to_wgs)
    stream_fc = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": mapping(stream_wgs),
                "properties": {
                    "layer_id": "SYNTH-STREAM-01",
                    "layer_type": "watercourse",
                    "synthetic": True,
                    "note": "SYNTHETIC stream fixture for receptor distance tests only.",
                },
            }
        ],
    }
    (DEMO_DIR / "forest_persistence" / "synthetic_watercourse.geojson").write_text(
        json.dumps(stream_fc, indent=2) + "\n", encoding="utf-8"
    )

    site = {
        "site_id": "synth-forest-persistence-demo",
        "label": "Synthetic Forest Persistence Fixture (3-Epoch)",
        "region": "Synthetic Test Harness (EPSG:32644 — NOT a real site claim)",
        "data_origin": "synthetic_demo",
        "description": (
            "Three matched-season synthetic epochs testing prior_forest_mask alignment, "
            "persistent clearing (3x3 = 0.36 ha) vs transient recovery (2x2 = 0.16 ha), "
            "synthetic watercourse proximity, and missing concession boundary (unavailable)."
        ),
        "bbox": [round(float(x), 6) for x in wgs_box.bounds],
        "aoi_geojson": mapping(wgs_box),
        "recommended_before": {"start": "2019-11-01", "end": "2019-11-30"},
        "recommended_after": {"start": "2025-11-01", "end": "2025-11-30"},
        "monitoring_followup": {"start": "2026-11-01", "end": "2026-11-30"},
        "cached_scene_ids": [s0["item_id"], s1["item_id"], s2["item_id"]],
        "boundary_note": (
            "No concession or permit boundary attached; status remains 'unavailable' "
            "(never inferred as illegal)."
        ),
        "prior_forest_mask_path": "forest_persistence/prior_forest_mask.tif",
        "context_layers": [
            {
                "layer_id": "SYNTH-STREAM-01",
                "layer_type": "watercourse",
                "source_id": None,
                "as_of": "2026-12-30",
                "synthetic": True,
                "redistribution_allowed": True,
                "geojson_path": "forest_persistence/synthetic_watercourse.geojson",
            }
        ],
    }
    return site, [s0, s1, s2]


def generate_hard_negative_demo() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    crs = CRS.from_epsg(EPSG)
    origin_x, origin_y = 654000.0, 2660400.0

    before = _healthy_veg()
    after_clear = _healthy_veg()
    # Seasonal water expansion (3x3 = 9 cells) — high MNDWI must NOT trigger mine candidate!
    _apply_water(after_clear, 5, 8, 5, 8)
    # Shadow-covered bare patch (SCL=3) — must be masked out!
    _apply_bare_soil(after_clear, 13, 16, 13, 16)
    scl_before = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)
    scl_after = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)
    scl_after[13:16, 13:16] = 3  # CLOUD_SHADOW

    # Heavily cloud-covered mismatched-season scene (>70% clouds, July monsoon)
    after_cloudy = _healthy_veg()
    _apply_bare_soil(after_cloudy, 8, 10, 8, 10)
    scl_cloudy = np.full((HEIGHT, WIDTH), 9, dtype=np.uint8)  # 100% cloud initially
    scl_cloudy[0:4, 0:4] = 4  # Only 16/400 = 4% clear pixels!

    s_before = _write_scene(
        subdir="hard_negative",
        scene_id="SYNTH-HARDNEG-2019",
        epoch_key="before_2019",
        acq_at="2019-11-15T05:10:00Z",
        cloud_pct=0.0,
        bands=before,
        scl=scl_before,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
    )
    s_after = _write_scene(
        subdir="hard_negative",
        scene_id="SYNTH-HARDNEG-2026",
        epoch_key="after_2026",
        acq_at="2026-11-15T05:10:00Z",
        cloud_pct=2.5,
        bands=after_clear,
        scl=scl_after,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
        extra_notes=["Contains seasonal water (high MNDWI) and SCL=3 cloud shadow hard negatives."],
    )
    s_cloudy = _write_scene(
        subdir="hard_negative",
        scene_id="SYNTH-HARDNEG-CLOUDY-2026-07",
        epoch_key="after_cloudy_2026_07",
        acq_at="2026-07-15T05:10:00Z",
        cloud_pct=96.0,
        bands=after_cloudy,
        scl=scl_cloudy,
        origin_x=origin_x,
        origin_y=origin_y,
        crs=crs,
        extra_notes=["Heavily cloud-covered monsoon scene testing insufficient_coverage."],
    )

    to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    proj_box = box(origin_x, origin_y - HEIGHT * RES_M, origin_x + WIDTH * RES_M, origin_y)
    wgs_box = transform_geometry_crs(proj_box, to_wgs)

    site = {
        "site_id": "synth-hard-negative-demo",
        "label": "Synthetic Hard-Negative & Cloud-Coverage Fixture",
        "region": "Synthetic Test Harness (EPSG:32644 — NOT a real site claim)",
        "data_origin": "synthetic_demo",
        "description": (
            "Hard-negative fixture testing MNDWI water-expansion exclusion from mine candidates, "
            "SCL=3 cloud-shadow masking, and an alternate 96%-cloudy July acquisition demonstrating "
            "insufficient_coverage and seasonal mismatch warnings."
        ),
        "bbox": [round(float(x), 6) for x in wgs_box.bounds],
        "aoi_geojson": mapping(wgs_box),
        "recommended_before": {"start": "2019-11-01", "end": "2019-11-30"},
        "recommended_after": {"start": "2026-11-01", "end": "2026-11-30"},
        "monitoring_followup": {"start": "2026-07-01", "end": "2026-07-31"},
        "cached_scene_ids": [s_before["item_id"], s_after["item_id"], s_cloudy["item_id"]],
        "boundary_note": "No concession boundary attached; remains 'unavailable'.",
    }
    return site, [s_before, s_after, s_cloudy]


def main() -> None:
    toy_site, toy_scenes = generate_toy_grid()
    forest_site, forest_scenes = generate_forest_persistence_demo()
    neg_site, neg_scenes = generate_hard_negative_demo()

    manifest = {
        "schema_version": "1.1",
        "generated_by": "scripts/seed_demo.py",
        "warning": "Check data_origin for each site. Synthetic boundaries have no legal authority.",
        "sites": [toy_site, forest_site, neg_site],
        "scenes": toy_scenes + forest_scenes + neg_scenes,
    }
    catalog = DEMO_DIR / "singrauli" / "catalog.json"
    if catalog.exists():
        public = json.loads(catalog.read_text(encoding="utf-8"))
        manifest["sites"].insert(0, public["site"])
        manifest["scenes"].extend(public["scenes"])
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    out = DEMO_DIR / "manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote offline demo manifest: {out}")
    print(f"  Sites: {len(manifest['sites'])}, Scenes: {len(manifest['scenes'])}")


if __name__ == "__main__":
    sys.exit(main())
