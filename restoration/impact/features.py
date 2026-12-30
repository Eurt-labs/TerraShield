"""Structured environmental receptor & impact context feature builder."""

from __future__ import annotations

from typing import Any


def build_impact_features(
    case: dict[str, Any],
    field_observations: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build interpretable context features with explicit unknown/synthetic/limitation labels.

    Incorporates geospatial receptor overlays, temporal persistence, multi-index spectral
    deltas, and authorized field observations when present while never inventing unmeasured
    site chemistry, terrain stability, tenure rights, or carbon figures.
    """
    case_id = str(case.get("case_id", "unknown"))
    after_end = (case.get("after_window") or {}).get("end")
    origin = str(case.get("origin", "unknown"))
    metrics = case.get("metrics_snapshot") or {}
    area_ha = case.get("changed_area_ha")
    coverage = case.get("valid_coverage_fraction")
    boundary = case.get("boundary") or {}
    overlays: list[dict[str, Any]] = list(metrics.get("receptor_overlays") or [])
    persistence: dict[str, Any] = dict(metrics.get("persistence") or {})
    field_obs = field_observations or []
    source_ids = ["S2-L2A-EARTHSEARCH"] if origin == "observed_public" else []
    is_synth = origin == "synthetic_demo"

    def _has_obs(*types: str) -> dict[str, Any] | None:
        wanted = set(types)
        return next((o for o in field_obs if o.get("observation_type") in wanted), None)

    def _metric_status(val: Any) -> str:
        if val is None:
            return "unknown"
        return "synthetic" if is_synth else "known"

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
            "status": _metric_status(area_ha),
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
            "status": _metric_status(metrics.get("mean_delta_ndvi")),
            "uncertainty": "Seasonal phenology and moisture affect NDVI.",
            "interpretation_limit": "Greenness decrease does not distinguish mining, harvest, drought, or construction.",
        },
    ]

    # Additional spectral deltas when produced by the analysis pipeline.
    for key, label, receptor, limit in (
        (
            "mean_delta_nbr",
            "Mean delta NBR (burn/disturbance proxy)",
            "vegetation_and_habitat",
            "NBR decline may reflect fire, drought, clearing, or soil exposure; not cause attribution.",
        ),
        (
            "mean_delta_bsi",
            "Mean delta BSI (bare-soil exposure proxy)",
            "soil_and_erosion",
            "Bare-soil index increase is NOT a confirmed mine classifier or erosion-rate measurement.",
        ),
        (
            "mean_delta_ndmi",
            "Mean delta NDMI (canopy moisture proxy)",
            "vegetation_and_habitat",
            "Moisture proxy fluctuates with rainfall and season; not a drought or toxicity diagnosis.",
        ),
    ):
        val = metrics.get(key)
        if val is not None:
            features.append(
                {
                    "feature_id": f"{case_id}-{key.replace('mean_', '').replace('_', '-')}",
                    "receptor": receptor,
                    "name": label,
                    "value": val,
                    "unit": "index_delta",
                    "method": "Matched-season epoch difference on both-epochs-valid pixels",
                    "source_ids": source_ids,
                    "observed_date": after_end,
                    "status": _metric_status(val),
                    "uncertainty": "20 m SWIR resolution; sensitive to moisture and residual haze.",
                    "interpretation_limit": limit,
                }
            )

    # Temporal persistence context (multi-epoch follow-up confirmation).
    p_status = persistence.get("status") or case.get("persistence_status") or "unavailable_single_pair"
    if p_status not in {"unavailable_single_pair", "unavailable"}:
        pers_px = persistence.get("persistent_pixels")
        trans_px = persistence.get("transient_pixels")
        pers_val: str | float | None = (
            f"{p_status} (persistent={pers_px} px, transient={trans_px} px)"
            if pers_px is not None or trans_px is not None
            else str(p_status)
        )
        features.append(
            {
                "feature_id": f"{case_id}-persistence",
                "receptor": "vegetation_and_habitat",
                "name": "Temporal persistence across follow-up epoch",
                "value": pers_val,
                "unit": "persistence_class",
                "method": "Matched-season follow-up persistence screening",
                "source_ids": source_ids,
                "observed_date": persistence.get("followup_date") or after_end,
                "status": "synthetic" if is_synth else "known",
                "uncertainty": (
                    f"Follow-up valid coverage={persistence.get('followup_coverage_fraction')}"
                    if persistence.get("followup_coverage_fraction") is not None
                    else "Follow-up cloud coverage affects persistence certainty."
                ),
                "interpretation_limit": "Persistence separates lasting spectral change from transient noise; still not legal proof.",
            }
        )
    else:
        features.append(
            {
                "feature_id": f"{case_id}-persistence",
                "receptor": "vegetation_and_habitat",
                "name": "Temporal persistence across follow-up epoch",
                "value": str(p_status),
                "unit": None,
                "method": "No comparable follow-up matched-season acquisition available",
                "source_ids": [],
                "observed_date": None,
                "status": "unknown",
                "uncertainty": "Single image pair cannot separate transient clearing from persistent change.",
                "interpretation_limit": "Temporal confirmation unavailable; schedule next clear matched-season acquisition.",
            }
        )

    # Observation quality coverage.
    features.append(
        {
            "feature_id": f"{case_id}-coverage",
            "receptor": "observation_quality",
            "name": "Both-epochs valid observation coverage",
            "value": round(float(coverage) * 100.0, 2) if coverage is not None else None,
            "unit": "%",
            "method": "SCL cloud/shadow/nodata mask with pixel dilation",
            "source_ids": source_ids,
            "observed_date": after_end,
            "status": "known" if coverage is not None else "unknown",
            "uncertainty": "Residual sub-pixel cloud or haze may remain.",
            "interpretation_limit": "Coverage measures usable pixels, NOT model accuracy.",
        }
    )

    # Soil / terrain / chemistry context + field lab check.
    lab_obs = _has_obs("lab_chemistry")
    eng_obs = _has_obs("engineering_review")
    if lab_obs or eng_obs:
        parts = []
        if lab_obs:
            parts.append(f"lab_chemistry ({lab_obs.get('verification_status', 'pending_review')})")
        if eng_obs:
            parts.append(f"engineering_review ({eng_obs.get('verification_status', 'pending_review')})")
        features.append(
            {
                "feature_id": f"{case_id}-soil-dem",
                "receptor": "soil_and_erosion",
                "name": "Slope / DSM & site soil chemistry",
                "value": "; ".join(parts),
                "unit": None,
                "method": "Authorized field/lab record submitted (requires verification status check)",
                "source_ids": ["COPERNICUS-DEM-GLO30", "SOILGRIDS-250M"],
                "observed_date": (lab_obs or eng_obs or {}).get("observed_at"),
                "status": (
                    "known"
                    if (lab_obs or eng_obs or {}).get("verification_status") == "verified"
                    else "stale"
                ),
                "uncertainty": "Field/lab record verification must be confirmed before remediation design.",
                "interpretation_limit": "30 m DSM is not a slope-stability survey; 250 m SoilGrids cannot determine site pollutants.",
            }
        )
    else:
        features.append(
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
            }
        )

    # Reference ecosystem field check.
    ref_obs = _has_obs("reference_ecosystem")
    if ref_obs:
        features.append(
            {
                "feature_id": f"{case_id}-ref-eco",
                "receptor": "vegetation_and_habitat",
                "name": "Local reference ecosystem baseline",
                "value": ref_obs.get("notes") or ref_obs.get("method") or "recorded",
                "unit": None,
                "method": str(ref_obs.get("method", "field_observation")),
                "source_ids": ["SER-2026"],
                "observed_date": ref_obs.get("observed_at"),
                "status": "synthetic" if is_synth and ref_obs.get("data_origin") == "synthetic_demo" else "known",
                "uncertainty": f"Observation verification_status={ref_obs.get('verification_status', 'pending_review')}.",
                "interpretation_limit": "Reference ecosystem supports planning options; species selection still requires local ecologist approval.",
            }
        )
    else:
        features.append(
            {
                "feature_id": f"{case_id}-ref-eco",
                "receptor": "vegetation_and_habitat",
                "name": "Local reference ecosystem baseline",
                "value": None,
                "unit": None,
                "method": "No verified local reference-ecosystem observation attached",
                "source_ids": ["SER-2026"],
                "observed_date": None,
                "status": "unknown",
                "uncertainty": "High — planting trees in non-forest grasslands/wetlands may cause ecological harm.",
                "interpretation_limit": "Species/planting prescriptions remain blocked until reference habitat is confirmed.",
            }
        )

    # Hydrology & receptor overlay screening (consume real/synthetic overlays when present!).
    water_overlays = [
        o
        for o in overlays
        if str(o.get("category") or o.get("layer_type") or o.get("receptor") or "").lower()
        in {"watercourse", "hydrology", "river", "waterbody", "wetland"}
        or "stream" in str(o.get("layer_id", "")).lower()
        or "water" in str(o.get("layer_id", "")).lower()
    ]
    if water_overlays:
        for idx, ov in enumerate(water_overlays):
            dist_m = ov.get("distance_m")
            if dist_m is None:
                dist_m = ov.get("min_distance_m")
            ov_synth = bool(ov.get("synthetic")) or is_synth
            ov_sid = [str(ov["source_id"])] if ov.get("source_id") else []
            features.append(
                {
                    "feature_id": f"{case_id}-hydro-{idx + 1}",
                    "receptor": "hydrology",
                    "name": f"Proximity to mapped watercourse ({ov.get('layer_id', 'water_layer')})",
                    "value": round(float(dist_m), 1) if dist_m is not None else ov.get("status", "overlay_present"),
                    "unit": "m" if dist_m is not None else None,
                    "method": f"Projected distance/overlap overlay ({ov.get('measurement_crs') or case.get('measurement_crs')})",
                    "source_ids": ov_sid,
                    "observed_date": ov.get("as_of"),
                    "status": "synthetic" if ov_synth else ("known" if dist_m is not None else "unknown"),
                    "uncertainty": "Mapped channel position may shift seasonally; redistribution flag preserved.",
                    "interpretation_limit": "Proximity suggests investigation context only — NOT chemical water quality, runoff proof, or contamination.",
                }
            )
    else:
        features.append(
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
            }
        )

    # Non-water sensitive/protected receptor overlays (if present in metrics_snapshot).
    other_overlays = [o for o in overlays if o not in water_overlays]
    for idx, ov in enumerate(other_overlays):
        dist_m = ov.get("distance_m")
        if dist_m is None:
            dist_m = ov.get("min_distance_m")
        ov_synth = bool(ov.get("synthetic")) or is_synth
        ov_sid = [str(ov["source_id"])] if ov.get("source_id") else []
        features.append(
            {
                "feature_id": f"{case_id}-receptor-{idx + 1}",
                "receptor": "protected_and_tenure",
                "name": f"Receptor overlay ({ov.get('layer_id', 'context_layer')})",
                "value": round(float(dist_m), 1) if dist_m is not None else ov.get("status", "overlay_present"),
                "unit": "m" if dist_m is not None else None,
                "method": f"Projected overlay ({ov.get('measurement_crs') or case.get('measurement_crs')})",
                "source_ids": ov_sid,
                "observed_date": ov.get("as_of"),
                "status": "synthetic" if ov_synth else ("known" if dist_m is not None else "unknown"),
                "uncertainty": "Layer date, licensing, and boundary precision must be verified.",
                "interpretation_limit": "Spatial overlay is NOT an unauthorized-access or legal determination.",
            }
        )

    # Permit / concession boundary overlay.
    features.append(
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
        }
    )

    # Human, livelihood, access & stakeholder context.
    stakeholder_obs = _has_obs("stakeholder_consultation", "land_access_permission")
    features.append(
        {
            "feature_id": f"{case_id}-livelihood",
            "receptor": "human_and_livelihood",
            "name": "Stakeholder consultation & land access permission",
            "value": stakeholder_obs.get("method") if stakeholder_obs else None,
            "unit": None,
            "method": (
                "Authorized stakeholder/access record submitted (verify consent scope)"
                if stakeholder_obs
                else "Requires authorized field report and informed consent"
            ),
            "source_ids": [],
            "observed_date": stakeholder_obs.get("observed_at") if stakeholder_obs else None,
            "status": (
                "known"
                if stakeholder_obs and stakeholder_obs.get("verification_status") == "verified"
                else ("stale" if stakeholder_obs else "unknown")
            ),
            "uncertainty": "Missing or unverified community/access confirmation.",
            "interpretation_limit": "No household PII stored or inferred from satellite imagery.",
        }
    )

    # Out-of-P0-scope receptor disclosure (waste / carbon).
    features.append(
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
        }
    )
    return features


def summarize_missing_checks(
    features: list[dict[str, Any]],
    case: dict[str, Any],
    field_observations: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Build an ordered 'What must be checked next' checklist from unknowns and gaps."""
    obs_types = {str(o.get("observation_type")) for o in (field_observations or [])}
    checks: list[dict[str, str]] = []

    if case.get("review_state") != "reviewed_disturbance":
        checks.append(
            {
                "item": "Complete human review of candidate change before physical planning",
                "receptor": "investigation_workflow",
                "priority": "high",
                "responsible_role": "analyst / ecology specialist",
                "reason": f"Current review state is '{case.get('review_state', 'candidate')}'.",
            }
        )

    cov = case.get("valid_coverage_fraction")
    if cov is None or float(cov) < 0.50:
        checks.append(
            {
                "item": "Acquire cloud-free matched-season observation (coverage >= 50%)",
                "receptor": "observation_quality",
                "priority": "high",
                "responsible_role": "analyst / geospatial team",
                "reason": "Current usable pixel coverage is missing or below demo threshold.",
            }
        )

    if not (obs_types & {"site_condition", "field_survey", "reference_ecosystem"}):
        checks.append(
            {
                "item": "Record authorized field condition survey and safety clearance",
                "receptor": "vegetation_and_habitat",
                "priority": "high",
                "responsible_role": "authorized field assessment team",
                "reason": "No field verification record attached yet.",
            }
        )

    if "reference_ecosystem" not in obs_types:
        checks.append(
            {
                "item": "Confirm local reference ecosystem before habitat/planting recommendations",
                "receptor": "vegetation_and_habitat",
                "priority": "high",
                "responsible_role": "environmental specialist",
                "reason": "Reference ecosystem missing; avoid inappropriate planting prescriptions.",
            }
        )

    boundary_status = (case.get("boundary") or {}).get("status", "unavailable")
    if boundary_status in {"unavailable", "synthetic_demo", "stale_or_uncertain"}:
        checks.append(
            {
                "item": "Obtain dated authoritative permit/lease/tenure boundary",
                "receptor": "protected_and_tenure",
                "priority": "medium",
                "responsible_role": "land manager / authorized reviewer",
                "reason": f"Current boundary status is '{boundary_status}'.",
            }
        )

    if not (obs_types & {"land_access_permission", "stakeholder_consultation"}):
        checks.append(
            {
                "item": "Confirm land access permissions and stakeholder consultation scope",
                "receptor": "human_and_livelihood",
                "priority": "medium",
                "responsible_role": "land manager / field coordinator",
                "reason": "Access permission and affected-party input not yet documented.",
            }
        )

    if case.get("candidate_type") in {"water_disturbance", "waste_site_candidate"} and "lab_chemistry" not in obs_types:
        checks.append(
            {
                "item": "Commission accredited laboratory sampling before remediation claims",
                "receptor": "hydrology" if case.get("candidate_type") == "water_disturbance" else "waste_and_carbon",
                "priority": "high",
                "responsible_role": "qualified hydrology/waste lab specialist",
                "reason": "Optical imagery cannot measure chemical pollutants or toxicity.",
            }
        )

    if case.get("candidate_type") == "mine_candidate" and "engineering_review" not in obs_types:
        checks.append(
            {
                "item": "Refer site for geotechnical stability & mine-closure applicability review",
                "receptor": "soil_and_erosion",
                "priority": "high",
                "responsible_role": "qualified mining/closure specialist",
                "reason": "Software does not generate slope, drainage, or closure engineering designs.",
            }
        )

    # Also capture any receptor feature marked unknown that wasn't already summarized.
    for feat in features:
        if feat.get("status") == "unknown" and feat.get("feature_id", "").endswith("-persistence"):
            checks.append(
                {
                    "item": "Add matched-season follow-up imagery for persistence confirmation",
                    "receptor": "vegetation_and_habitat",
                    "priority": "medium",
                    "responsible_role": "monitoring team / analyst",
                    "reason": "Single image pair cannot confirm persistent disturbance.",
                }
            )
    return checks


def summarize_impact_counts(features: list[dict[str, Any]]) -> dict[str, int]:
    """Return truthful counts of receptor feature availability statuses."""
    counts = {"known": 0, "unknown": 0, "synthetic": 0, "stale": 0, "not_applicable": 0}
    for f in features:
        st = str(f.get("status", "unknown"))
        counts[st] = counts.get(st, 0) + 1
    return counts
