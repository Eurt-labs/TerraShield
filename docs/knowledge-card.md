# Knowledge Card — Restoration Intelligence Engine (`rules-v1.1`)

- **Engine modes:** `rules`, `rules_plus_bm25` (P0 default — deterministic, offline, zero credentials), and `rag_optional` (disabled by default via `LLM_PROVIDER=disabled` / `DisabledLLMProvider`).
- **Rules version:** `rules-v1.1` ([`restoration/knowledge/rules/rules.yaml`](../restoration/knowledge/rules/rules.yaml), **11 atomic rules**):
  - `R-VER-001` (verification), `R-MIN-001` (mine-closure/stability referral), `R-MIN-002` (topsoil/erosion assessment; `ranking_key` removed so hypothetical monitoring scores are not misapplied), `R-FOR-001` (ANR suitability), `R-FOR-002` (native enrichment planting if suitable), `R-FOR-003` (adjacent intact habitat protection & invasive screening), `R-MON-001` (matched-season baseline monitoring), `R-WAT-001` (hydrology/lab referral), `R-WST-001` (waste/remediation referral), `R-REC-001` (recurrent disturbance review, triggered by `recurrence_flagged`), and `R-PRV-001` (prior-disturbance recovery verification, triggered by `prior_recovery_evidence`).
- **Source registry:** [`restoration/knowledge/registry/sources.yaml`](../restoration/knowledge/registry/sources.yaml) (**11 registered entries**; no fabricated sources; copyrighted full texts not bundled; `MOC-INDIA-2025` / `CCO-CLOSURE-2025` explicitly scoped `india_coal_lignite_only`; `checked_date` staleness check > 365 days; `validate_knowledge_base()` enforces registry integrity at load time).
- **Impact assessment (`restoration/impact/features.py`):** Consumes `metrics_snapshot.receptor_overlays` (hydrology watercourses, protected/sensitive overlays), temporal `persistence`, multi-index spectral deltas (`NDVI`, `NBR`, `BSI`, `NDMI`), and `field_observations` (pending vs verified status). Emits `"What must be checked next"` checklists (`summarize_missing_checks()`) and truthful availability counts (`summarize_impact_counts()`).
- **Hard eligibility gates (executed BEFORE BM25/MCDA/optional RAG):**
  1. `review_state_gate`: Unreviewed cases block physical interventions.
  2. `observation_coverage_gate`: Low coverage (`< 50%`) blocks physical interventions.
  3. `access_safety_gate`: Missing land access permission / safety clearance flagged (strictly blocks drafts when `strict_access_gate=True`, and always blocks physical execution).
  4. `reference_ecosystem_gate`: Missing reference habitat blocks species/planting prescriptions.
  5. `chemistry_lab_gate`: Missing accredited lab data blocks chemical treatment/toxicity claims.
  6. `engineering_safety_gate`: Missing geotechnical review blocks quantitative works designs.
  7. `source_applicability_gate`: Verifies every rule links to registered, non-revoked sources.
- **Prompt-injection protection & optional RAG (`restoration/retrieval/guard.py`, `rag.py`):**
  - Strips zero-width/control characters, flags directive/override/secret-exfiltration phrases, wraps case notes and retrieved passages inside inert `<untrusted_data>` delimiters.
  - Optional `LLMExplanationProvider` (`DisabledLLMProvider` default; `CallableLLMProvider` adapter for tests/future local models) only generates readable explanations over minimized facts + BM25-filtered passages (`min_score=0.20`).
  - Strict validator rejects malformed JSON, hallucinated `source_id`s, invented `evidence_id`s, extra/gate-blocked actions, status/approval mutations, and forbidden legal/toxicity/density/CO2/guaranteed-outcome claims — automatically falling back to deterministic rule templates.
- **Ranking (`restoration/ranking/mcda.py`):** Configurable MCDA (`configs/ranking.yaml`, `ranking-v1`, illustrative `0.45 / 0.30 / 0.25` weights) with competition tie ranking (`rank_position`, `is_tied`), `criteria_provenance`, missing-criteria abstention, and read-only what-if sensitivity comparison (`compare_weight_scenarios()`, detecting rank reversals without overriding gates).
- **Draft planning & monitoring (`restoration/planning/builder.py`, `restoration/monitoring/checks.py`):**
  - Draft tasks linked to `needs_verification` recommendations start as `status="blocked"`; `rejected_alternatives` recorded; `build_plan_revision()` supports superseding drafts without mutating history.
  - Semantic method compatibility tokens + same-season day-of-year gap check (`<= 45` days) + target status checks (null targets stay `target_not_set`) + 30-day duplicate recurrence suppression + overdue review summaries (`can_auto_close=False`).
- **Specialist review status:** Rules and paraphrased citations are research-prototype drafts pending qualified ecology/regulatory expert review.

## Record a specialist review

For each rule under review, record the rule ID and version, source edition and section,
reviewer's name and qualifications, review date, and applicable region and site conditions.
Record the disposition (approved for a specified scope, changes requested, or rejected),
the rationale, and any required access, field observations, or engineering checks. Retain a
reference to the signed decision or review record and repeat review when the rule or source changes.
The Singrauli software smoke test uses simulated plan approval and a labeled synthetic monitoring
observation in an isolated database. Specialist review of the guidance remains pending.
