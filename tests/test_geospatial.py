"""Geospatial unit tests: area math, SCL masking, spectral indices, alignment, and boundaries."""

from __future__ import annotations

import numpy as np
import pytest
from pyproj import CRS
from rasterio.transform import from_origin
from rasterio.warp import Resampling

from geospatial.indices.spectral import (
    compute_bsi,
    compute_index_deltas,
    compute_review_priority,
    compute_spectral_indices,
    compute_valid_coverage_fraction,
    safe_normalized_diff,
)
from geospatial.ingestion.providers import extract_band_scaling
from geospatial.ingestion.validation import (
    AOIValidationError,
    validate_allowlisted_url,
    validate_aoi_geojson,
)
from geospatial.overlay.context import evaluate_boundary_overlay
from geospatial.preprocess.alignment import (
    TargetGrid,
    build_scl_valid_mask,
    reproject_to_grid,
    scale_reflectance,
    verify_grid_alignment,
)
from geospatial.vectorize.polygons import polygonize_and_measure


def test_four_20m_cells_equal_exact_0_16_ha():
    crs = CRS.from_epsg(32644)
    transform = from_origin(650000.0, 2660400.0, 20.0, 20.0)
    raw = np.zeros((10, 10), dtype=bool)
    raw[2:4, 3:5] = True  # Exact 4 contiguous 20 m x 20 m pixels
    both_valid = np.ones((10, 10), dtype=bool)

    vec = polygonize_and_measure(raw, both_valid, transform, crs, min_component_pixels=4)
    assert vec.changed_pixel_count == 4
    assert vec.pixel_area_m2 == pytest.approx(400.0)
    assert vec.area_m2 == pytest.approx(1600.0)
    assert vec.area_ha == pytest.approx(0.16)
    assert vec.measurement_crs == "EPSG:32644"
    assert vec.geometry_wgs84 is not None


def test_invalid_pixels_excluded_from_change_and_area():
    crs = CRS.from_epsg(32644)
    transform = from_origin(650000.0, 2660400.0, 20.0, 20.0)
    raw = np.zeros((10, 10), dtype=bool)
    raw[2:4, 3:5] = True  # 4 raw pixels
    both_valid = np.ones((10, 10), dtype=bool)
    both_valid[2, 3] = False  # 1 cloud-masked invalid pixel -> only 3 valid pixels remain

    # min_component_pixels=1 verifies exact exclusion (3 * 400 = 1200 m2 = 0.12 ha)
    vec = polygonize_and_measure(raw, both_valid, transform, crs, min_component_pixels=1)
    assert vec.changed_pixel_count == 3
    assert vec.area_ha == pytest.approx(0.12)

    # Zero-change returns empty geometry and 0.0 ha
    empty_vec = polygonize_and_measure(
        np.zeros((10, 10), dtype=bool), both_valid, transform, crs
    )
    assert empty_vec.changed_pixel_count == 0
    assert empty_vec.area_ha == 0.0
    assert empty_vec.geometry_wgs84 is None


def test_refuses_area_calculation_in_wgs84_degrees():
    transform = from_origin(82.45, 24.10, 0.0002, 0.0002)
    mask = np.ones((4, 4), dtype=bool)
    with pytest.raises(ValueError, match="geographic CRS"):
        polygonize_and_measure(mask, mask, transform, CRS.from_epsg(4326))


def test_reflectance_scaling_reads_metadata_and_handles_offset():
    scale, offset, nodata = extract_band_scaling(
        {"raster:bands": [{"scale": 0.0001, "offset": -0.1, "nodata": 0}]}
    )
    assert scale == pytest.approx(0.0001)
    assert offset == pytest.approx(-0.1)
    assert nodata == pytest.approx(0.0)

    raw = np.array([[0, 1000, 5000]], dtype=np.uint16)
    refl, valid = scale_reflectance(raw, scale=scale, offset=offset, nodata=nodata)
    assert not valid[0, 0]
    assert np.isnan(refl[0, 0])
    assert refl[0, 1] == pytest.approx(0.0, abs=1e-6)
    assert refl[0, 2] == pytest.approx(0.4, abs=1e-6)


def test_spectral_indices_zero_denominator_and_delta_signs():
    a = np.array([0.0, 0.42, 0.17], dtype=np.float32)
    b = np.array([0.0, 0.06, 0.22], dtype=np.float32)
    ndvi = safe_normalized_diff(a, b)
    assert np.isnan(ndvi[0])
    assert ndvi[1] == pytest.approx(0.75, abs=1e-4)
    assert ndvi[2] == pytest.approx(-0.1282, abs=1e-3)

    bsi = compute_bsi(
        np.array([0.05]), np.array([0.06]), np.array([0.42]), np.array([0.18])
    )
    assert bsi[0] < 0

    bands_b = {k: np.full((2, 2), v, dtype=np.float32) for k, v in {
        "B02": 0.05, "B03": 0.08, "B04": 0.06, "B08": 0.42, "B11": 0.18, "B12": 0.12
    }.items()}
    bands_a = {k: np.full((2, 2), v, dtype=np.float32) for k, v in {
        "B02": 0.12, "B03": 0.15, "B04": 0.22, "B08": 0.17, "B11": 0.30, "B12": 0.28
    }.items()}
    vm_b = np.ones((2, 2), dtype=bool)
    vm_a = np.array([[True, True], [True, False]])
    deltas, both_valid = compute_index_deltas(
        compute_spectral_indices(bands_b, vm_b),
        compute_spectral_indices(bands_a, vm_a),
    )
    assert compute_valid_coverage_fraction(both_valid) == pytest.approx(0.75)
    assert np.isnan(deltas["ndvi"][1, 1])
    assert deltas["ndvi"][0, 0] < -0.5
    assert deltas["bsi"][0, 0] > 0.3


def test_scl_cloud_mask_dilation_and_alignment_check():
    scl = np.full((5, 5), 4, dtype=np.uint8)
    scl[2, 2] = 9  # High-probability cloud
    valid = build_scl_valid_mask(scl, dilation_pixels=1)
    assert not valid[2, 2]
    assert not valid[1, 1]  # dilated neighbor
    assert valid[0, 0]

    g1 = TargetGrid(CRS.from_epsg(32644), from_origin(0, 100, 20, 20), 5, 5, 20.0)
    g2 = TargetGrid(CRS.from_epsg(32645), from_origin(0, 100, 20, 20), 5, 5, 20.0)
    verify_grid_alignment(g1, g1)
    with pytest.raises(ValueError, match="CRS mismatch"):
        verify_grid_alignment(g1, g2)

    cat = np.array([[1, 2], [3, 4]], dtype=np.uint8)
    small_t = from_origin(0, 100, 50, 50)
    reproj = reproject_to_grid(cat, small_t, CRS.from_epsg(32644), g1, Resampling.nearest, 0, 0)
    assert set(np.unique(reproj)).issubset({0, 1, 2, 3, 4})


def test_aoi_validation_ssrf_and_boundary_overlay_truthfulness():
    valid_aoi = {
        "type": "Polygon",
        "coordinates": [[[82.45, 24.0], [82.55, 24.0], [82.55, 24.1], [82.45, 24.1], [82.45, 24.0]]],
    }
    geom, area_km2, bbox = validate_aoi_geojson(valid_aoi, max_area_km2=250.0)
    assert 100.0 < area_km2 < 120.0
    assert len(bbox) == 4
    assert geom.is_valid

    unclosed = {
        "type": "Polygon",
        "coordinates": [[[82.45, 24.0], [82.55, 24.0], [82.55, 24.1], [82.45, 24.1]]],
    }
    with pytest.raises(AOIValidationError, match="not closed"):
        validate_aoi_geojson(unclosed)

    with pytest.raises(AOIValidationError, match="HTTPS"):
        validate_allowlisted_url("http://earth-search.aws.element84.com/v1", {"earth-search.aws.element84.com"})
    with pytest.raises(AOIValidationError, match="Disallowed host"):
        validate_allowlisted_url("https://evil.example.com/scene.tif", {"earth-search.aws.element84.com"})

    missing = evaluate_boundary_overlay(valid_aoi, None, "EPSG:32644")
    assert missing["status"] == "unavailable"
    assert missing["synthetic"] is False
    assert "never interpreted as illegal" in missing["note"].lower()

    synthetic = evaluate_boundary_overlay(
        valid_aoi,
        {"layer_id": "SYN-1", "synthetic": True, "geometry": valid_aoi},
        "EPSG:32644",
    )
    assert synthetic["status"] == "synthetic_demo"
    assert synthetic["synthetic"] is True

    priority = compute_review_priority(
        area_ha=0.16,
        valid_coverage_fraction=0.95,
        persistence_confirmed=None,
        receptor_sensitivity_norm=None,
        cfg={},
    )
    assert "persistence_norm" in priority["missing_features"]
    assert "receptor_sensitivity_norm" in priority["missing_features"]
    assert priority["feature_coverage_fraction"] < 1.0
