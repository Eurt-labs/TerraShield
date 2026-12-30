"""Structured environmental receptor & impact context feature builder."""

from __future__ import annotations

from typing import Any


def build_impact_features(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Build interpretable context features with explicit unknown/synthetic/limitation labels."""
    case_id = str(case.get("case_id", "unknown"))
    after_end = (case.get("after_window") or {}).get("end")
    origin = str(case.get("origin", "unknown"))
    metrics = case.get("metrics_snapshot") or {}
    area_ha = case.get("changed_area_ha")
    coverage = case.get("valid_coverage_fraction")
    boundary = case.get("boundary") or {}
    source_ids = ["S2-L2A-EARTHSEARCH"] if origin == "observed_public" else []

    features: list[dict[str, Any]] = [
        {
            "feature_id": f"{case_id}-veg-area",
            "receptor": "vegetation_and_habitat",
            "name": "Candidate changed surface area",
            "value": area_ha,
            "unit": "ha",
            "method": f"{case.get('algorithm_version', 'baseline-v1')} on {case.get('measurement_crs')}",
            "source_ids": source_ids,
            "observed_date": after_end,
            "status": "synthetic" if origin == "synthetic_demo" else ("known" if area_ha is not None else "unknown"),
            "uncertainty": "Subject to optical clouds, seasonality, mixed 20 m SWIR pixels, and uncalibrated thresholds.",
            "interpretation_limit": "Spectral change area is NOT biodiversity loss, cause attribution, or unlawful clearing.",
        },
        {
            "feature_id": f"{case_id}-ndvi-delta",
            "receptor": "vegetation_and_habitat",
            "name": "Mean delta NDVI inside candidate",
            "value": metrics.get("mean_delta_ndvi"),
            "unit": "index_delta",
            "method": "after(NDVI) - before(NDVI) on both-epochs-valid pixels",
            "source_ids": source_ids,
            "observed_date": after_end,
            "status": "synthetic" if origin == "synthetic_demo" else ("known" if metrics.get("mean_delta_ndvi") is not None else "unknown"),
            "uncertainty": "Seasonal phenology and moisture affect NDVI.",
            "interpretation_limit": "Greenness decrease does not distinguish mining, harvest, drought, or construction.",
        },
        {
            "feature_id": f"{case_id}-coverage",
            "receptor": "observation_quality",
            "name": "Both-epochs valid observation coverage",
            "value": round(float(coverage) * 100.0, 2) if coverage is not None else None,
            "unit": "%",
            "method": "SCL cloud/shadow/nodata mask with 1-px dilation",
            "source_ids": source_ids,
            "observed_date": after_end,
            "status": "known" if coverage is not None else "unknown",
            "uncertainty": "Residual sub-pixel cloud or haze may remain.",
            "interpretation_limit": "Coverage measures usable pixels, NOT model accuracy.",
        },
        {
            "feature_id": f"{case_id}-soil-dem",
            "receptor": "soil_and_erosion",
            "name": "Slope / DSM & site soil chemistry",
            "value": None,
            "unit": None,
            "method": "Copernicus DEM GLO-30 / SoilGrids 250 m not bundled; no site lab tests",
            "source_ids": ["COPERNICUS-DEM-GLO30", "SOILGRIDS-250M"],
            "observed_date": None,
            "status": "unknown",
            "uncertainty": "High — site terrain and soil testing missing.",
            "interpretation_limit": "30 m DSM is not a slope-stability survey; 250 m SoilGrids cannot determine site pollutants.",
        },
        {
            "feature_id": f"{case_id}-hydro",
            "receptor": "hydrology",
            "name": "Downstream watercourse distance & water quality",
            "value": metrics.get("mean_delta_mndwi"),
            "unit": "mndwi_delta_proxy" if metrics.get("mean_delta_mndwi") is not None else None,
            "method": "MNDWI surface-water proxy only; no HydroSHEDS/lab sampling linked",
            "source_ids": ["HYDROSHEDS"] if metrics.get("mean_delta_mndwi") is None else source_ids,
            "observed_date": after_end if metrics.get("mean_delta_mndwi") is not None else None,
            "status": "unknown",
            "uncertainty": "Optical water index is NOT chemical water quality.",
            "interpretation_limit": "Cannot infer contamination or toxicity; requires authorized upstream/downstream sampling.",
        },
        {
            "feature_id": f"{case_id}-boundary",
            "receptor": "protected_and_tenure",
            "name": "Concession / permit boundary overlay",
            "value": boundary.get("status", "unavailable"),
            "unit": None,
            "method": f"Projected overlap check ({boundary.get('measurement_crs')})",
            "source_ids": [boundary["source_id"]] if boundary.get("source_id") else [],
            "observed_date": boundary.get("as_of"),
            "status": (
                "synthetic"
                if boundary.get("synthetic")
                else ("known" if boundary.get("status") in {"known_intersection", "known_no_intersection"} else "unknown")
            ),
            "uncertainty": "No verified bulk public Indian mineral lease geometry is bundled.",
            "interpretation_limit": "Boundary overlay is NOT an authorization or illegality determination.",
        },
        {
            "feature_id": f"{case_id}-livelihood",
            "receptor": "human_and_livelihood",
            "name": "Stakeholder consultation & land access permission",
            "value": None,
            "unit": None,
            "method": "Requires authorized field report and informed consent",
            "source_ids": [],
            "observed_date": None,
            "status": "unknown",
            "uncertainty": "Missing field input.",
            "interpretation_limit": "No household PII stored or inferred from satellite imagery.",
        },
        {
            "feature_id": f"{case_id}-waste-carbon",
            "receptor": "waste_and_carbon",
            "name": "Waste classification / biomass carbon range",
            "value": None,
            "unit": None,
            "method": "Out of P0 scope (requires aerial/HR imagery, lab results, or biomass survey)",
            "source_ids": [],
            "observed_date": None,
            "status": "not_applicable",
            "uncertainty": "Unmeasured.",
            "interpretation_limit": "Never report CO2 tonnes or chemical waste classification from Sentinel-2 alone.",
        },
    ]
    return features
