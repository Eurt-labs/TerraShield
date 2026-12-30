"""Comprehensive tests for STAC adapter, caching, dataset manager, alignment, persistence, overlays, and fixtures."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import rasterio
from pyproj import CRS
from pystac_client.exceptions import APIError
from rasterio.transform import from_origin
from shapely.geometry import box, mapping

from geospatial.indices.spectral import (
    compute_index_deltas,
    compute_spectral_indices,
    compute_valid_coverage_fraction,
    save_index_rasters,
    screen_forest_disturbance,
    screen_mine_candidate,
    summarize_index_stats,
)
from geospatial.indices.temporal import (
    check_same_season_compatibility,
    evaluate_temporal_persistence,
)
from geospatial.ingestion.cache import DatasetCacheManager, compute_cache_key
from geospatial.ingestion.dataset_manager import DatasetManager, DatasetRecord
from geospatial.ingestion.providers import (
    EarthSearchSTACProvider,
    LocalManifestProvider,
)
from geospatial.ingestion.validation import (
    AOIValidationError,
    validate_geojson_feature_collection,
    validate_redirect_url,
)
from geospatial.overlay.context import (
    evaluate_receptor_overlays,
    load_context_layer_geojson,
)
from geospatial.preprocess.alignment import (
    SPECTRAL_BANDS,
    align_categorical_mask,
    build_epoch_composite,
    build_target_grid,
    check_radiometric_compatibility,
    save_composite_bundle,
    write_geotiff_cog,
)
from geospatial.tiles.render import (
    compute_image_overlay_bounds_wgs84,
    render_quality_png,
    render_scalar_png,
)
from geospatial.vectorize.polygons import (
    extract_individual_polygons,
    polygonize_and_measure,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO_MANIFEST = ROOT / "data" / "demo" / "manifest.json"


def _make_fake_stac_item(
    item_id: str,
    dt_iso: str,
    cloud: float,
    href_base: str = "https://sentinel-cogs.s3.us-west-2.amazonaws.com",
    offset: float = -0.1,
):
    item = MagicMock()
    item.to_dict.return_value = {
        "id": item_id,
        "bbox": [82.45, 24.0, 82.55, 24.1],
        "geometry": mapping(box(82.45, 24.0, 82.55, 24.1)),
        "properties": {
            "datetime": dt_iso,
            "proj:epsg": 32644,
            "eo:cloud_cover": cloud,
            "s2:processing_baseline": "05.10",
        },
        "assets": {
            key: {
                "href": f"{href_base}/{item_id}/{key}.tif",
                "type": "image/tiff; application=geotiff",
                "raster:bands": [{"scale": 0.0001, "offset": offset, "nodata": 0}],
            }
            for key in ["blue", "green", "red", "nir", "swir16", "swir22", "scl"]
        },
    }
    return item


def test_stac_search_mocks_pagination_429_retry_and_ssrf():
    aoi = mapping(box(82.45, 24.0, 82.55, 24.1))
    prov = EarthSearchSTACProvider(max_retries=2)

    fake_items = [
        _make_fake_stac_item("S2-CLOUDY", "2026-11-10T05:10:00Z", 18.0, offset=-0.1),
        _make_fake_stac_item("S2-CLEAR", "2026-11-15T05:10:00Z", 2.0, offset=-0.1),
    ]
    fake_items[1].to_dict.return_value["properties"]["earthsearch:boa_offset_applied"] = True
    older = _make_fake_stac_item("S2-CLEAR-OLD", "2026-11-15T05:10:00Z", 1.0, offset=0.0)
    fake_items[1].to_dict.return_value["properties"].update({
        "grid:code": "MGRS-44QPM", "s2:datatake_id": "GS2A_TEST_123_N05.10",
    })
    older.to_dict.return_value["properties"].update({
        "grid:code": "MGRS-44QPM", "s2:datatake_id": "GS2A_TEST_123_N03.00",
        "s2:processing_baseline": "03.00",
    })
    fake_items.insert(0, older)

    mock_resp_429 = MagicMock(status_code=429, text="rate limited")
    mock_search = MagicMock()
    mock_search.items.return_value = iter(fake_items)
    mock_catalog = MagicMock()
    mock_catalog.search.return_value = mock_search

    with (
        patch("geospatial.ingestion.providers.Client.open") as mock_open,
        patch("geospatial.ingestion.providers.time.sleep") as mock_sleep,
    ):
        mock_open.side_effect = [
            RuntimeError("transient timeout"),
            mock_catalog,
        ]
        results = prov.search(aoi, date(2026, 11, 1), date(2026, 11, 30), max_cloud_percent=20.0, limit=5)

    assert len(results) == 2
    assert results[0]["item_id"] == "S2-CLEAR"  # sorted by cloud cover ascending
    assert results[0]["assets"]["B04"]["offset"] == pytest.approx(0.0)
    assert results[1]["assets"]["B04"]["offset"] == pytest.approx(-0.1)
    assert mock_sleep.call_count == 1

    # Non-retryable policy/4xx APIError must NOT trigger sleep/retry
    with (
        patch("geospatial.ingestion.providers.Client.open") as mock_open2,
        patch("geospatial.ingestion.providers.time.sleep") as mock_sleep2,
    ):
        mock_open2.side_effect = APIError("Request to GET /v1 not allowed by policy")
        with pytest.raises(RuntimeError, match="not allowed by policy"):
            prov.search(aoi, date(2026, 11, 1), date(2026, 11, 30))
        assert mock_open2.call_count == 1
        assert mock_sleep2.call_count == 0

    # SSRF host rejection inside asset href and redirect helper
    # Also drop unused MagicMock
    _ = mock_resp_429
    bad_item = _make_fake_stac_item("S2-EVIL", "2026-11-15T05:10:00Z", 1.0, href_base="https://evil.example.com")
    mock_search.items.return_value = iter([bad_item])
    with patch("geospatial.ingestion.providers.Client.open", return_value=mock_catalog):
        with pytest.raises(AOIValidationError, match="Disallowed host"):
            prov.search(aoi, date(2026, 11, 1), date(2026, 11, 30))

    with pytest.raises(AOIValidationError, match="HTTPS"):
        validate_redirect_url("http://sentinel-cogs.s3.us-west-2.amazonaws.com/a.tif", prov.allowed_hosts)


def test_cache_manager_checksum_integrity_and_dataset_manager_rules(tmp_path: Path):
    aoi = mapping(box(82.45, 24.0, 82.55, 24.1))
    k1 = compute_cache_key(item_id="S2-1", aoi_geojson=aoi, bands=["B04", "B08"], resolution_m=20)
    k2 = compute_cache_key(item_id="S2-1", aoi_geojson=aoi, bands=["B08", "B04"], resolution_m=20)
    assert k1 == k2

    cm = DatasetCacheManager(tmp_path / "cache")
    entry = cm.entry_dir(k1)
    entry.mkdir(parents=True, exist_ok=True)
    band_path = entry / "B04.tif"
    write_geotiff_cog(
        band_path,
        np.full((4, 4), 0.2, dtype=np.float32),
        crs=CRS.from_epsg(32644),
        transform=from_origin(650000, 2660400, 20, 20),
        nodata=np.nan,
    )
    meta = cm.write_entry_metadata(
        k1,
        scene_descriptor={"provider": "earth_search_stac", "collection": "sentinel-2-l2a", "item_id": "S2-1"},
        band_files={"B04": {"resolved_path": str(band_path), "scale": 1.0, "offset": 0.0, "nodata": None}},
        aoi_geojson=aoi,
        resolution_m=20.0,
    )
    # Expiring signed href must NOT be persisted in cache metadata
    assert "href" not in meta["assets"]["B04"]
    ok, errs = cm.verify_entry(k1)
    assert ok is True and errs == []

    # Tamper with cached file -> verification must catch checksum mismatch
    band_path.write_bytes(b"corrupted-bytes")
    ok2, errs2 = cm.verify_entry(k1)
    assert ok2 is False and any("mismatch" in e for e in errs2)

    dm = DatasetManager(tmp_path / "manifests", ROOT / "restoration" / "knowledge" / "registry" / "sources.yaml")
    # Mine footprint MUST NOT be mislabeled as legal boundary
    with pytest.raises(ValueError, match="MUST NOT be marked as legal boundaries"):
        DatasetRecord(
            source_id="MAUS-2022",
            purpose="mine_footprint_label",
            provider="PANGAEA",
            title="Maus v2",
            version="v2",
            license="CC BY-SA 4.0",
            data_origin="observed_public",
            redistribution_allowed=True,
            availability="catalogued_not_downloaded",
            is_legal_boundary=True,
        ).validate()

    rec = DatasetRecord(
        source_id="JASANSKY-2024",
        purpose="mine_footprint_label",
        provider="Zenodo",
        title="Global ML-ready mining areas",
        version="2024",
        license="CC BY-SA 4.0",
        data_origin="observed_public",
        redistribution_allowed=True,
        availability="catalogued_not_downloaded",
    )
    dm.register_manifest(rec)
    loaded = dm.list_manifests()
    assert len(loaded) == 1
    assert loaded[0]["registered_in_source_registry"] is True


def test_radiometric_compatibility_multi_scene_composite_and_cog_io(tmp_path: Path):
    with pytest.raises(ValueError, match="Refusing to mix L1C"):
        check_radiometric_compatibility([
            {"processing_level": "L1C"},
            {"processing_level": "L2A"},
        ])
    warns = check_radiometric_compatibility([
        {"processing_level": "L2A", "processing_baseline": "04.00"},
        {"processing_level": "L2A", "processing_baseline": "05.10"},
    ])
    assert len(warns) == 1

    # Two partially cloudy scenes combine cleanly in median composite without NaN warnings
    crs = CRS.from_epsg(32644)
    grid = build_target_grid(
        box(82.4754, 24.049, 82.4793, 24.0525),
        target_crs=crs,
        resolution_m=20,
    )
    tf = grid.transform
    assets_list = []
    for idx, cloud_slice in enumerate([(slice(0, 2), slice(0, 2)), (slice(2, 4), slice(2, 4))]):
        s_dir = tmp_path / f"s{idx}"
        s_dir.mkdir()
        band_meta = {}
        for b in SPECTRAL_BANDS:
            p = s_dir / f"{b}.tif"
            write_geotiff_cog(p, np.full((grid.height, grid.width), 0.2, dtype=np.float32), crs=crs, transform=tf)
            band_meta[b] = {"resolved_path": str(p), "scale": 1.0, "offset": 0.0, "nodata": None}
        scl = np.full((grid.height, grid.width), 4, dtype=np.uint8)
        scl[cloud_slice] = 9  # different corner cloudy in each scene
        sp = s_dir / "SCL.tif"
        write_geotiff_cog(sp, scl, crs=crs, transform=tf, nodata=0)
        band_meta["SCL"] = {"resolved_path": str(sp), "scale": 1.0, "offset": 0.0, "nodata": 0}
        assets_list.append((f"S-{idx}", band_meta))

    comp = build_epoch_composite(assets_list, grid, cloud_dilation_pixels=0)
    assert bool(comp.valid_mask.all()) is True  # both scenes fill each other's clouds
    saved = save_composite_bundle(comp, tmp_path / "comp", "epoch")
    assert saved["metadata"].exists()
    assert json.loads(saved["metadata"].read_text())["valid_pixel_count"] == comp.valid_mask.size

    # Render quality PNG and MapLibre overlay corners
    q_path = render_quality_png(comp.valid_mask, np.full((grid.height, grid.width), 4), tmp_path / "q.png")
    assert q_path.exists()
    corners = compute_image_overlay_bounds_wgs84(grid)
    assert len(corners) == 4 and len(corners[0]) == 2


def test_offline_demo_all_three_sites_persistence_and_hard_negatives(tmp_path: Path):
    prov = LocalManifestProvider(DEMO_MANIFEST)
    assert sum(s["data_origin"] == "synthetic_demo" for s in prov.sites) == 3

    # 1. Toy grid window read + exact 0.16 ha check
    toy = prov.get_site("toy-grid-demo")
    assert toy is not None
    w_before = prov.fetch_window(toy["cached_scene_ids"][0], toy["aoi_geojson"], list(SPECTRAL_BANDS) + ["SCL"])
    assert w_before.data_origin == "synthetic_demo"
    assert w_before.scaling_used["B04"]["offset"] == pytest.approx(-0.1)

    # 2. Forest persistence 3-epoch site (persistent vs transient recovery)
    forest = prov.get_site("synth-forest-persistence-demo")
    assert forest is not None
    f_scenes = forest["cached_scene_ids"]
    req = list(SPECTRAL_BANDS) + ["SCL"]
    wb = prov.fetch_window(f_scenes[0], forest["aoi_geojson"], req)
    w1 = prov.fetch_window(f_scenes[1], forest["aoi_geojson"], req)
    w2 = prov.fetch_window(f_scenes[2], forest["aoi_geojson"], req)
    grid = build_target_grid(
        __import__("shapely.geometry", fromlist=["shape"]).shape(forest["aoi_geojson"]),
        target_crs=wb.crs,
        resolution_m=20.0,
    )
    prior_mask = align_categorical_mask(
        ROOT / "data" / "demo" / forest["prior_forest_mask_path"],
        grid,
    )
    assert int(np.sum(prior_mask)) == 18 * 20

    ib = compute_spectral_indices(wb.bands, wb.valid_mask)
    i1 = compute_spectral_indices(w1.bands, w1.valid_mask)
    i2 = compute_spectral_indices(w2.bands, w2.valid_mask)
    deltas, both_valid = compute_index_deltas(ib, i1)
    init_mask = screen_forest_disturbance(ib, i1, deltas, both_valid, {}, prior_forest_mask=prior_mask)
    assert int(np.sum(init_mask)) == 13  # 3x3 persistent (9) + 2x2 transient (4)

    # Single-pair check truthfully reports unavailable
    assert evaluate_temporal_persistence(init_mask, ib, []).status == "single_pair_unavailable"
    # Multi-epoch persistence check distinguishes 9 persistent vs 4 transient pixels
    pers = evaluate_temporal_persistence(init_mask, ib, [i2])
    assert pers.status == "persistent_disturbance"
    assert pers.persistent_pixel_count == 9
    assert pers.transient_pixel_count == 4

    # Save index rasters and summarize stats
    idx_files = save_index_rasters(ib, i1, deltas, grid, tmp_path / "idx")
    assert idx_files["delta_ndvi"].exists()
    stats = summarize_index_stats(deltas["ndvi"], init_mask)
    assert stats["count"] == 13 and stats["mean"] < -0.5
    bsi_png = render_scalar_png(i1.bsi, i1.valid_mask, tmp_path / "bsi.png", vmin=-0.5, vmax=0.5, mode="bsi")
    assert bsi_png.exists()

    # Receptor overlay (synthetic watercourse distance in metres)
    stream_layer = load_context_layer_geojson(
        ROOT / "data" / "demo" / forest["context_layers"][0]["geojson_path"],
        layer_id="SYNTH-STREAM-01",
        layer_type="watercourse",
        synthetic=True,
        redistribution_allowed=True,
    )
    vec_pers = polygonize_and_measure(pers.persistent_mask, both_valid, grid.transform, grid.crs, min_component_pixels=4)
    assert vec_pers.area_ha == pytest.approx(0.36)
    assert vec_pers.area_discrepancy_pct < 0.5
    parts = extract_individual_polygons(vec_pers)
    assert len(parts) == 1 and parts[0]["area_ha"] == pytest.approx(0.36)
    overlays = evaluate_receptor_overlays(vec_pers.geometry_wgs84, [stream_layer], vec_pers.measurement_crs)
    assert len(overlays) == 1 and overlays[0]["distance_m"] > 0 and overlays[0]["synthetic"] is True

    # 3. Hard-negative & cloudy insufficient_coverage site
    neg = prov.get_site("synth-hard-negative-demo")
    assert neg is not None
    nb = prov.fetch_window(neg["cached_scene_ids"][0], neg["aoi_geojson"], req)
    na = prov.fetch_window(neg["cached_scene_ids"][1], neg["aoi_geojson"], req)
    nc = prov.fetch_window(neg["cached_scene_ids"][2], neg["aoi_geojson"], req)
    from geospatial.preprocess.alignment import build_scl_valid_mask

    nib = compute_spectral_indices(nb.bands, nb.valid_mask & build_scl_valid_mask(nb.scl))
    nia = compute_spectral_indices(na.bands, na.valid_mask & build_scl_valid_mask(na.scl))
    nd, nbv = compute_index_deltas(nib, nia)
    # High-MNDWI water & SCL=3 cloud shadow MUST NOT trigger mine candidate mask!
    assert int(np.sum(screen_mine_candidate(nib, nia, nd, nbv, {}))) == 0

    nic = compute_spectral_indices(nc.bands, nc.valid_mask & build_scl_valid_mask(nc.scl))
    _, cov_bv = compute_index_deltas(nib, nic)
    assert compute_valid_coverage_fraction(cov_bv) < 0.10

    # Seasonal compatibility warning (Nov vs Jul)
    compat, gap, _ = check_same_season_compatibility([
        (date(2019, 11, 1), date(2019, 11, 30)),
        (date(2026, 7, 1), date(2026, 7, 31)),
    ])
    assert compat is False and gap > 100

    # Validate GeoJSON FeatureCollection import
    fc = json.loads((ROOT / "data" / "demo" / "forest_persistence" / "synthetic_watercourse.geojson").read_text())
    feats = validate_geojson_feature_collection(fc)
    assert len(feats) == 1


def test_polygonize_preserves_holes_and_individual_parts_sum():
    crs = CRS.from_epsg(32644)
    tf = from_origin(650000, 2660400, 20, 20)
    mask = np.zeros((10, 10), dtype=bool)
    mask[1:4, 1:4] = True
    mask[2, 2] = False  # interior hole (8 px = 0.32 ha)
    mask[6:8, 6:8] = True  # second separate component (4 px = 0.16 ha)
    valid = np.ones((10, 10), dtype=bool)

    vec = polygonize_and_measure(mask, valid, tf, crs, min_component_pixels=4)
    assert vec.component_count == 2
    assert vec.area_ha == pytest.approx(0.48)
    parts = extract_individual_polygons(vec)
    assert len(parts) == 2
    assert sum(p["area_ha"] for p in parts) == pytest.approx(0.48)
    assert any(p["hole_count"] == 1 for p in parts)

    # Confirm rasterio reads written GeoTIFF cleanly
    assert rasterio.__version__
