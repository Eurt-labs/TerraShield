# Knowledge Card — Restoration Intelligence Engine

- **Engine mode (P0 default):** `rules` / `rules_plus_bm25` (deterministic, offline, zero LLM credentials).
- **LLM integration:** Disabled (`LLM_PROVIDER=disabled`).
- **Rules version:** `rules-v1` (`restoration/knowledge/rules/rules.yaml`).
- **Source registry:** `restoration/knowledge/registry/sources.yaml` (11 entries; guidance sources marked `metadata_only_pending_specialist_review` because copyrighted full texts are not bundled).
- **Hard eligibility gates (executed BEFORE ranking):**
  1. `review_state_gate`: Unreviewed cases block physical interventions.
  2. `observation_coverage_gate`: Low coverage (`< 50%`) blocks physical interventions.
  3. `reference_ecosystem_gate`: Missing reference habitat blocks species/planting recommendations.
  4. `chemistry_lab_gate`: Missing lab data blocks chemical treatment/toxicity claims.
  5. `engineering_safety_gate`: Missing geotechnical review blocks quantitative works designs.
- **Prompt-injection protection:** Case notes and text excerpts are treated as inert data; directive-like phrases are flagged and cannot bypass gates or authorize actions.
- **Ranking:** Configurable MCDA (`configs/ranking.yaml`, `ranking-v1`, illustrative 0.45 / 0.30 / 0.25 weights). Missing criteria remain `null` and high scores cannot override hard gates.
- **Specialist review status:** Rules and paraphrased citations are research-prototype drafts pending qualified ecology/regulatory expert review.
