"""Final QA 10-step offline acceptance demo & security/evidence-integrity suite (Master Brief §15.5)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from app.config import Settings, get_settings
from app.main import create_app
from fastapi.testclient import TestClient

from evidence.manifest.builder import verify_evidence_bundle

ROOT = Path(__file__).resolve().parents[1]


def _wait_job(client: TestClient, job_id: str, role: str = "analyst") -> dict:
    job: dict = {}
    for _ in range(120):
        resp = client.get(f"/api/v1/analyses/{job_id}", headers={"X-Demo-Role": role})
        assert resp.status_code == 200
        job = resp.json()
        if job["status"] in {"succeeded", "failed", "cancelled"}:
            return job
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish in time: {job}")


def test_full_10_step_offline_acceptance_demo_and_tamper_cli(tmp_path: Path):
    data_dir = ROOT / "data"
    cfg = Settings(
        app_env="testing",
        app_mode="offline_demo",
        database_url=f"sqlite:///{(tmp_path / 'qa_acceptance.db').as_posix()}",
        data_root=str(data_dir),
        demo_manifest_path=str(data_dir / "demo" / "manifest.json"),
        runtime_export_dir=str(tmp_path / "exports"),
        demo_auth_enabled=True,
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg

    with TestClient(app) as client:
        # Step 1: Health, ready, truthful config, sources, all 3 demo sites
        health = client.get("/health", headers={"X-Request-ID": 'bad"\nInjected: yes'})
        assert health.status_code == 200
        assert health.json()["version"] == "1.0.0"
        assert "\n" not in health.headers["X-Request-ID"]
        assert '"' not in health.headers["X-Request-ID"]

        ready = client.get("/ready").json()
        assert ready["status"] == "ready"
        assert ready["demo_sites_count"] == 4
        assert ready["rules_loaded"] == 11
        assert "002_backend_security_sqlite" in ready["migrations_applied"]

        pub = client.get("/api/v1/config/public").json()
        assert pub["recommendation_mode"] == "rules_plus_bm25"
        assert pub["ml_status"]["is_trained_model"] is False
        assert pub["ml_status"]["calibrated"] is False
        assert pub["llm_enabled"] is False

        sites = {s["site_id"]: s for s in client.get("/api/v1/demo/sites").json()}
        public = sites.pop("singrauli-s2")
        assert public["data_origin"] == "observed_public"
        assert set(sites) == {
            "toy-grid-demo",
            "synth-forest-persistence-demo",
            "synth-hard-negative-demo",
        }
        assert all(s["data_origin"] == "synthetic_demo" for s in sites.values())

        # Step 2: Scene search for all 3 fixtures
        for s in sites.values():
            sr = client.post(
                "/api/v1/scenes/search",
                headers={"X-Demo-Role": "analyst"},
                json={
                    "aoi": s["aoi_geojson"],
                    "before": s["recommended_before"],
                    "after": s["recommended_after"],
                    "provider": "local_demo",
                    "max_cloud_percent": 100.0,
                },
            )
            assert sr.status_code == 200
            assert len(sr.json()["before_scenes"]) >= 1
            assert len(sr.json()["after_scenes"]) >= 1

        # Step 3 & 4: Run analysis on toy-grid-demo -> exact 0.16 ha + PNGs + headers
        toy = sites["toy-grid-demo"]
        toy_job_id = client.post(
            "/api/v1/analyses",
            headers={"X-Demo-Role": "analyst"},
            json={
                "aoi": toy["aoi_geojson"],
                "before": toy["recommended_before"],
                "after": toy["recommended_after"],
                "provider": "local_demo",
                "analysis_types": ["mine_candidate"],
            },
        ).json()["job_id"]
        toy_job = _wait_job(client, toy_job_id)
        assert toy_job["status"] == "succeeded"
        toy_case_id = toy_job["case_ids"][0]
        toy_case = client.get(f"/api/v1/cases/{toy_case_id}", headers={"X-Demo-Role": "analyst"}).json()
        assert toy_case["changed_area_ha"] == pytest.approx(0.16)
        assert toy_case["boundary"]["status"] == "synthetic_demo"
        assert toy_case["metrics_snapshot"]["overlay_bounds_wgs84"]

        toy_ev = client.get(f"/api/v1/cases/{toy_case_id}/evidence", headers={"X-Demo-Role": "analyst"}).json()
        png_art = next(a for a in toy_ev["artifacts"] if a["kind"] == "quality_mask_png")
        dl = client.get(png_art["download_url"], headers={"X-Demo-Role": "analyst"})
        assert dl.status_code == 200
        assert dl.content.startswith(b"\x89PNG\r\n\x1a\n")
        assert dl.headers["x-content-type-options"] == "nosniff"
        assert "attachment" in dl.headers["content-disposition"]
        assert "no-store" in dl.headers["cache-control"]

        # Step 5: Hard-negative & forest persistence fixtures
        hn = sites["synth-hard-negative-demo"]
        hn_job = _wait_job(
            client,
            client.post(
                "/api/v1/analyses",
                headers={"X-Demo-Role": "analyst"},
                json={
                    "aoi": hn["aoi_geojson"],
                    "before": hn["recommended_before"],
                    "after": hn["recommended_after"],
                    "provider": "local_demo",
                    "analysis_types": ["mine_candidate", "forest_disturbance"],
                },
            ).json()["job_id"],
        )
        assert hn_job["status"] == "succeeded"
        assert len(hn_job["case_ids"]) == 0  # Water/shadow/cloud excluded (no false positives)

        forest = sites["synth-forest-persistence-demo"]
        for_job = _wait_job(
            client,
            client.post(
                "/api/v1/analyses",
                headers={"X-Demo-Role": "analyst"},
                json={
                    "aoi": forest["aoi_geojson"],
                    "before": forest["recommended_before"],
                    "after": forest["recommended_after"],
                    "provider": "local_demo",
                    "analysis_types": ["forest_disturbance"],
                },
            ).json()["job_id"],
        )
        assert for_job["status"] == "succeeded"
        for_case_id = for_job["case_ids"][0]
        for_ctx = client.get(f"/api/v1/cases/{for_case_id}/context", headers={"X-Demo-Role": "analyst"}).json()
        assert for_ctx["persistence"]["status"] == "persistent_disturbance"
        assert any(o["layer_id"] == "SYNTH-STREAM-01" for o in for_ctx["receptor_overlays"])

        # Step 6: RBAC, review workflow, 409 conflict & evidence export + CLI tamper fail
        assert client.post(
            f"/api/v1/cases/{toy_case_id}/review",
            headers={"X-Demo-Role": "demo_viewer"},
            json={"expected_revision": 1, "target_state": "under_review", "reason": "Blocked"},
        ).status_code == 403
        assert client.get(
            f"/api/v1/cases/{toy_case_id}/audit", headers={"X-Demo-Role": "demo_viewer"}
        ).status_code == 403

        r1 = client.post(
            f"/api/v1/cases/{toy_case_id}/review",
            headers={"X-Demo-Role": "analyst"},
            json={"expected_revision": 1, "target_state": "under_review", "reason": "QA step 1"},
        )
        assert r1.status_code == 200
        assert client.post(
            f"/api/v1/cases/{toy_case_id}/review",
            headers={"X-Demo-Role": "analyst"},
            json={"expected_revision": 1, "target_state": "reviewed_disturbance", "reason": "Stale"},
        ).status_code == 409
        r2 = client.post(
            f"/api/v1/cases/{toy_case_id}/review",
            headers={"X-Demo-Role": "ecology_specialist"},
            json={"expected_revision": 2, "target_state": "reviewed_disturbance", "reason": "Accepted physical pixels"},
        )
        assert r2.status_code == 200

        bundle = client.post(
            f"/api/v1/cases/{toy_case_id}/exports", headers={"X-Demo-Role": "analyst"}
        ).json()
        good_zip = tmp_path / f"{bundle['bundle_id']}.zip"
        good_zip.write_bytes(
            client.get(bundle["download_url"], headers={"X-Demo-Role": "analyst"}).content
        )
        assert client.post(
            f"/api/v1/evidence/{bundle['bundle_id']}/verify", headers={"X-Demo-Role": "analyst"}
        ).json()["verified"] is True

        # CLI passes on intact bundle
        cli_ok = subprocess.run(
            [sys.executable, "-m", "evidence.verify_cli", str(good_zip)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert cli_ok.returncode == 0
        assert json.loads(cli_ok.stdout)["verified"] is True

        # Tamper a copy and confirm BOTH CLI and verify-upload fail
        tampered_zip = tmp_path / "tampered.zip"
        with zipfile.ZipFile(good_zip, "r") as zin, zipfile.ZipFile(tampered_zip, "w") as zout:
            for info in zin.infolist():
                raw = zin.read(info.filename)
                if info.filename == "README.txt":
                    raw = raw + b"\nTAMPERED_BYTE"
                zout.writestr(info, raw)

        cli_bad = subprocess.run(
            [sys.executable, "-m", "evidence.verify_cli", str(tampered_zip)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert cli_bad.returncode == 1
        assert json.loads(cli_bad.stdout)["verified"] is False
        assert "README.txt" in json.loads(cli_bad.stdout)["mismatched_files"]

        up_bad = client.post(
            "/api/v1/evidence/verify-upload",
            headers={"X-Demo-Role": "analyst"},
            files={"file": ("tampered.zip", tampered_zip.read_bytes(), "application/zip")},
        )
        assert up_bad.status_code == 200
        assert up_bad.json()["verified"] is False

        # Step 7: Recommendations (7 gates) + MCDA compare
        rec_set = client.post(
            f"/api/v1/cases/{toy_case_id}/recommendations",
            headers={"X-Demo-Role": "analyst"},
            json={"include_hypothetical_scores": True},
        ).json()
        assert len(rec_set["gate_trace"]) == 7
        assert rec_set["rag_metadata"]["enabled"] is False

        # Step 8: Draft plan -> blocked tasks remain blocked on approval
        plan = client.post(
            f"/api/v1/cases/{toy_case_id}/plans",
            headers={"X-Demo-Role": "analyst"},
            json={"title": "QA Plan", "objectives": "Verify and monitor baseline."},
        ).json()
        assert any(t["status"] == "blocked" for t in plan["tasks"])
        task = plan["tasks"][0]
        assert client.get(
            f"/api/v1/plans/{plan['plan_id']}", headers={"X-Demo-Role": "demo_viewer"}
        ).status_code == 200
        assert client.patch(
            "/api/v1/tasks/nonexistent",
            headers={"X-Demo-Role": "demo_viewer"},
            json={"expected_revision": 1},
        ).status_code == 403
        edited = client.patch(
            f"/api/v1/tasks/{task['task_id']}",
            headers={"X-Demo-Role": "land_manager"},
            json={"expected_revision": task["revision"], "owner_name": "Demo recovery team"},
        )
        assert edited.status_code == 200
        assert edited.json()["owner_name"] == "Demo recovery team"
        assert edited.json()["revision"] == task["revision"] + 1
        assert client.post(
            f"/api/v1/plans/{plan['plan_id']}/review",
            headers={"X-Demo-Role": "ecology_specialist"},
            json={"expected_revision": 1, "decision": "approve", "reason": "No prereqs", "prerequisites_verified": False},
        ).status_code == 409
        approved = client.post(
            f"/api/v1/plans/{plan['plan_id']}/review",
            headers={"X-Demo-Role": "ecology_specialist"},
            json={"expected_revision": 1, "decision": "approve", "reason": "Prereqs ok", "prerequisites_verified": True},
        ).json()
        assert approved["status"] == "approved"
        assert any(t["status"] == "blocked" for t in approved["tasks"])

        # Step 9: Monitoring recurrence + duplicate suppression + reopening moves case to under_review
        ndvi_ind = next(i for i in approved["indicators"] if i["unit"] == "ndvi_unitless")
        obs1 = client.post(
            f"/api/v1/plans/{plan['plan_id']}/monitoring/observations",
            headers={"X-Demo-Role": "analyst"},
            json={
                "indicator_id": ndvi_ind["indicator_id"],
                "observed_at": "2027-11-15T05:00:00Z",
                "value": -0.20,
                "unit": "ndvi_unitless",
                "method": "Sentinel-2 L2A matched-season median composite",
                "valid_coverage_fraction": 0.90,
                "data_origin": "synthetic_demo",
                "ndvi_delta_vs_baseline": -0.18,
            },
        ).json()
        assert obs1["recurrence_flagged"] is True
        assert obs1["duplicate_alert_suppressed"] is False

        obs2 = client.post(
            f"/api/v1/plans/{plan['plan_id']}/monitoring/observations",
            headers={"X-Demo-Role": "analyst"},
            json={
                "indicator_id": ndvi_ind["indicator_id"],
                "observed_at": "2027-11-25T05:00:00Z",
                "value": -0.21,
                "unit": "ndvi_unitless",
                "method": "Sentinel-2 L2A matched-season median composite",
                "valid_coverage_fraction": 0.90,
                "data_origin": "synthetic_demo",
                "ndvi_delta_vs_baseline": -0.19,
            },
        ).json()
        assert obs2["duplicate_alert_suppressed"] is True

        reopened = client.post(
            f"/api/v1/plans/{plan['plan_id']}/monitoring/review",
            headers={"X-Demo-Role": "ecology_specialist"},
            json={"target_status": "reopened", "reason": "Confirmed recurrence", "criteria_verified": False},
        ).json()
        assert reopened["monitoring_status"] == "reopened"
        after_reopen = client.get(f"/api/v1/cases/{toy_case_id}", headers={"X-Demo-Role": "analyst"}).json()
        assert after_reopen["review_state"] == "under_review"

        # Step 10: Global hash-chained audit intact
        audit = client.get(f"/api/v1/cases/{toy_case_id}/audit", headers={"X-Demo-Role": "admin"}).json()
        assert audit["global_chain_valid"] is True
        assert len(audit["events"]) >= 6


def test_malformed_signature_and_streamed_zip_bomb_guard(tmp_path: Path):
    good_zip = tmp_path / "malformed_sig.zip"
    payload = b"hello world"
    import hashlib

    manifest = {
        "schema_version": "1.0",
        "files": [
            {
                "path": "a.txt",
                "media_type": "text/plain",
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("a.txt", payload)
        zf.writestr("manifest.json", json.dumps(manifest).encode("utf-8"))
        zf.writestr("manifest.sig.json", b"{not valid json")

    res = verify_evidence_bundle(good_zip, public_key_pem=b"dummy-pub")
    assert res["verified"] is False
    assert res["signature_checked"] is True
    assert res["signature_valid"] is False

    # Enforce streamed byte limit even when set tightly
    res_tiny = verify_evidence_bundle(good_zip, max_total_uncompressed_bytes=16)
    assert res_tiny["verified"] is False
    assert any("zip_bomb_limit_exceeded" in r for r in res_tiny["rejected_paths"])
