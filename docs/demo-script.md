# Greenovate 2027 Offline Acceptance Demo Script (`v1.0.0-qa-integration`)

> **Truthfulness Notice:** All 3 bundled fixtures (`toy-grid-demo`, `synth-forest-persistence-demo`,
> `synth-hard-negative-demo`) are **`synthetic_demo`** — NOT real satellite imagery, real mining
> violations, or verified ecological outcomes. Active detection uses `spectral-baseline-screen`
> (`is_trained_model: false`, `calibrated: false`).

## Prerequisites & Launch (Zero Credentials Required)
```bash
# Terminal 1 — FastAPI backend (http://localhost:8000, OpenAPI at /docs)
uv run python -m uvicorn app.main:app --app-dir services/api --port 8000

# Terminal 2 — React + Vite map-first UI (http://localhost:5173)
cd apps/web
npm run dev   # Windows PowerShell: npm.cmd run dev
```

## 10-Step Walkthrough (Matches Master Brief §15.5)

1. **Launch & Disclosures (Overview):** Show `Mode: offline_demo`, the persistent decision-support
   disclaimer bar, `Not a trained neural model` / `Uncalibrated` / `LLM: disabled` badges, actual
   persisted KPI counts, and the offline MapLibre/SVG AOI preview (zero external tile dependencies).
2. **Scene Discovery & Windows (Investigate):** Select `toy-grid-demo` (`synthetic_demo`), keep
   matched dry-season windows, click **Inspect Scene Availability** (`POST /api/v1/scenes/search`)
   to show item IDs, UTC dates, cloud %, and `cached_local` status.
3. **Run Baseline Screening:** Switch demo role to `analyst` (first optionally show `demo_viewer`
   is disabled / receives `403 FORBIDDEN` on mutations). Click **Run Analysis Job** and watch live
   `<progress>` polling complete (`succeeded`, exact `0.16 ha`).
4. **Hard-Negative & Persistence Controls:** Repeat on:
   - `synth-hard-negative-demo` — confirms high-MNDWI seasonal water, `SCL=3` cloud shadow, and
     cloudy monsoon pixels produce **`0` false-positive cases**.
   - `synth-forest-persistence-demo` — confirms 3-epoch `persistent_disturbance` (`9` persistent /
     `4` transient px) and `SYNTH-STREAM-01` watercourse proximity overlay (`distance_m`).
5. **Inspect Imagery & Layers (Case Queue → Map & Imagery):** Use the raster layer selector
   (`After RGB`, `SWIR False-Color`, `ΔNDVI`, `Change mask`, `Cloud/quality mask`), opacity slider,
   and synchronized **Before / After swipe slider**. Point out native `10 m` RGB/NIR vs `20 m` SWIR
   grid resolution and `Synthetic Boundary (Not Legal Lease)` badge.
6. **Review Workflow & Optimistic Concurrency (Review & Field Obs):** Transition
   `candidate -> under_review -> reviewed_disturbance` as `analyst` / `ecology_specialist` (note that
   stale `expected_revision` returns `409 Conflict`). Attach a consented `reference_ecosystem` field
   observation (requires consent checkbox and paired lat/lon when provided).
7. **Evidence Bundle & Tamper Demonstration (Evidence & Audit):** Click **Export New Bundle (ZIP)**,
   click **Verify** (`verified: true`), download the ZIP, and run the CLI verifier on both the
   original and a deliberately altered copy:
   ```bash
   uv run python -m evidence.verify_cli path/to/BND-XXXX.zip          # exit 0, verified: true
   uv run python -m evidence.verify_cli path/to/tampered.zip          # exit 1, verified: false
   ```
   Upload `tampered.zip` in **Verify Uploaded Evidence ZIP** to show `INTEGRITY CHECK FAILED` live
   in the UI. Inspect the **Hash-Chained Audit Trail** (`✓ Global Chain Valid`).
8. **Impact Assessment, 7 Gates & MCDA What-If (Impact & Recommendations):** Review receptor cards
   and `What Must Be Checked Next`, click **Generate Recommendations** (`rules-v1.1`, 7 hard gates,
   `LLM_PROVIDER=disabled`), then adjust weight sliders under **Multi-Criteria What-If Option
   Comparison** (`POST /api/v1/cases/{id}/recommendations/compare`) to show rank reversals while
   blocked options stay unscored.
9. **Draft Plan & Adaptive Monitoring (Recovery Plans):** Click **Draft Recovery Plan from Set →**.
   Show `blocked` vs `draft` tasks, demonstrate the approval gate rejects
   `prerequisites_verified: false` (`409`), approve as `ecology_specialist` (blocked tasks stay
   `blocked`!). Open **Monitoring & Prevention** (`Auto-close: Disabled`, targets `not set`), submit
   a synthetic follow-up NDVI drop (`ndvi_delta_vs_baseline <= -0.10`) to trigger `recurrence_flagged`,
   submit a second observation within 30 days to show duplicate suppression, and reopen monitoring
   (moves case back to `under_review`).
10. **Sources & Limitations (Sources / About):** Show all 11 versioned source entries, licenses,
    `India Holdout: Not Evaluated`, and P0 vs P1/P2 scope boundaries.

## Automated Acceptance Verification
```bash
uv run pytest tests/test_e2e_acceptance_demo.py -v
```

## Singrauli browser acceptance

From the repository root, build the frontend and run the smoke test with an installed
Microsoft Edge browser. `--with` adds Playwright to the command environment.

```powershell
npm.cmd --prefix apps/web run build
uv run --with playwright==1.66.1 python scripts/smoke_singrauli_browser.py
```

The test starts its own server on a loopback port and uses a temporary database and export
directory. It runs the cached Sentinel-2 analysis, loads both case images, records review
decisions, verifies the evidence bundle, generates recommendations, and creates a draft plan.
It then checks prerequisite enforcement and uses the local demo specialist role to rehearse
plan approval and reopening after a labeled synthetic NDVI observation flags recurrence.

The 30 December 2026 Edge run measured 271.92 ha of candidate change at 99.41% valid
coverage, verified nine bundle files, and returned the case to `under_review`.
The temporary records are discarded at the end of the test.
