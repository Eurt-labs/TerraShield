"""Exercise the Singrauli browser workflow against an isolated local API and production build."""

import argparse
import json
import re
import socket
import sys
import tempfile
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services/api"))

from app.config import Settings, get_settings  # noqa: E402
from app.main import create_app  # noqa: E402


def submit(page: Page, label: str, endpoint: str, status: int = 200) -> dict:
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith(endpoint)
    ) as result:
        page.get_by_role("button", name=label, exact=True).click()
    response = result.value
    assert response.status == status, response.text()
    return response.json()


def exercise(page: Page, url: str) -> dict:
    page.goto(url)
    page.get_by_role("button", name=re.compile("Before.*2019")).click()
    page.get_by_role("button", name=re.compile("After.*2026")).click()
    page.get_by_role("button", name="Investigate", exact=True).click()
    page.locator("#demo-site-select").select_option("singrauli-s2")
    job = submit(page, "Run Analysis Job", "/analyses", 202)
    case_button = page.get_by_role("button", name=re.compile("^Open Case TS-"))
    case_button.wait_for(timeout=40000)
    case_id = case_button.inner_text().split()[-1]
    case_button.click()
    page.wait_for_function(
        """() => {
            const images = [...document.querySelectorAll('.swipe-stage img')];
            return images.length === 2 && images.every(img => img.naturalWidth > 0);
        }"""
    )
    expect(page.get_by_text("271.92 ha", exact=True).first).to_be_visible()
    page.get_by_role("tab", name="Review & Field Obs").click()
    case_path = f"/cases/{case_id}"
    for revision, state in enumerate(("under_review", "reviewed_disturbance"), start=2):
        page.locator("#review-target-state").select_option(state)
        page.locator("#review-reason").fill("Browser QA rehearsal using cached Singrauli imagery.")
        submit(page, "Submit Review Decision", case_path + "/review")
        expect(page.get_by_role("heading", name=f"Record Human Review (Expected Rev: {revision})")).to_be_visible()
    page.get_by_role("tab", name="Evidence & Audit").click()
    bundle = submit(page, "Export New Bundle (ZIP)", case_path + "/exports", 201)
    verification = submit(page, "Verify", f"/evidence/{bundle['bundle_id']}/verify")
    assert verification["verified"], verification
    page.get_by_role("tab", name="Impact & Recommendations").click()
    recs = submit(page, "Generate Recommendations", case_path + "/recommendations", 201)
    assert recs["recommendations"], recs
    page.get_by_role("button", name=re.compile("Draft Recovery Plan from Set")).click()
    plan = submit(page, "Create Draft Plan", case_path + "/plans", 201)
    plan_path = f"/plans/{plan['plan_id']}"
    page.locator("#demo-role-select").select_option("ecology_specialist")
    page.locator("#plan-dec-sel").select_option("approve")
    page.locator("#plan-rev-reason").fill("Local QA rehearsal. Simulated prerequisite review.")
    submit(page, "Submit Plan Review", plan_path + "/review", 409)
    page.get_by_label(re.compile("Required prerequisites")).check()
    approved = submit(page, "Submit Plan Review", plan_path + "/review")
    assert approved["status"] == "approved", approved
    page.get_by_role("tab", name="Monitoring & Prevention").click()
    indicator = next(i for i in approved["indicators"] if i["unit"] == "ndvi_unitless")
    page.locator("#mon-ind-sel").select_option(indicator["indicator_id"])
    page.locator("#mon-origin").select_option("synthetic_demo")
    page.locator("#mon-val").fill(str(round(indicator["baseline_value"] - 0.18, 3)))
    page.locator("#mon-notes").fill("Synthetic observation for an isolated browser QA rehearsal.")
    observation = submit(page, "Submit Observation", plan_path + "/monitoring/observations", 201)
    assert observation["recurrence_flagged"], observation
    page.locator("#mon-target-sel").select_option("reopened")
    page.locator("#mon-rev-reason").fill("Route the simulated recurrence to case review.")
    review = submit(page, "Record Monitoring Decision", plan_path + "/monitoring/review")
    assert review["monitoring_status"] == "reopened", review
    case = page.request.get(url + "/api/v1" + case_path, headers={"X-Demo-Role": "analyst"}).json()
    assert case["review_state"] == "under_review", case
    return {
        "job": job["job_id"], "case": case_id, "bundle": bundle["bundle_id"],
        "verified_files": verification["checked_files"], "plan": plan["plan_id"],
        "area_ha": case["changed_area_ha"], "coverage": case["valid_coverage_fraction"],
        "monitoring_status": review["monitoring_status"], "case_state": case["review_state"],
        "observation_origin": observation["observation"]["data_origin"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", default="msedge", help="Installed Playwright browser channel")
    args = parser.parse_args()
    dist = ROOT / "apps/web/dist"
    with tempfile.TemporaryDirectory(prefix="terrashield-browser-") as scratch, socket.socket() as listener:
        path = Path(scratch)
        settings = Settings(
            _env_file=None, app_env="testing", app_mode="offline_demo", demo_auth_enabled=True,
            database_url=f"sqlite:///{(path / 'smoke.db').as_posix()}",
            data_root=str(path / "data"), runtime_export_dir=str(path / "exports"),
            demo_manifest_path=str(ROOT / "data/demo/manifest.json"),
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        app.mount("/", StaticFiles(directory=dist, html=True))
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.05)
            assert server.started, "Isolated server failed to start"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel=args.channel)
                try:
                    page = browser.new_page()
                    page.set_default_timeout(10000)
                    failures = []
                    page.on("response", lambda res: failures.append((res.status, res.url))
                            if res.status >= 400 else None)
                    try:
                        print(json.dumps(exercise(page, url), indent=2))
                    except Exception:
                        print(failures, file=sys.stderr)
                        print(page.locator("main").inner_text()[-2500:], file=sys.stderr)
                        raise
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
