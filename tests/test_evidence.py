"""Evidence manifest integrity, tamper detection, zip-safety, and audit chain tests."""

from __future__ import annotations

import zipfile
from pathlib import Path

from evidence.audit.chain import compute_event_hashes, verify_audit_chain
from evidence.manifest.builder import (
    build_manifest,
    canonical_json_bytes,
    is_safe_archive_path,
    verify_evidence_bundle,
    write_evidence_bundle,
)


def test_canonical_json_deterministic():
    assert canonical_json_bytes({"b": 1, "a": [2, 3]}) == canonical_json_bytes({"a": [2, 3], "b": 1})


def test_evidence_bundle_passes_then_fails_on_tamper_and_traversal(tmp_path: Path):
    f1 = tmp_path / "README.txt"
    f1.write_text("TerraShield integrity test.", encoding="utf-8")
    f2 = tmp_path / "change.geojson"
    f2.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")

    files = [("README.txt", f1, "text/plain"), ("change.geojson", f2, "application/geo+json")]
    manifest = build_manifest(
        case_id="TS-EV-1",
        case_revision=1,
        data_origin="synthetic_demo",
        analysis_job_id="job-1",
        source_items=[{"provider": "local_demo", "item_id": "SYNTH-1"}],
        analysis_parameters={"res": 20},
        algorithm_version="baseline-v1",
        model_id="spectral-baseline-screen",
        crs="EPSG:32644",
        resolution_m=20.0,
        valid_coverage_fraction=0.95,
        review_state="candidate",
        audit_event_ids=["AUD-1"],
        files=files,
    )
    bundle_zip = tmp_path / "bundle.zip"
    _, _, manifest_sha = write_evidence_bundle(bundle_zip, manifest, files)

    ok = verify_evidence_bundle(bundle_zip, expected_manifest_sha256=manifest_sha)
    assert ok["verified"] is True
    assert ok["checked_files"] == 2

    # Tamper with README.txt inside a copy
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle_zip, "r") as zin, zipfile.ZipFile(tampered, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "README.txt":
                data = b"ALTERED BYTES"
            zout.writestr(item, data)
    fail = verify_evidence_bundle(tampered, expected_manifest_sha256=manifest_sha)
    assert fail["verified"] is False
    assert "README.txt" in fail["mismatched_files"]

    # Duplicate entry zip rejected
    dup_zip = tmp_path / "dup.zip"
    with zipfile.ZipFile(bundle_zip, "r") as zin, zipfile.ZipFile(dup_zip, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("README.txt", b"shadow")
    dup_res = verify_evidence_bundle(dup_zip)
    assert dup_res["verified"] is False
    assert any("duplicate_entry" in r for r in dup_res["rejected_paths"])

    # Path traversal checks
    assert is_safe_archive_path("previews/before_rgb.png") is True
    assert is_safe_archive_path("../evil.txt") is False
    assert is_safe_archive_path("/etc/passwd") is False
    assert is_safe_archive_path("C:\\windows\\win.ini") is False


def test_audit_hash_chain_detects_modification():
    p1, h1 = compute_event_hashes(
        entity_type="case",
        entity_id="TS-1",
        entity_version=1,
        actor_id="demo-analyst",
        actor_role="analyst",
        action="created",
        previous_state=None,
        new_state="candidate",
        reason=None,
        payload={"a": 1},
        previous_event_hash=None,
        created_at_iso="2026-12-30T10:00:00Z",
    )
    p2, h2 = compute_event_hashes(
        entity_type="case",
        entity_id="TS-1",
        entity_version=2,
        actor_id="demo-analyst",
        actor_role="analyst",
        action="reviewed",
        previous_state="candidate",
        new_state="under_review",
        reason="Checking imagery",
        payload={"b": 2},
        previous_event_hash=h1,
        created_at_iso="2026-12-30T10:05:00Z",
    )
    events = [
        {
            "entity_type": "case", "entity_id": "TS-1", "entity_version": 1,
            "actor_id": "demo-analyst", "actor_role": "analyst", "action": "created",
            "previous_state": None, "new_state": "candidate", "reason": None,
            "payload_sha256": p1, "previous_event_hash": None, "event_hash": h1,
            "created_at": "2026-12-30T10:00:00Z",
        },
        {
            "entity_type": "case", "entity_id": "TS-1", "entity_version": 2,
            "actor_id": "demo-analyst", "actor_role": "analyst", "action": "reviewed",
            "previous_state": "candidate", "new_state": "under_review", "reason": "Checking imagery",
            "payload_sha256": p2, "previous_event_hash": h1, "event_hash": h2,
            "created_at": "2026-12-30T10:05:00Z",
        },
    ]
    valid, idx = verify_audit_chain(events)
    assert valid is True and idx is None

    events[0]["reason"] = "tampered"
    valid2, idx2 = verify_audit_chain(events)
    assert valid2 is False and idx2 == 0
