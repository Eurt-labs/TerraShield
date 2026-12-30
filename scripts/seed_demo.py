"""Generate deterministic, prominently labeled SYNTHETIC offline demo fixtures for TerraShield.

Creates:
- data/demo/toy_grid/*.tif  (6-band reflectance + SCL GeoTIFFs in EPSG:32644, 20 m pixel grid)
- data/demo/manifest.json   (LocalManifestProvider catalog)

IMPORTANT:
Every raster produced by this script is tagged `data_origin: "synthetic_demo"`.
It reproduces the exact 4 x 400 m2 = 0.16 ha area verification, cloud/SCL invalid-pixel
masking, and synthetic boundary overlay check. It is NOT genuine satellite imagery and
NOT evidence of any real environmental event or violation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.transform import from_origin
from shapely.geometry import box, mapping
from shapely.ops import transform as shapely_transform

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "data" / "demo"
TOY_DIR = DEMO_DIR / "toy_grid"

# EPSG:32644 (UTM Zone 44N) deterministic synthetic test grid (20 x 20 pixels at 20 m = 400 x 400 m)
EPSG = 32644
WIDTH = 20
HEIGHT = 20
RES_M = 20.0
ORIGIN_X = 650000.0
ORIGIN_Y = 2660400.0
SCALE = 0.0001
OFFSET = -0.1


def _reflectance_to_dn(refl: np.ndarray) -> np.ndarray:
    dn = np.round((refl - OFFSET) / SCALE)
    return np.clip(dn, 1, 65534).astype(np.uint16)


def _write_tif(path: Path, data: np.ndarray, crs: CRS, transform, nodata: int = 0) -> None:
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


def generate_toy_grid() -> dict:
    crs = CRS.from_epsg(EPSG)
    transform = from_origin(ORIGIN_X, ORIGIN_Y, RES_M, RES_M)

    # Background healthy dry-season vegetation reflectance
    # NDVI = (0.42 - 0.06) / (0.42 + 0.06) = +0.75
    # NBR  = (0.42 - 0.12) / (0.42 + 0.12) = +0.556
    # BSI  = ((0.18 + 0.06) - (0.42 + 0.05)) / ((0.18 + 0.06) + (0.42 + 0.05)) = -0.324
    before = {
        "B02": np.full((HEIGHT, WIDTH), 0.05, dtype=np.float32),
        "B03": np.full((HEIGHT, WIDTH), 0.08, dtype=np.float32),
        "B04": np.full((HEIGHT, WIDTH), 0.06, dtype=np.float32),
        "B08": np.full((HEIGHT, WIDTH), 0.42, dtype=np.float32),
        "B11": np.full((HEIGHT, WIDTH), 0.18, dtype=np.float32),
        "B12": np.full((HEIGHT, WIDTH), 0.12, dtype=np.float32),
    }
    after = {k: v.copy() for k, v in before.items()}

    # Exact 2x2 block = 4 changed valid cells (4 * 400 m2 = 1,600 m2 = 0.16 ha)
    # Bare soil / exposed surface reflectance:
    # NDVI = (0.17 - 0.22) / (0.17 + 0.22) = -0.128  (delta = -0.878)
    # NBR  = (0.17 - 0.28) / (0.17 + 0.28) = -0.244  (delta = -0.800)
    # BSI  = ((0.30 + 0.22) - (0.17 + 0.12)) / ((0.30 + 0.22) + (0.17 + 0.12)) = +0.284 (delta = +0.608)
    # MNDWI = (0.15 - 0.30) / (0.15 + 0.30) = -0.333 <= 0.10
    r0, r1, c0, c1 = 8, 10, 8, 10
    after["B02"][r0:r1, c0:c1] = 0.12
    after["B03"][r0:r1, c0:c1] = 0.15
    after["B04"][r0:r1, c0:c1] = 0.22
    after["B08"][r0:r1, c0:c1] = 0.17
    after["B11"][r0:r1, c0:c1] = 0.30
    after["B12"][r0:r1, c0:c1] = 0.28

    # Also plant 2 isolated noisy pixels (filtered out by min_component_pixels=4)
    for rr, cc in [(2, 2), (2, 16)]:
        after["B04"][rr, cc] = 0.22
        after["B08"][rr, cc] = 0.17
        after["B11"][rr, cc] = 0.30
        after["B12"][rr, cc] = 0.28

    # Plant a cloud pixel (SCL=9) in the corner of the AFTER scene to verify SCL masking & dilation
    scl_before = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)  # 4 = VEGETATION
    scl_after = np.full((HEIGHT, WIDTH), 4, dtype=np.uint8)
    scl_after[17:19, 17:19] = 9  # 9 = CLOUD_HIGH_PROB (masked + dilated, far from 2x2 block)

    # Plant a synthetic bare-soil signal UNDER cloud — must NOT be detected!
    after["B04"][17:19, 17:19] = 0.25
    after["B08"][17:19, 17:19] = 0.15
    after["B11"][17:19, 17:19] = 0.32
    after["B12"][17:19, 17:19] = 0.29

    # Write before, after, and optional monitoring followup scene (showing partial recovery/recurrence test)
    scenes_meta = []
    for epoch_key, acq_at, band_dict, scl_arr in [
        ("before_2019", "2019-11-15T05:10:00Z", before, scl_before),
        ("after_2026", "2026-11-15T05:10:00Z", after, scl_after),
    ]:
        scene_id = f"SYNTH-TS-DEMO-001-{epoch_key.upper()}"
        assets = {}
        for band, arr in band_dict.items():
            fname = f"{epoch_key}_{band}.tif"
            fpath = TOY_DIR / fname
            dn = _reflectance_to_dn(arr)
            _write_tif(fpath, dn, crs, transform, nodata=0)
            assets[band] = {
                "local_path": f"toy_grid/{fname}",
                "scale": SCALE,
                "offset": OFFSET,
                "nodata": 0,
                "native_resolution_m": 20,
            }
        scl_name = f"{epoch_key}_SCL.tif"
        _write_tif(TOY_DIR / scl_name, scl_arr, crs, transform, nodata=0)
        assets["SCL"] = {
            "local_path": f"toy_grid/{scl_name}",
            "scale": 1.0,
            "offset": 0.0,
            "nodata": 0,
            "native_resolution_m": 20,
        }

        to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        minx, maxy = ORIGIN_X, ORIGIN_Y
        maxx, miny = ORIGIN_X + WIDTH * RES_M, ORIGIN_Y - HEIGHT * RES_M
        proj_box = box(minx, miny, maxx, maxy)
        wgs_box = shapely_transform(to_wgs.transform, proj_box)
        scenes_meta.append(
            {
                "provider": "local_demo",
                "collection": "synthetic-sentinel2-grid",
                "item_id": scene_id,
                "acquired_at": acq_at,
                "bbox": [round(float(x), 6) for x in wgs_box.bounds],
                "geometry": mapping(wgs_box),
                "epsg": EPSG,
                "cloud_cover_percent": 0.0 if epoch_key == "before_2019" else 1.0,
                "processing_level": "SYNTHETIC_L2A_FIXTURE",
                "native_resolution_m": {b: 20 for b in ["B02", "B03", "B04", "B08", "B11", "B12", "SCL"]},
                "assets": assets,
                "license": "Synthetic test fixture generated by scripts/seed_demo.py",
                "data_origin": "synthetic_demo",
                "cache_state": "cached_local",
                "notes": [
                    "SYNTHETIC FIXTURE ONLY — NOT genuine Sentinel-2 imagery.",
                    "Reflectance uses scale=0.0001, offset=-0.1 matching Sentinel-2 Collection 1.",
                ],
            }
        )

    to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    proj_box = box(ORIGIN_X, ORIGIN_Y - HEIGHT * RES_M, ORIGIN_X + WIDTH * RES_M, ORIGIN_Y)
    wgs_box = shapely_transform(to_wgs.transform, proj_box)
    # Synthetic offset boundary box (partially overlapping the western side, NOT covering whole 2x2)
    synth_bnd_proj = box(ORIGIN_X + 60, ORIGIN_Y - 300, ORIGIN_X + 180, ORIGIN_Y - 120)
    synth_bnd_wgs = shapely_transform(to_wgs.transform, synth_bnd_proj)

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
        "cached_scene_ids": [s["item_id"] for s in scenes_meta],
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

    return {"sites": [site], "scenes": scenes_meta}


def main() -> None:
    manifest_body = generate_toy_grid()
    manifest = {
        "schema_version": "1.0",
        "generated_by": "scripts/seed_demo.py",
        "warning": (
            "Contains SYNTHETIC demonstration fixtures only. No real satellite observations "
            "or real operator boundaries are bundled here."
        ),
        "sites": manifest_body["sites"],
        "scenes": manifest_body["scenes"],
    }
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    out = DEMO_DIR / "manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote synthetic offline demo manifest: {out}")
    print(f"  Sites: {len(manifest['sites'])}, Scenes: {len(manifest['scenes'])}")


if __name__ == "__main__":
    sys.exit(main())
