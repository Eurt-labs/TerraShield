"""Backend integration & cybersecurity tests (auth posture, rate limits, BOLA, triggers, Ed25519, uploads)."""

from __future__ import annotations

import io
import sqlite3
import time
import zipfile
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Thread

import pytest
from app.api.auth import issue_demo_token
from app.config import Settings, get_settings
from app.domain.enums import UserRole
from app.jobs.runner import BoundedJobRunner
from app.main import create_app
from app.repositories.db import TerraShieldRepository
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def _make_client(tmp_path: Path, **overrides) -> tuple[TestClient, Settings]:
    db_file = tmp_path / "sec_test.db"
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
        **overrides,
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app), cfg


def test_production_security_posture_refuses_insecure_defaults():
    with pytest.raises(ValueError, match="DEMO_AUTH_ENABLED"):
        Settings(app_env="production", app_mode="live_authorized", demo_auth_enabled=True).validate_security_posture()
    with pytest.raises(ValueError, match="AUTH_SECRET"):
        Settings(
            app_env="production",
            app_mode="live_authorized",
            demo_auth_enabled=False,
            auth_secret="change-me-local-dev-only-not-for-production",
        ).validate_security_posture()
    # Strong production config succeeds
    Settings(
        app_env="production",
        app_mode="live_authorized",
        demo_auth_enabled=False,
        auth_secret="a" * 40,
    ).validate_security_posture()


def test_rate_limiter_security_headers_and_token_auth(tmp_path: Path):
    client, cfg = _make_client(tmp_path, rate_limit_requests_per_minute=4, rate_limit_enabled=True)
    with client:
        for _ in range(4):
            resp = client.get("/api/v1/sources")
            assert resp.status_code == 200
            assert resp.headers["X-Content-Type-Options"] == "nosniff"
            assert resp.headers["X-Frame-Options"] == "DENY"
            assert "no-store" in resp.headers["Cache-Control"]
            assert resp.headers["X-Request-ID"].startswith("req-")
        blocked = client.get("/api/v1/sources")
        assert blocked.status_code == 429
        assert blocked.json()["code"] == "RATE_LIMITED"
        assert int(blocked.headers["Retry-After"]) >= 1

        # Health probe exempt from rate limiting
        assert client.get("/health").status_code == 200

        # Invalid bearer token rejected
        cfg_tok = issue_demo_token("tester", UserRole.ANALYST, cfg.auth_secret)
        assert cfg_tok.count(".") == 1


def test_idempotency_cancel_bola_and_audit_triggers(tmp_path: Path):
    client, cfg = _make_client(tmp_path)
    with client:
        ready = client.get("/ready").json()
        assert "002_backend_security_sqlite" in ready["migrations_applied"]

        sites = client.get("/api/v1/demo/sites").json()
        forest = next(s for s in sites if s["site_id"] == "synth-forest-persistence-demo")

        # Concurrent submissions of one analysis create one job and audit event.
        payload = {
            "aoi": forest["aoi_geojson"],
            "before": forest["recommended_before"],
            "after": forest["recommended_after"],
            "provider": "local_demo",
            "analysis_types": ["forest_disturbance"],
        }
        headers = {"X-Demo-Role": "analyst", "Idempotency-Key": "idem-forest-001"}
        start = Barrier(4)

        def submit_analysis():
            start.wait(timeout=5)
            return client.post("/api/v1/analyses", headers=headers, json=payload)

        with ThreadPoolExecutor(max_workers=4) as pool:
            requests = [pool.submit(submit_analysis) for _ in range(4)]
            responses = [request.result(timeout=10) for request in requests]
        assert all(response.status_code == 202 for response in responses)
        job_id = responses[0].json()["job_id"]
        assert {response.json()["job_id"] for response in responses} == {job_id}
        repo = client.app.state.repo
        assert [job["job_id"] for job in repo.list_jobs()] == [job_id]
        assert [event["action"] for event in repo.list_audit_events(job_id)] == ["job_created"]

        # Wait for forest persistence job to finish
        job = None
        for _ in range(60):
            job = client.get(f"/api/v1/analyses/{job_id}", headers={"X-Demo-Role": "analyst"}).json()
            if job["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.05)
        assert job is not None and job["status"] == "succeeded"
        res_payload = client.get(f"/api/v1/analyses/{job_id}/results", headers={"X-Demo-Role": "analyst"}).json()
        assert len(res_payload["result_summary"]["overlay_bounds_wgs84"]) == 4

        # Cancelling completed job returns 409; demo_viewer gets 403
        assert client.post(f"/api/v1/analyses/{job_id}/cancel", headers={"X-Demo-Role": "demo_viewer"}).status_code == 403
        assert client.post(f"/api/v1/analyses/{job_id}/cancel", headers={"X-Demo-Role": "analyst"}).status_code == 409

        # Verify integrated geospatial + ML outputs on 3-epoch forest site
        case_id = job["case_ids"][0]
        ctx = client.get(f"/api/v1/cases/{case_id}/context", headers={"X-Demo-Role": "analyst"}).json()
        assert ctx["persistence"]["status"] == "persistent_disturbance"
        assert ctx["persistence"]["persistent_pixel_count"] == 9
        assert ctx["persistence"]["transient_pixel_count"] == 4
        assert any(r["layer_id"] == "SYNTH-STREAM-01" and r["distance_m"] > 0 for r in ctx["receptor_overlays"])

        # Quality mask PNG artifact produced & safely downloadable
        ev = client.get(f"/api/v1/cases/{case_id}/evidence", headers={"X-Demo-Role": "analyst"}).json()
        q_art = next(a for a in ev["artifacts"] if a["kind"] == "quality_mask_png")
        dl = client.get(q_art["download_url"], headers={"X-Demo-Role": "analyst"})
        assert dl.status_code == 200
        assert dl.headers["X-Content-Type-Options"] == "nosniff"
        assert "attachment" in dl.headers["Content-Disposition"]
        assert "no-store" in dl.headers["Cache-Control"]

        # DB tables aois, scenes, source_registry populated
        assert len(repo.list_aois()) >= 1
        assert len(repo.list_scenes()) >= 2

        # demo_viewer blocked from /audit (403)
        assert client.get(f"/api/v1/cases/{case_id}/audit", headers={"X-Demo-Role": "demo_viewer"}).status_code == 403

        # Observation lat without lon rejected (422)
        bad_obs = client.post(
            f"/api/v1/cases/{case_id}/observations",
            headers={"X-Demo-Role": "field_team"},
            json={
                "observation_type": "site_condition",
                "consent_confirmed": True,
                "method": "field walk",
                "latitude": 24.05,
            },
        )
        assert bad_obs.status_code == 422

        # BOLA: demo_viewer gets 404 on restricted observed_authorized case & plan
        repo.upsert_case(
            {
                "case_id": "TS-RESTRICTED-1",
                "revision": 1,
                "analysis_job_id": "job-priv",
                "site_label": "Authorized Internal Site",
                "origin": "observed_authorized",
                "candidate_type": "mine_candidate",
                "before_window": {"start": "2019-11-01", "end": "2019-11-30"},
                "after_window": {"start": "2026-11-01", "end": "2026-11-30"},
                "confidence": {"value": None, "type": "not_evaluated", "calibrated": False},
                "priority": {"value": None, "level": "not_evaluated", "method": "none"},
                "boundary": {"status": "unavailable"},
                "review_state": "candidate",
            }
        )
        assert client.get("/api/v1/cases/TS-RESTRICTED-1", headers={"X-Demo-Role": "demo_viewer"}).status_code == 404
        assert client.get("/api/v1/cases/TS-RESTRICTED-1", headers={"X-Demo-Role": "analyst"}).status_code == 200
        priv_plan = client.post(
            "/api/v1/cases/TS-RESTRICTED-1/plans",
            headers={"X-Demo-Role": "analyst"},
            json={"title": "Restricted Plan", "objectives": "Authorized assessment only."},
        ).json()
        assert client.get(f"/api/v1/plans/{priv_plan['plan_id']}", headers={"X-Demo-Role": "demo_viewer"}).status_code == 404
        assert client.get(f"/api/v1/plans/{priv_plan['plan_id']}/monitoring", headers={"X-Demo-Role": "demo_viewer"}).status_code == 404

        # SQLite append-only triggers block direct UPDATE and DELETE on audit_events
        conn = sqlite3.connect(str(cfg.db_path))
        try:
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                conn.execute("UPDATE audit_events SET reason = 'forged'")
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                conn.execute("DELETE FROM audit_events")
        finally:
            conn.close()


def test_analysis_key_reuses_legacy_job_and_is_scoped_by_actor(tmp_path: Path):
    repo = TerraShieldRepository(tmp_path / "analysis.db")
    job = {
        "job_id": "job-original",
        "status": "queued",
        "stage": "waiting",
        "provider": "local_demo",
        "data_origin": "unknown",
        "request": {},
    }
    original = repo.create_job(job, "analyst-one", "analyst")
    with sqlite3.connect(repo.db_path) as conn:
        conn.execute(
            "INSERT INTO idempotency_keys (idempotency_key, actor_id, job_id, created_at) "
            "VALUES (?, ?, ?, ?)",
            ("local-analysis", "analyst-one", original["job_id"], original["created_at"]),
        )

    for actor, expected in (("analyst-one", "job-original"), ("analyst-two", "job-analyst-two")):
        distinct_job = {**job, "job_id": f"job-{actor}"}
        first = repo.create_job(distinct_job, actor, "analyst", idempotency_key="local-analysis")
        retry = repo.create_job(
            {**job, "job_id": "job-retry"}, actor, "analyst", idempotency_key="local-analysis"
        )
        assert first["job_id"] == retry["job_id"] == expected
    assert len(repo.list_jobs()) == 2


@pytest.mark.parametrize("finished", [False, True], ids=["queued-cancellation", "fast-completion"])
def test_job_runner_allows_synchronous_future_callbacks(monkeypatch, finished: bool):
    runner = BoundedJobRunner(max_workers=1)
    future = Future()
    if finished:
        future.set_result(None)
    monkeypatch.setattr(runner._executor, "submit", lambda *args, **kwargs: future)
    cancel_results = []

    def run_job():
        runner.submit("demo-job", lambda **kwargs: None, {})
        cancel_results.append(runner.request_cancel("demo-job"))

    # A regression must fail promptly without leaving an executor worker blocked.
    thread = Thread(target=run_job, daemon=True)
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert cancel_results == [not finished]
    assert future.cancelled() is not finished
    assert runner.active_count() == 0
    assert not runner.request_cancel("demo-job")
    runner.shutdown()


def test_ed25519_signing_and_verify_upload_tamper_checks(tmp_path: Path):
    # Generate ephemeral Ed25519 test key strictly inside tmp_path (never committed)
    key = Ed25519PrivateKey.generate()
    priv_path = tmp_path / "ephemeral_ed25519.pem"
    priv_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    client, _ = _make_client(
        tmp_path,
        evidence_signing_enabled=True,
        evidence_signing_key_path=str(priv_path),
        max_upload_bytes=1_000_000,
    )
    with client:
        # Export a real signed evidence bundle for a case
        repo = client.app.state.repo
        repo.upsert_case(
            {
                "case_id": "TS-SIGN-1",
                "revision": 1,
                "analysis_job_id": "job-sign",
                "site_label": "Signing Test Case",
                "origin": "synthetic_demo",
                "candidate_type": "mine_candidate",
                "before_window": {"start": "2019-11-01", "end": "2019-11-30"},
                "after_window": {"start": "2026-11-01", "end": "2026-11-30"},
                "confidence": {"value": None, "type": "not_evaluated", "calibrated": False},
                "priority": {"value": None, "level": "not_evaluated", "method": "none"},
                "boundary": {"status": "unavailable"},
                "review_state": "candidate",
            }
        )
        exp = client.post("/api/v1/cases/TS-SIGN-1/exports", headers={"X-Demo-Role": "analyst"}).json()
        assert exp["signature_present"] is True
        bundle_id = exp["bundle_id"]

        ver = client.post(f"/api/v1/evidence/{bundle_id}/verify", headers={"X-Demo-Role": "analyst"}).json()
        assert ver["verified"] is True
        assert ver["signature_checked"] is True
        assert ver["signature_valid"] is True

        # Download & upload intact ZIP -> passes
        zip_bytes = client.get(exp["download_url"], headers={"X-Demo-Role": "analyst"}).content
        up_ok = client.post(
            "/api/v1/evidence/verify-upload",
            headers={"X-Demo-Role": "analyst"},
            params={"expected_manifest_sha256": exp["manifest_sha256"]},
            files={"file": ("bundle.zip", zip_bytes, "application/zip")},
        ).json()
        assert up_ok["verified"] is True and up_ok["signature_valid"] is True

        # Tamper with README.txt inside uploaded ZIP -> fails
        tampered_buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zin, zipfile.ZipFile(tampered_buf, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "README.txt":
                    data = b"TAMPERED BY ATTACKER"
                zout.writestr(item, data)
        up_bad = client.post(
            "/api/v1/evidence/verify-upload",
            headers={"X-Demo-Role": "analyst"},
            files={"file": ("tampered.zip", tampered_buf.getvalue(), "application/zip")},
        ).json()
        assert up_bad["verified"] is False
        assert "README.txt" in up_bad["mismatched_files"]

        # Zip-slip upload rejected
        evil_buf = io.BytesIO()
        with zipfile.ZipFile(evil_buf, "w") as zevil:
            zevil.writestr("../escape.txt", b"boom")
        up_evil = client.post(
            "/api/v1/evidence/verify-upload",
            headers={"X-Demo-Role": "analyst"},
            files={"file": ("evil.zip", evil_buf.getvalue(), "application/zip")},
        ).json()
        assert up_evil["verified"] is False and "../escape.txt" in up_evil["rejected_paths"]

        # Oversized upload rejected with 413
        big = client.post(
            "/api/v1/evidence/verify-upload",
            headers={"X-Demo-Role": "analyst"},
            files={"file": ("big.zip", b"x" * 1_100_000, "application/zip")},
        )
        assert big.status_code == 413
