"""Package the two fixed Singrauli clips and their georeferenced overview previews."""

import json
import shutil
import sys
from datetime import date
from pathlib import Path

from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.features import geometry_mask
from shapely.geometry import box, mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geospatial.ingestion.cache import DatasetCacheManager  # noqa: E402
from geospatial.ingestion.providers import EarthSearchSTACProvider  # noqa: E402
from geospatial.ingestion.validation import transform_geometry_crs  # noqa: E402
from geospatial.preprocess.alignment import (  # noqa: E402
    SPECTRAL_BANDS,
    build_epoch_composite,
    build_target_grid,
)
from geospatial.tiles.render import compute_image_overlay_bounds_wgs84, render_rgb_png  # noqa: E402

EXTENT = box(82.565, 24.085, 82.66, 24.175)
ITEMS = {
    "before": ("2019-11-27", "S2A_44QPM_20191127_1_L2A"),
    "after": ("2026-11-25", "S2B_44QPM_20261125_0_L2A"),
}


def main() -> None:
    provider = EarthSearchSTACProvider()
    cache = DatasetCacheManager(ROOT / "data/raw/singrauli")
    folder = ROOT / "data/demo/singrauli"
    folder.mkdir(parents=True, exist_ok=True)
    previews = ROOT / "apps/web/src/features/map/singrauli"
    previews.mkdir(parents=True, exist_ok=True)
    grid = build_target_grid(EXTENT, target_crs=CRS.from_epsg(32644), resolution_m=20)
    projected = transform_geometry_crs(
        EXTENT, Transformer.from_crs("EPSG:4326", grid.crs, always_xy=True)
    )
    inside = geometry_mask(
        [projected], (grid.height, grid.width), grid.transform, invert=True
    )
    aoi = mapping(EXTENT)
    site = {
        "site_id": "singrauli-s2",
        "label": "Singrauli, India · Sentinel-2 L2A",
        "region": "Singrauli coalfield, India",
        "data_origin": "observed_public",
        "description": "Contains modified Copernicus Sentinel data 2019 and 2026. "
        "Vegetation loss is a screening signal. Prior forest cover and persistence are unverified.",
        "bbox": EXTENT.bounds,
        "aoi_geojson": aoi,
        "boundary_note": "Permit boundaries unavailable. Authorization is unknown.",
        "cached_scene_ids": [],
    }
    scenes = []
    for epoch, (day, item_id) in ITEMS.items():
        acquired = date.fromisoformat(day)
        results = provider.search(aoi, acquired, acquired, limit=10)
        scene = next((row for row in results if row["item_id"] == item_id), None)
        if scene is None:
            raise RuntimeError(f"Earth Search did not return {item_id}")
        metadata = provider.cache_clipped_scene(item_id, aoi, [*SPECTRAL_BANDS, "SCL"], cache)
        assets = cache.resolve_cached_assets(metadata["cache_key"])
        composite = build_epoch_composite([(item_id, assets)], grid)
        render_rgb_png(
            composite.bands["B04"], composite.bands["B03"], composite.bands["B02"],
            composite.valid_mask & inside, previews / f"{epoch}.png",
        )
        for band, asset in metadata["assets"].items():
            path = folder / asset["local_path"]
            shutil.copyfile(assets[band]["resolved_path"], path)
            asset["local_path"] = f"singrauli/{path.name}"
            original = scene["assets"][band]
            asset["source_scale"] = original["scale"]
            asset["source_offset"] = original["offset"]
            asset["catalog_offset"] = original["catalog_offset"]
            asset["boa_offset_applied"] = original["boa_offset_applied"]
            asset["source_href"] = original["href"]
        metadata.update(
            geometry=aoi, bbox=EXTENT.bounds, epsg=32644, cache_state="cached_local",
            retrieved_at=metadata["cached_at"], native_resolution_m=scene["native_resolution_m"],
            notes=[site["description"], "Clipped to study area. Cached bands contain scaled reflectance."],
        )
        scenes.append(metadata)
        site["cached_scene_ids"].append(item_id)
        site[f"recommended_{epoch}"] = {"start": day, "end": day}
    (previews / "corners.json").write_text(
        json.dumps(compute_image_overlay_bounds_wgs84(grid)) + "\n", encoding="utf-8"
    )
    (folder / "catalog.json").write_text(
        json.dumps({"site": site, "scenes": scenes}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
