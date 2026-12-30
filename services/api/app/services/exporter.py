"""Evidence bundle export & verification service."""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Any

from app.config import Settings
from app.repositories.db import TerraShieldRepository
from evidence.manifest.builder import (
    build_manifest,
    canonical_json_bytes,
    write_evidence_bundle,
)
from evidence.report.pdf import generate_summary_html, generate_summary_pdf
from evidence.sign.ed25519 import sign_manifest_bytes
from restoration.impact.features import build_impact_features


def _safe_git_commit() -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        return out or None
    except Exception:  # noqa: BLE001
        return None


def export_case_evidence_bundle(
    *,
    case_id: str,
    settings: Settings,
    repo: TerraShieldRepository,
    actor_id: str,
    actor_role: str,
) -> dict[str, Any]:
    case = repo.get_case(case_id)
    if not case:
        raise KeyError("Case not found")

    bundle_id = f"BND-{uuid.uuid4().hex[:10].upper()}"
    export_dir = settings.resolve_path(settings.runtime_export_dir) / bundle_id
    export_dir.mkdir(parents=True, exist_ok=True)

    reviews = repo.list_reviews(case_id)
    context_features = build_impact_features(case)
    rec_sets = repo.list_recommendation_sets(case_id)
    recommendations = rec_sets[0].get("recommendations", []) if rec_sets else []
    plans = repo.list_plans(case_id=case_id)
    plan_summary = plans[0] if plans else None
    audit_events = repo.list_audit_events(entity_id=case_id)
    artifacts = repo.list_artifacts(case_id=case_id)

    payload_files: list[tuple[str, Path, str]] = []

    existing_gj = next((a for a in artifacts if a["kind"] == "change_geojson"), None)
    if existing_gj and Path(existing_gj["storage_path"]).exists():
        gj_path = Path(existing_gj["storage_path"])
    else:
        gj_path = export_dir / "change.geojson"
        fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": case.get("geometry"),
                    "properties": {
                        "case_id": case_id,
                        "area_ha": case.get("changed_area_ha"),
                        "origin": case.get("origin"),
                        "boundary_status": (case.get("boundary") or {}).get("status"),
                    },
                }
            ],
        }
        gj_path.write_text(json.dumps(fc, indent=2), encoding="utf-8")
    payload_files.append(("change.geojson", gj_path, "application/geo+json"))

    preview_for_pdf: list[tuple[str, Path]] = []
    for kind, label, rel_name in [
        ("before_rgb", "Before (RGB stretched)", "previews/before_rgb.png"),
        ("after_rgb", "After (RGB stretched)", "previews/after_rgb.png"),
        ("delta_ndvi", "Delta NDVI", "previews/delta_ndvi.png"),
        ("change_mask_png", "Candidate Change Mask", "previews/change_mask.png"),
        ("quality_mask_png", "Pixel Quality / Cloud Mask", "previews/quality_mask.png"),
    ]:
        art = next((a for a in artifacts if a["kind"] == kind), None)
        if art and Path(art["storage_path"]).exists():
            p = Path(art["storage_path"])
            payload_files.append((rel_name, p, "image/png"))
            if kind in {"before_rgb", "after_rgb", "delta_ndvi"}:
                preview_for_pdf.append((label, p))

    readme_path = export_dir / "README.txt"
    readme_path.write_text(
        f"TerraShield 2.0 Evidence Bundle\n"
        f"Bundle ID: {bundle_id}\n"
        f"Case ID: {case_id} (revision {case['revision']})\n"
        f"Data Origin: {case['origin']}\n"
        f"Review State: {case['review_state']}\n"
        f"Persistence Status: {case.get('persistence_status', 'unknown')}\n\n"
        f"DISCLAIMER: This bundle documents land-cover change screening results and review\n"
        f"history for human decision support. It is NOT proof of illegality or environmental crime.\n"
        f"SHA-256 verification confirms byte integrity relative to manifest.json only.\n",
        encoding="utf-8",
    )
    payload_files.append(("README.txt", readme_path, "text/plain"))

    html_path = generate_summary_html(
        case, context_features, recommendations, reviews, plan_summary, export_dir / "summary.html"
    )
    payload_files.append(("summary.html", html_path, "text/html"))

    pdf_path = generate_summary_pdf(
        case,
        context_features,
        recommendations,
        reviews,
        plan_summary,
        export_dir / "summary.pdf",
        preview_images=preview_for_pdf,
    )
    payload_files.append(("summary.pdf", pdf_path, "application/pdf"))

    source_items = [
        {"provider": "local_manifest_or_earth_search", "item_id": sid}
        for sid in case.get("source_scene_ids", [])
    ]
    manifest = build_manifest(
        case_id=case_id,
        case_revision=int(case["revision"]),
        data_origin=str(case["origin"]),
        analysis_job_id=str(case["analysis_job_id"]),
        source_items=source_items,
        analysis_parameters=case.get("metrics_snapshot", {}),
        algorithm_version=str(case.get("algorithm_version", "baseline-v1")),
        model_id=case.get("model_id"),
        crs=case.get("measurement_crs"),
        resolution_m=float(case.get("effective_grid_resolution_m", 20)),
        valid_coverage_fraction=case.get("valid_coverage_fraction"),
        review_state=str(case["review_state"]),
        audit_event_ids=[e["event_id"] for e in audit_events],
        files=payload_files,
        code_commit=_safe_git_commit(),
    )

    sig_meta = None
    if settings.evidence_signing_enabled and settings.evidence_signing_key_path:
        key_path = settings.resolve_path(settings.evidence_signing_key_path)
        if key_path.exists():
            sig_meta = sign_manifest_bytes(canonical_json_bytes(manifest), key_path)

    zip_path = export_dir / f"{bundle_id}.zip"
    bundle_sha, bundle_bytes, manifest_sha = write_evidence_bundle(
        zip_path, manifest, payload_files, signature_metadata=sig_meta
    )

    art_id = f"ART-{uuid.uuid4().hex[:10].upper()}"
    repo.save_artifact(
        {
            "artifact_id": art_id,
            "kind": "evidence_bundle_zip",
            "case_id": case_id,
            "job_id": case["analysis_job_id"],
            "filename": zip_path.name,
            "storage_path": str(zip_path),
            "mime_type": "application/zip",
            "bytes_size": bundle_bytes,
            "sha256": bundle_sha,
            "crs": case.get("measurement_crs"),
            "resolution_m": float(case.get("effective_grid_resolution_m", 20)),
            "data_origin": str(case["origin"]),
            "source_refs": case.get("source_scene_ids", []),
            "license": "Contains derived outputs; source terms apply",
        }
    )

    bundle = repo.save_bundle(
        {
            "bundle_id": bundle_id,
            "case_id": case_id,
            "case_revision": int(case["revision"]),
            "data_origin": str(case["origin"]),
            "artifact_id": art_id,
            "manifest_sha256": manifest_sha,
            "signature_present": sig_meta is not None,
            "signature_key_id": sig_meta.get("key_id") if sig_meta else None,
            "verification_status": "not_checked",
            "file_count": len(payload_files),
        },
        actor_id=actor_id,
        actor_role=actor_role,
    )
    return bundle
