# Greenovate 2027 Demo Script (Foundation Checkpoints)

**Important:** Clearly label `toy-grid-demo` as `synthetic_demo` until real cached public
Sentinel-2 L2A imagery is added. Never describe synthetic fixtures or baseline detections as
evidence of real environmental crime.

1. Start API (`uvicorn app.main:app --app-dir services/api --port 8000`) and web UI (`cd apps/web && npm run dev`).
2. Open **Overview** — highlight mode badge (`offline_demo`), active model notice (`Not a trained neural model`), and decision-support disclaimer.
3. Open **Investigate** — inspect `toy-grid-demo` (`synthetic_demo`, `20 m` grid, synthetic boundary note) and click **Run baseline screening** as `analyst`.
4. Open **Case queue** — show created case (`0.16 ha`, `boundary: synthetic_demo`, `review_state: candidate`).
5. Via `/docs` (or upcoming Case Detail UI):
   - Demonstrate `demo_viewer` -> `403 FORBIDDEN`.
   - Transition `candidate -> under_review -> reviewed_disturbance` with `expected_revision` (show `409 CONFLICT` on stale revision).
   - Export evidence bundle (`POST /api/v1/cases/{id}/exports`), verify via `POST /api/v1/evidence/{bundle_id}/verify` -> `verified: true`, then alter a copy and re-run `python -m evidence.verify_cli tampered.zip` -> `verified: false`.
   - Generate recommendations (`POST /api/v1/cases/{id}/recommendations`) showing hard gates blocking unverified physical interventions and prompt-injection safety.
   - Create draft plan, show approval gate blocked when `prerequisites_verified: false`, approve as `ecology_specialist`.
   - Record synthetic monitoring observation with `ndvi_delta_vs_baseline: -0.15` -> `recurrence_flagged: true`.
   - Check `/api/v1/cases/{id}/audit` -> `global_chain_valid: true`.
6. Open **Sources / About** — explain open licenses, data limits, and P0 vs P1/P2 scope.
