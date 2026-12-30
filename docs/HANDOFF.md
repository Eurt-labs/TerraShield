# TerraShield 2.0 — Engineering Handoff

**Date:** 30 December 2026  
**Role Completed:** Environmental Intelligence Engineer (`v0.5.0-restoration`, following Backend & Security `v0.4.0-backend-security`, AI/ML `v0.3.0-ml`, Geospatial `v0.2.0-geospatial`, and Lead Architect `v0.1.0-foundation`)  
**Repository:** `https://github.com/Eurt-labs/TerraShield.git` (`main`)  
**Commit Chain:** `81024d5` → `8fa88e0` (`v0.1.0`) → `38a4193` (`v0.2.0`) → `7bd9cd7` (`v0.3.0`) → `41125a1`/`608bdfb`/`3ab335c` (`v0.4.0`) → `e0732cd`/`be7a16a` (`v0.5.0-restoration`)  

> **Mandatory Truthfulness Rule:** All bundled demo imagery under `data/demo/` is `synthetic_demo`,
> active detectors are uncalibrated spectral heuristics (`is_trained_model: false`, `calibrated: false`),
> **no real-world Indian holdout accuracy metrics exist yet (`null`)**, `LLM_PROVIDER=disabled` by
> default (optional RAG tested with mock `CallableLLMProvider`), and all 11 curated ecological/policy
> sources remain `metadata_only_pending_specialist_review` or `catalogued_not_downloaded`.

---

## 1. Completed Functionality

### Environmental Intelligence Phase (`v0.5.0-restoration`)
1. **Impact screening (`restoration/impact/features.py`):**
   - Consumes `metrics_snapshot.receptor_overlays` (hydrology watercourses, protected/sensitive overlays),
     temporal `persistence`, multi-index spectral deltas (`NDVI`, `NBR`, `BSI`, `NDMI`), and
     `field_observations` (distinguishing `pending_review` / `stale` vs `verified` / `known` and `synthetic`).
   - Added `summarize_missing_checks()` (`"What must be checked next"` checklist) and `summarize_impact_counts()`.
2. **Rules `rules-v1.1` & knowledge validation (`restoration/knowledge/rules/rules.yaml`, `service.py`):**
   - Expanded from 8 to **11 atomic rules**: added `R-FOR-003` (adjacent intact habitat protection & invasive
     screening), `R-REC-001` (recurrent disturbance review via `recurrence_flagged`), and `R-PRV-001`
     (prior-disturbance recovery criteria verification via `prior_recovery_evidence`).
   - Added `jurisdiction_scope` (`india_coal_lignite_only` vs `global`), `requires_access_safety`, removed
     misleading `ranking_key: monitoring_without_action` from `R-MIN-002`, and added
     `validate_knowledge_base()` + `evaluate_source_applicability()` (revoked rejection, sectoral scope warning,
     `>365`-day staleness warning). No fabricated sources were added.
3. **Hardened prompt-injection guard, BM25 & optional RAG (`restoration/retrieval/`):**
   - Created `guard.py`: strips zero-width/control chars, flags override/exfiltration/role-spoofing phrases,
     wraps untrusted text in `<untrusted_data>` delimiters, and detects forbidden claims (legal guilt,
     toxicity, planting density, CO2 tonnes, guaranteed success).
   - Upgraded `bm25.py`: added `min_score` relevance filtering and `BM25KnowledgeIndex` over rules + sources.
   - Created `rag.py`: `LLMExplanationProvider`, `DisabledLLMProvider` (default), `CallableLLMProvider`,
     minimized PII-free prompt payload builder, and strict validator rejecting malformed JSON, hallucinated
     `source_id`s, invented `evidence_id`s, extra/blocked actions, status/approval mutations, and unsafe claims
     — always falling back deterministically.
4. **Hard eligibility gates & MCDA ranking (`restoration/recommendation/service.py`, `ranking/mcda.py`):**
   - Enforces **7 hard gates** before BM25/MCDA/optional RAG (`review_state_gate`, `observation_coverage_gate`,
     `access_safety_gate` with optional `strict_access_gate`, `reference_ecosystem_gate`,
     `chemistry_lab_gate`, `engineering_safety_gate`, `source_applicability_gate`).
   - Added competition tie ranking (`rank_position`, `is_tied`), `criteria_provenance`, and
     `compare_weight_scenarios()` what-if sensitivity analysis (detects rank reversals; never overrides gates).
5. **Safer draft action plans & monitoring (`restoration/planning/builder.py`, `monitoring/checks.py`):**
   - Tasks linked to `needs_verification` recommendations start as `status="blocked"`; `rejected_alternatives`
     recorded; coverage + optional BSI baseline indicators added (`target_value: None` until specialist sets);
     added `build_plan_revision()` for non-destructive superseding revisions.
   - Upgraded monitoring comparability from 18-char prefix slicing to semantic token matching + conflict pairs
     + same-season day-of-year gap (`<= 45d`); added `evaluate_target_status()`,
     `should_suppress_duplicate_recurrence()` (30-day window), `evaluate_plan_monitoring_summary()`
     (`can_auto_close=False`), and diagnostic comparability notes for `synthetic_demo` fixtures.
6. **FastAPI & contract upgrades (`35 paths / 40 HTTP operations`, FastAPI `0.5.0`):**
   - Added `POST /api/v1/cases/{case_id}/recommendations/compare` (read-only MCDA what-if).
   - Added `impact_summary` + `what_to_check_next` on `GET /api/v1/cases/{case_id}/context`.
   - Added `monitoring_summary` on `GET /api/v1/plans/{plan_id}/monitoring`.
   - Added auto-computed `ndvi_delta_vs_baseline_used` + `duplicate_alert_suppressed` on
     `POST /api/v1/plans/{plan_id}/monitoring/observations`.
   - Added `409` guards blocking rejected/ineligible recommendations in plans or approving recommendations on
     dismissed cases; case dismissal sets `recommendation_status='not_eligible'` and audits `stale_plans_marked`.
   - Added `tests/test_environmental_intelligence.py` (8 comprehensive §15.3 tests).

### Prior Completed Phases
- **`v0.4.0-backend-security` (`41125a1`/`608bdfb`/`3ab335c`):** Security posture guard, rate limiting,
  migration `002` (idempotency keys + append-only SQLite triggers), `/cancel`, `/verify-upload`, BOLA scoping,
  Ed25519 verification, full geospatial/ML pipeline orchestration.
- **`v0.3.0-ml` (`7bd9cd7`):** Dataset catalog/loader, spatial leakage verifier, linear & optional PyTorch
  U-Net/Siamese adapters, `InferencePipeline`, calibration, synthetic verification benchmark.
- **`v0.2.0-geospatial` (`38a4193`):** STAC `fetch_window()` / `/vsicurl/`, SHA-256 cache, windowed
  compositing, COG export, temporal persistence, geodesic math, receptor overlays, 3 `synthetic_demo` sites.
- **`v0.1.0-foundation` (`8fa88e0`):** Monorepo scaffold, SQLite schema, evidence bundler/CLI, React 19 shell, CI.

---

## 2. Files Created & Modified in Environmental Intelligence Phase (`3ab335c..be7a16a`)

### Created Files
- `restoration/retrieval/guard.py` — control-char stripping, injection detection, `<untrusted_data>` wrapping, forbidden-claim checks
- `restoration/retrieval/rag.py` — optional grounded RAG adapter, strict validator, deterministic fallback
- `tests/test_environmental_intelligence.py` — 8 tests covering Master Brief §15.3 (impact, rules, injection, RAG, MCDA, plans, monitoring, API)

### Modified Files
- `restoration/impact/features.py` — overlays, persistence, multi-index deltas, field obs, `summarize_missing_checks()`, `summarize_impact_counts()`
- `restoration/knowledge/rules/rules.yaml` — `rules-v1.1` (11 rules: added `R-FOR-003`, `R-REC-001`, `R-PRV-001`, `jurisdiction_scope`, `requires_access_safety`; removed misleading `R-MIN-002` `ranking_key`)
- `restoration/retrieval/bm25.py` — `min_score` filter + `BM25KnowledgeIndex`
- `restoration/ranking/mcda.py` — tie ranking (`rank_position`, `is_tied`), `criteria_provenance`, `compare_weight_scenarios()`
- `restoration/recommendation/service.py` — 7 gates, `validate_knowledge_base()`, `evaluate_source_applicability()`, optional RAG wiring, `compare_options_with_weights()`
- `restoration/planning/builder.py` — `status="blocked"` tasks, `rejected_alternatives`, extra baseline indicators, `build_plan_revision()`
- `restoration/monitoring/checks.py` — semantic method tokens, same-season day-of-year check, target evaluation, dedup, `evaluate_plan_monitoring_summary()`
- `services/api/app/domain/schemas.py` — `RankingBreakdown` tie/provenance fields, `RecommendationSet` `rag_optional` / `what_to_check_next` / `impact_summary` / `rag_metadata` / `knowledge_warnings`
- `services/api/app/main.py` — `version="0.5.0"`, `rec_mode` wiring (`LLM_PROVIDER=disabled`)
- `services/api/app/repositories/db.py` — dismissed-case recommendation approval guard, `recommendation_status='not_eligible'`, `stale_plans_marked` audit
- `services/api/app/api/routes.py` — `/recommendations/compare`, enriched `/context` and `/monitoring`, auto NDVI delta + duplicate suppression, `409` rejected-rec plan guard
- `docs/openapi.json` — regenerated (**35 paths / 40 HTTP operations**)
- `docs/knowledge-card.md`, `docs/api-contract.md`, `docs/decision-log.md` (`ADR-006`), `docs/evaluation.md`, `README.md`, `CHANGELOG.md`

---

## 3. Dependencies & Environment

- **No new Python or Node dependencies were added in `v0.5.0-restoration`.**
- Verified lockfiles: `uv.lock` (**90 resolved packages**, `uv lock --check` passed) and `apps/web/package-lock.json` (`0` prod vulns; `5` dev-only advisories in `vitest`/`jsdom`).
- Zero secrets, `.env`, `*.pem`, `*.key`, `*.db`, model weights, or `data/raw/*` content files tracked.

---

## 4. Verification Results (Freshly Executed)

- **Ruff:** `All checks passed!` across `services geospatial ml restoration evidence scripts tests`.
- **Pytest:** **42 passed, 3 warnings in 14.66s** (`0` errors, `0` Shapely warnings; 3 remaining are Starlette `httpx`, `HTTP_422_UNPROCESSABLE_ENTITY` deprecation, and intentional duplicate-ZIP test warning).
- **OpenAPI:** **35 paths / 40 HTTP operations** in `docs/openapi.json` (zero diff on re-export).
- **Frontend (`apps/web/`, unmodified in `v0.5.0`):** `npm.cmd run typecheck` passed, `vitest run` **1/1 passed** (`5.05s`), `vite build` passed (`1.12s`).
- **Lockfile & secrets:** `uv lock --check` passed (`90` packages); `git ls-files` restricted/secret scan empty.

---

## 5. Unresolved Issues & Known Limitations

1. **Frontend UI still at shell level:** Build MapLibre GL JS swipe/overlay map (consuming `overlay_bounds_wgs84` & `quality_mask_png`), case detail/review drawer, `receptor_overlays` / `persistence` / `what_to_check_next` panels, recommendation cards & MCDA `/compare` what-if table, recovery task board (`blocked` vs `draft`), Recharts monitoring timeline (`monitoring_summary`), and `verify-upload` / `/cancel` UI under `apps/web/src/features/`.
2. **Guidance & LLM caveats:** All 11 curated sources are metadata-only/catalogued pending specialist review; `LLM_PROVIDER=disabled` by default (`rag.py` tested with `CallableLLMProvider` mocks only — no live LLM API was called).
3. **Real imagery & ML holdout pending:** All bundled fixtures are `synthetic_demo`; live Singrauli Sentinel-2 L2A fetch (`scripts/fetch_singrauli_demo.py --download`) and Jasansky (2024) download/training require outbound network outside the offline sandbox.
4. **Production infrastructure & P1 cleanup:** Replace in-memory rate limiter, SQLite triggers (not OS-level WORM), `BoundedJobRunner`, and `offline_demo` `X-Demo-Role` auth before non-local deployment; migrate remaining `HTTP_422_UNPROCESSABLE_ENTITY` constants in `routes.py`/`main.py`, upgrade dev-only npm advisories (`vitest`/`jsdom`), finalize `LICENSE`, and add dynamic tile endpoint (`GET /api/v1/tiles/{layer_id}/{z}/{x}/{y}`) if needed.

---

## 6. Instructions for the Next Coding Agents

1. **Read first:** [`AGENTS.md`](../AGENTS.md), [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](TerraShield_Master_Coding_Agent_Prompt.md), [`docs/api-contract.md`](api-contract.md), [`docs/knowledge-card.md`](knowledge-card.md), and this file.
2. **Recommended next roles:**
   - **Frontend / Web GIS engineer:** Expand `apps/web/src/api/types.ts` and `client.ts` against `docs/openapi.json` (**35 paths / 40 ops**), then implement the accessible map-first screens under `apps/web/src/features/` (`map/`, `analyses/`, `cases/`, `recommendations/` incl. `/compare`, `recovery/` incl. `monitoring_summary`, `sources/`). Keep `data_origin` (`synthetic_demo` vs `observed_public`), `calibration`, and non-accusatory wording prominently visible.
   - **QA / documentation engineer:** Add Playwright E2E tests covering the 10-step acceptance demo (Master Brief §15.5) and clean-clone offline verification.
   - **Optional ML / live-data run (outside sandbox):** Fetch public Singrauli Sentinel-2 L2A COGs via `scripts/fetch_singrauli_demo.py --download`, verify terms for Jasansky et al. (2024), and benchmark with `ml/evaluate/metrics.py`.
3. **Verification commands:**
   ```bash
   uv run ruff check services geospatial ml restoration evidence scripts tests
   uv run pytest -v
   uv run python scripts/export_openapi.py
   # Frontend (use npm.cmd on Windows PowerShell if npm.ps1 is blocked):
   cd apps/web && npm run typecheck && npm test && npm run build
   ```
