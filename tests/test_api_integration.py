"""End-to-end offline API integration test covering the complete TerraShield 2.0 loop."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from app.config import Settings, get_settings
from app.main import create_app
from fastapi.testclient import TestClient
from PIL import Image

from geospatial.ingestion.providers import EarthSearchSTACProvider, LocalManifestProvider

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def api_client(tmp_path: Path):
    db_file = tmp_path / "test_terrashield.db"
    export_dir = tmp_path / "exports"
    data_dir = ROOT / "data"
    cfg = Settings(
        app_env="testing",
        app_mode="offline_demo",
        database_url=f"sqlite:///{db_file.as_posix()}",
        data_root=str(data_dir),
        demo_manifest_path=str(data_dir / "demo" / "manifest.json"),
        runtime_export_dir=str(export_dir),
        demo_auth_enabled=True,
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    with TestClient(app) as client:
        yield client


def test_live_provider_runs_screening_and_keeps_previews_without_cases(api_client, monkeypatch):
    # Feed deterministic fixture pixels through the live-provider clipping path, without HTTP.
    local = LocalManifestProvider(ROOT / "data/demo/manifest.json")
    site = local.get_site("toy-grid-demo")
    assert site is not None
    source = local.get_scene(site["cached_scene_ids"][0])
    assert source is not None

    def search(provider, aoi, start, end, cloud, limit):
        scene_id = f"MOCK-{start.isoformat()}"
        scene = {**source, "item_id": scene_id, "acquired_at": f"{start}T05:00:00Z",
                 "provider": "earth_search_stac", "data_origin": "observed_public"}
        provider._items_cache[scene_id] = scene
        return [scene]

    def fetch(provider, scene_id, aoi, bands, *, target_crs, resolution_m, cancelled):
        assert cancelled is not None and not cancelled()
        return local.fetch_window(
            source["item_id"], aoi, bands, target_crs=target_crs, resolution_m=resolution_m,
        )

    monkeypatch.setattr(EarthSearchSTACProvider, "search", search)
    monkeypatch.setattr(EarthSearchSTACProvider, "fetch_window", fetch)
    headers = {"X-Demo-Role": "analyst"}
    payload = {
        "aoi": site["aoi_geojson"], "before": site["recommended_before"],
        "after": site["recommended_after"], "provider": "earth_search_stac",
        "analysis_types": ["mine_candidate"],
    }
    assert api_client.post(
        "/api/v1/analyses", headers=headers, json={**payload, "after": payload["before"]},
    ).status_code == 422
    response = api_client.post("/api/v1/analyses", headers=headers, json=payload)
    assert response.status_code == 202
    job = response.json()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        job = api_client.get(job["links"]["status"], headers=headers).json()
        if job["status"] not in {"queued", "running"}:
            break
        time.sleep(0.1)
    assert job["stage"] == "completed", job
    assert job["data_origin"] == "observed_public"
    assert job["case_ids"] == []
    viewer = {"X-Demo-Role": "demo_viewer"}
    result = api_client.get(job["links"]["results"], headers=viewer).json()
    assert {s["epoch"] for s in result["result_summary"]["source_acquisitions"]} == {"before", "after"}
    for kind in ("before_rgb", "after_rgb", "quality_mask_png"):
        artifact = next(a for a in result["artifacts"] if a["kind"] == kind)
        download = api_client.get(artifact["download_url"], headers=viewer)
        assert download.status_code == 200
        assert download.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_singrauli_offline_analysis_matches_overview(api_client: TestClient):
    headers = {"X-Demo-Role": "analyst"}
    sites = api_client.get("/api/v1/demo/sites").json()
    site = next(s for s in sites if s["site_id"] == "singrauli-s2")
    response = api_client.post(
        "/api/v1/analyses",
        headers=headers,
        json={
            "aoi": site["aoi_geojson"],
            "before": site["recommended_before"],
            "after": site["recommended_after"],
            "provider": "local_demo",
            "analysis_types": ["mine_candidate"],
        },
    )
    assert response.status_code == 202
    status_url = response.json()["links"]["status"]
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        job = api_client.get(status_url, headers=headers).json()
        if job["status"] not in {"running", "queued"}:
            break
        time.sleep(0.15)
    assert job["status"] == "succeeded", job
    assert job["source_scene_ids"] == site["cached_scene_ids"]
    path = f"/api/v1/cases/{job['case_ids'][0]}"
    case = api_client.get(path, headers=headers).json()
    assert case["origin"] == "observed_public"
    assert case["boundary"]["status"] == "unavailable"
    assert case["valid_coverage_fraction"] > 0.95
    artifacts = api_client.get(f"{path}/evidence", headers=headers).json()["artifacts"]
    for epoch in ("before", "after"):
        art = next(a for a in artifacts if a["kind"] == f"{epoch}_rgb")
        download = api_client.get(art["download_url"], headers=headers)
        assert download.status_code == 200
        preview = ROOT / "apps/web/src/features/map/singrauli" / f"{epoch}.png"
        with Image.open(io.BytesIO(download.content)) as actual, Image.open(preview) as expected:
            assert actual.size == expected.size
            assert actual.tobytes() == expected.tobytes()


def test_full_offline_demo_lifecycle(api_client: TestClient):
    # 1. Health, readiness, config, sources, demo sites
    assert api_client.get("/health").status_code == 200
    ready = api_client.get("/ready").json()
    assert ready["status"] == "ready"
    assert ready["demo_sites_count"] >= 1
    assert ready["rules_loaded"] >= 6

    pub = api_client.get("/api/v1/config/public").json()
    assert pub["ml_status"]["is_trained_model"] is False
    assert pub["llm_enabled"] is False

    sources = api_client.get("/api/v1/sources").json()
    assert any(s["source_id"] == "SER-2026" for s in sources)

    sites = api_client.get("/api/v1/demo/sites").json()
    toy = next(s for s in sites if s["site_id"] == "toy-grid-demo")
    assert toy["data_origin"] == "synthetic_demo"

    # 2. RBAC: demo_viewer cannot queue analysis jobs
    denied = api_client.post(
        "/api/v1/analyses",
        headers={"X-Demo-Role": "demo_viewer"},
        json={
            "aoi": toy["aoi_geojson"],
            "before": toy["recommended_before"],
            "after": toy["recommended_after"],
            "provider": "local_demo",
            "analysis_types": ["mine_candidate"],
        },
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"

    # 3. Queue bounded analysis job as analyst and wait for completion
    created = api_client.post(
        "/api/v1/analyses",
        headers={"X-Demo-Role": "analyst"},
        json={
            "aoi": toy["aoi_geojson"],
            "before": toy["recommended_before"],
            "after": toy["recommended_after"],
            "provider": "local_demo",
            "analysis_types": ["mine_candidate"],
            "site_label": "Synthetic Toy 4-Cell Grid",
        },
    )
    assert created.status_code == 202
    job_id = created.json()["job_id"]

    job = None
    for _ in range(50):
        resp = api_client.get(f"/api/v1/analyses/{job_id}", headers={"X-Demo-Role": "analyst"})
        job = resp.json()
        if job["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.05)
    assert job is not None and job["status"] == "succeeded", job
    assert len(job["case_ids"]) == 1
    case_id = job["case_ids"][0]

    # 4. Verify exact 0.16 ha area & synthetic boundary transparency
    case = api_client.get(f"/api/v1/cases/{case_id}", headers={"X-Demo-Role": "analyst"}).json()
    assert case["origin"] == "synthetic_demo"
    assert case["changed_area_ha"] == pytest.approx(0.16)
    assert case["boundary"]["status"] == "synthetic_demo"
    assert case["boundary"]["synthetic"] is True
    assert case["confidence"]["calibrated"] is False

    # 5. Case review transitions + optimistic concurrency 409 conflict
    r1 = api_client.post(
        f"/api/v1/cases/{case_id}/review",
        headers={"X-Demo-Role": "analyst"},
        json={
            "expected_revision": 1,
            "target_state": "under_review",
            "reason": "Inspecting synthetic dry-season pair",
        },
    )
    assert r1.status_code == 200
    stale = api_client.post(
        f"/api/v1/cases/{case_id}/review",
        headers={"X-Demo-Role": "analyst"},
        json={
            "expected_revision": 1,
            "target_state": "reviewed_disturbance",
            "reason": "Stale revision attempt",
        },
    )
    assert stale.status_code == 409

    r2 = api_client.post(
        f"/api/v1/cases/{case_id}/review",
        headers={"X-Demo-Role": "ecology_specialist"},
        json={
            "expected_revision": 2,
            "target_state": "reviewed_disturbance",
            "reason": "Accepted physical pixel change for workflow test",
        },
    )
    assert r2.status_code == 200

    # 6. Export evidence bundle and verify byte integrity
    exp = api_client.post(f"/api/v1/cases/{case_id}/exports", headers={"X-Demo-Role": "analyst"})
    assert exp.status_code == 201
    bundle_id = exp.json()["bundle_id"]
    ver = api_client.post(
        f"/api/v1/evidence/{bundle_id}/verify",
        headers={"X-Demo-Role": "analyst"},
    )
    assert ver.status_code == 200
    assert ver.json()["verified"] is True

    # 7. Generate recommendations -> draft plan -> approval gate check -> approve
    recs = api_client.post(
        f"/api/v1/cases/{case_id}/recommendations",
        headers={"X-Demo-Role": "analyst"},
        json={"include_hypothetical_scores": True},
    )
    assert recs.status_code == 201
    assert recs.json()["recommendations"]

    plan_resp = api_client.post(
        f"/api/v1/cases/{case_id}/plans",
        headers={"X-Demo-Role": "analyst"},
        json={
            "title": "Draft Recovery Plan (Synthetic)",
            "objectives": "Verify site condition and establish baseline monitoring.",
        },
    )
    assert plan_resp.status_code == 201
    plan = plan_resp.json()
    plan_id = plan["plan_id"]
    ind_id = plan["indicators"][0]["indicator_id"]

    # Blocked without prerequisites_verified
    blocked_approve = api_client.post(
        f"/api/v1/plans/{plan_id}/review",
        headers={"X-Demo-Role": "ecology_specialist"},
        json={"expected_revision": 1, "decision": "approve", "reason": "Try bypass", "prerequisites_verified": False},
    )
    assert blocked_approve.status_code == 409

    # Analyst cannot approve plans
    forbid_approve = api_client.post(
        f"/api/v1/plans/{plan_id}/review",
        headers={"X-Demo-Role": "analyst"},
        json={"expected_revision": 1, "decision": "approve", "reason": "Unauthorized", "prerequisites_verified": True},
    )
    assert forbid_approve.status_code == 403

    # Specialist approves with verified prerequisites
    ok_approve = api_client.post(
        f"/api/v1/plans/{plan_id}/review",
        headers={"X-Demo-Role": "ecology_specialist"},
        json={"expected_revision": 1, "decision": "approve", "reason": "Approved for workflow test", "prerequisites_verified": True},
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["status"] == "approved"

    # 8. Monitoring observation triggers recurrence flag and routes for review
    mobs = api_client.post(
        f"/api/v1/plans/{plan_id}/monitoring/observations",
        headers={"X-Demo-Role": "analyst"},
        json={
            "indicator_id": ind_id,
            "observed_at": "2027-11-15T05:10:00Z",
            "value": -0.22,
            "unit": "ndvi_unitless",
            "method": "Sentinel-2 L2A matched-season median composite",
            "valid_coverage_fraction": 0.90,
            "data_origin": "synthetic_demo",
            "ndvi_delta_vs_baseline": -0.15,
            "notes": "Synthetic recurrence fixture",
        },
    )
    assert mobs.status_code == 201
    assert mobs.json()["recurrence_flagged"] is True

    # 9. Audit trail hash chain integrity check
    audit = api_client.get(f"/api/v1/cases/{case_id}/audit", headers={"X-Demo-Role": "admin"})
    assert audit.status_code == 200
    assert audit.json()["global_chain_valid"] is True
    assert len(audit.json()["events"]) >= 5
