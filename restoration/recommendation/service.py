"""Deterministic recommendation pipeline with hard eligibility gates, citation & optional RAG checks."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

from restoration.impact.features import (
    build_impact_features,
    summarize_impact_counts,
    summarize_missing_checks,
)
from restoration.ranking.mcda import compare_weight_scenarios, rank_options, score_option
from restoration.retrieval.bm25 import BM25KnowledgeIndex, BM25RuleRetriever
from restoration.retrieval.guard import sanitize_untrusted_text
from restoration.retrieval.rag import (
    DisabledLLMProvider,
    LLMExplanationProvider,
    apply_optional_rag_explanations,
)

# Sources older than this checked_date threshold emit a staleness warning.
_SOURCE_STALE_AFTER_DAYS = 365
_MIN_RAG_BM25_SCORE = 0.20


def evaluate_source_applicability(
    src: dict[str, Any],
    *,
    jurisdiction: str = "india",
    today: date | None = None,
) -> tuple[bool, list[str]]:
    """Return (usable_as_advisory_reference, warnings) for a registered source record."""
    warnings: list[str] = []
    sid = str(src.get("source_id", "unknown"))
    ver_status = str(src.get("verification_status", "unknown"))
    src_jur = str(src.get("jurisdiction") or "global").lower()
    ref_today = today or datetime.now(UTC).date()

    if ver_status in {"deprecated", "revoked", "invalid"}:
        return False, [f"Source '{sid}' has verification_status='{ver_status}' and cannot be used."]

    if ver_status == "metadata_only_pending_specialist_review":
        warnings.append(
            f"Source '{sid}' is metadata-only pending qualified specialist review (not binding)."
        )
    elif ver_status == "catalogued_not_downloaded":
        warnings.append(f"Source '{sid}' is catalogued only and not downloaded locally.")

    if src_jur == "india_coal_lignite_only":
        warnings.append(
            f"Source '{sid}' applies specifically to Indian coal/lignite blocks; verify applicability before citing."
        )
    elif src_jur not in {"global", "all", jurisdiction.lower()} and not jurisdiction.lower().startswith(src_jur):
        warnings.append(
            f"Source '{sid}' jurisdiction ('{src_jur}') may not match target context ('{jurisdiction}')."
        )

    checked_raw = src.get("checked_date")
    if checked_raw:
        try:
            checked_dt = date.fromisoformat(str(checked_raw)[:10])
            age_days = (ref_today - checked_dt).days
            if age_days > _SOURCE_STALE_AFTER_DAYS:
                warnings.append(
                    f"Source '{sid}' metadata last checked {age_days} days ago (> {_SOURCE_STALE_AFTER_DAYS}d); re-verify currency."
                )
        except ValueError:
            warnings.append(f"Source '{sid}' has invalid checked_date '{checked_raw}'.")
    return True, warnings


class RecommendationService:
    """Offline deterministic recommendation engine grounded in curated rules and source registry.

    Optional RAG explanations run ONLY after hard eligibility gates pass, use allowlisted
    retrieved passages, validate strict JSON/citations/unsafe-claims, and always fall back
    safely to deterministic rule templates.
    """

    def __init__(
        self,
        source_registry_path: Path,
        rules_path: Path,
        ranking_config_path: Path,
        *,
        mode: str = "rules_plus_bm25",
        rag_provider: LLMExplanationProvider | None = None,
    ) -> None:
        self.sources_by_id: dict[str, dict[str, Any]] = {}
        self.rules: list[dict[str, Any]] = []
        self.rule_version = "rules-v1.1"
        self.ranking_cfg: dict[str, Any] = {}
        self.mode = mode if mode in {"rules", "rules_plus_bm25", "rag_optional"} else "rules_plus_bm25"
        self.rag_provider: LLMExplanationProvider = rag_provider or DisabledLLMProvider()
        self._load_registry(source_registry_path)
        self._load_rules(rules_path)
        self._load_ranking(ranking_config_path)
        self.retriever = BM25RuleRetriever(self.rules)
        self.knowledge_index = BM25KnowledgeIndex(self.rules, self.sources_by_id)
        self.knowledge_report = self.validate_knowledge_base()

    def _load_registry(self, path: Path) -> None:
        if not path.exists():
            return
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        for src in data.get("sources", []):
            if "source_id" in src:
                self.sources_by_id[src["source_id"]] = src

    def _load_rules(self, path: Path) -> None:
        files = sorted(path.glob("*.yaml")) if path.is_dir() else ([path] if path.exists() else [])
        rules: list[dict[str, Any]] = []
        for f in files:
            with f.open("r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
            if data.get("version"):
                self.rule_version = str(data["version"])
            rules.extend(data.get("rules", []))
        self.rules = rules

    def _load_ranking(self, path: Path) -> None:
        if not path.exists():
            return
        with path.open("r", encoding="utf-8") as fh:
            self.ranking_cfg = yaml.safe_load(fh) or {}

    @property
    def sources(self) -> list[dict[str, Any]]:
        return list(self.sources_by_id.values())

    def validate_knowledge_base(self) -> dict[str, Any]:
        """Validate rule-to-source integrity and surface unregistered/missing/stale issues."""
        errors: list[str] = []
        warnings: list[str] = []
        seen_ids: set[str] = set()
        for rule in self.rules:
            rid = str(rule.get("rule_id", "")).strip()
            if not rid:
                errors.append("Rule missing rule_id.")
                continue
            if rid in seen_ids:
                errors.append(f"Duplicate rule_id '{rid}'.")
            seen_ids.add(rid)
            if not rule.get("applies_to"):
                errors.append(f"Rule '{rid}' missing applies_to.")
            refs = rule.get("source_refs") or []
            if not refs:
                errors.append(f"Rule '{rid}' has no source_refs.")
            for ref in refs:
                sid = str(ref.get("source_id", ""))
                if sid not in self.sources_by_id:
                    errors.append(f"Rule '{rid}' references unregistered source_id '{sid}'.")
            if not rule.get("prerequisites"):
                warnings.append(f"Rule '{rid}' has empty prerequisites list.")
            if not rule.get("contraindications"):
                warnings.append(f"Rule '{rid}' has empty contraindications list.")
            if not rule.get("monitoring_indicators"):
                warnings.append(f"Rule '{rid}' has empty monitoring_indicators list.")

        for src in self.sources:
            usable, src_warns = evaluate_source_applicability(src)
            if not usable:
                warnings.extend(src_warns)

        return {
            "valid": len(errors) == 0,
            "rule_count": len(self.rules),
            "source_count": len(self.sources_by_id),
            "errors": errors,
            "warnings": warnings,
        }

    def _validate_source_refs(
        self, refs: list[dict[str, Any]], *, jurisdiction: str = "india"
    ) -> tuple[list[dict[str, Any]], list[str]]:
        validated: list[dict[str, Any]] = []
        warnings: list[str] = []
        for ref in refs:
            sid = ref.get("source_id", "")
            src = self.sources_by_id.get(sid)
            if not src:
                continue  # Never fabricate or emit unregistered source IDs
            usable, src_warns = evaluate_source_applicability(src, jurisdiction=jurisdiction)
            warnings.extend(src_warns)
            if not usable:
                continue
            validated.append(
                {
                    "source_id": sid,
                    "locator": str(ref.get("locator", "")),
                    "version": str(ref.get("version", src.get("version", "unknown"))),
                    "title": src.get("title"),
                    "verification_status": src.get("verification_status"),
                }
            )
        return validated, warnings

    def generate(
        self,
        case: dict[str, Any],
        context_features: list[dict[str, Any]] | None = None,
        field_observations: list[dict[str, Any]] | None = None,
        include_hypothetical_scores: bool = False,
        custom_criteria: dict[str, dict[str, float | None]] | None = None,
        strict_access_gate: bool = False,
        jurisdiction: str = "india",
    ) -> dict[str, Any]:
        """Generate gated, source-linked draft recommendations (optional RAG behind safe fallback)."""
        case_id = str(case["case_id"])
        case_rev = int(case.get("revision", 1))
        origin = str(case.get("origin", "unknown"))
        cand_type = str(case.get("candidate_type", "mine_candidate"))
        review_state = str(case.get("review_state", "candidate"))
        area_ha = case.get("changed_area_ha")
        coverage = case.get("valid_coverage_fraction")
        metrics = case.get("metrics_snapshot") or {}
        notes_clean, injection_detected = sanitize_untrusted_text(case.get("notes"))

        field_obs = field_observations or []
        obs_injection = False
        for obs in field_obs:
            _, flagged = sanitize_untrusted_text(obs.get("notes"))
            obs_injection = obs_injection or flagged

        features = (
            context_features
            if context_features is not None
            else build_impact_features(case, field_observations=field_obs)
        )
        impact_summary = summarize_impact_counts(features)
        what_to_check_next = summarize_missing_checks(features, case, field_observations=field_obs)

        obs_types = {str(o.get("observation_type")) for o in field_obs}
        has_field_survey = bool(obs_types & {"site_condition", "field_survey", "reference_ecosystem"})
        has_chemistry = "lab_chemistry" in obs_types
        has_ref_eco = "reference_ecosystem" in obs_types
        has_eng_review = "engineering_review" in obs_types
        has_access_safety = bool(obs_types & {"land_access_permission", "safety_clearance"})

        is_reviewed = review_state == "reviewed_disturbance"
        is_dismissed = review_state == "dismissed"
        low_coverage = coverage is not None and float(coverage) < 0.50
        recurrence_flagged = bool(
            case.get("recurrence_flagged")
            or metrics.get("recurrence_flagged")
            or cand_type == "recurrent_disturbance"
        )
        prior_recovery_evidence = bool(
            case.get("prior_recovery_evidence")
            or metrics.get("prior_recovery_evidence")
            or cand_type == "prior_disturbance_recovery"
        )

        warnings: list[str] = []
        if injection_detected or obs_injection:
            warnings.append(
                "Untrusted note text contained directive-like wording; treated strictly as inert data."
            )
        if origin == "synthetic_demo":
            warnings.append("Synthetic demonstration case; outputs are illustrative only.")
        if (case.get("boundary") or {}).get("status") in {"unavailable", "synthetic_demo"}:
            warnings.append(
                "Authoritative permit/lease boundary unavailable or synthetic; no legality conclusion."
            )
        if notes_clean and not injection_detected:
            pass  # Notes are never executed or allowed to bypass eligibility gates.

        missing_evidence: list[str] = []
        if not has_field_survey:
            missing_evidence.append("authorized field condition survey")
        if not has_ref_eco:
            missing_evidence.append("verified local reference ecosystem")
        if not has_access_safety:
            missing_evidence.append("land access permission and safety clearance")
        if (case.get("boundary") or {}).get("status") in {"unavailable", "synthetic_demo"}:
            missing_evidence.append("dated authoritative permit/tenure boundary")
        if low_coverage:
            missing_evidence.append("cloud-free matched-season observation (coverage < 50%)")

        gate_trace: list[dict[str, Any]] = [
            {
                "gate": "review_state_gate",
                "passed": is_reviewed,
                "reason": (
                    "Case reviewed as observed disturbance."
                    if is_reviewed
                    else f"Case state is '{review_state}'. Physical interventions are blocked until reviewed."
                ),
            },
            {
                "gate": "observation_coverage_gate",
                "passed": not low_coverage and coverage is not None,
                "reason": (
                    f"Valid coverage {coverage * 100:.1f}% meets demo threshold (50%)."
                    if (coverage is not None and not low_coverage)
                    else "Insufficient or missing observation coverage."
                ),
            },
            {
                "gate": "access_safety_gate",
                "passed": has_access_safety,
                "reason": (
                    "Land access permission / safety clearance record present."
                    if has_access_safety
                    else (
                        "Access permission / safety clearance missing: physical field execution remains blocked."
                        if not strict_access_gate
                        else "Strict access_safety_gate enforced: drafts requiring site access blocked."
                    )
                ),
            },
            {
                "gate": "reference_ecosystem_gate",
                "passed": has_ref_eco,
                "reason": (
                    "Field reference ecosystem record present."
                    if has_ref_eco
                    else "Missing reference ecosystem: species/planting prescriptions blocked."
                ),
            },
            {
                "gate": "chemistry_lab_gate",
                "passed": has_chemistry,
                "reason": (
                    "Lab chemistry record present."
                    if has_chemistry
                    else "No accredited lab chemistry: chemical treatment/toxicity claims blocked."
                ),
            },
            {
                "gate": "engineering_safety_gate",
                "passed": has_eng_review,
                "reason": (
                    "Qualified engineering review record present."
                    if has_eng_review
                    else "No geotechnical/engineering review: quantitative works designs blocked."
                ),
            },
            {
                "gate": "source_applicability_gate",
                "passed": self.knowledge_report["valid"],
                "reason": (
                    f"All {self.knowledge_report['rule_count']} loaded rules map to registered sources "
                    "(metadata-only/sectoral applicability warnings disclosed separately)."
                    if self.knowledge_report["valid"]
                    else f"Knowledge validation errors: {self.knowledge_report['errors'][:2]}"
                ),
            },
        ]

        if is_dismissed:
            return {
                "schema_version": "1.0",
                "rec_set_id": f"RECSET-{uuid.uuid4().hex[:10].upper()}",
                "case_id": case_id,
                "case_revision": case_rev,
                "data_origin": origin,
                "decision_status": "not_eligible",
                "rule_version": self.rule_version,
                "mode": self.mode,
                "gate_trace": gate_trace,
                "missing_evidence": missing_evidence,
                "what_to_check_next": what_to_check_next,
                "impact_summary": impact_summary,
                "recommendations": [],
                "knowledge_warnings": [],
                "rag_metadata": {
                    "enabled": bool(getattr(self.rag_provider, "enabled", False)),
                    "provider": getattr(self.rag_provider, "provider_name", "disabled"),
                    "model": getattr(self.rag_provider, "model_name", "none"),
                    "used": False,
                    "fallback_reason": "Case dismissed; optional RAG skipped.",
                    "used_source_ids": [],
                    "used_evidence_ids": [],
                    "retrieved_passage_count": 0,
                    "summary": None,
                },
                "warnings": warnings
                + ["Case is dismissed; restoration recommendations are not eligible."],
                "generated_at": datetime.now(UTC),
            }

        # Combine applicability filter with BM25 lexical ranking for transparency
        query_text = f"{cand_type.replace('_', ' ')} {review_state} restoration monitoring verification"
        if recurrence_flagged:
            query_text += " recurrence reopen adaptive"
        if prior_recovery_evidence:
            query_text += " recovery closure criteria"
        bm25_scores = (
            {r["rule_id"]: sc for r, sc in self.retriever.search(query_text, top_k=20, min_score=0.0)}
            if self.mode != "rules"
            else {}
        )

        ev_ids = list(case.get("evidence_artifact_ids") or [])
        if not ev_ids:
            ev_ids = [f"{case_id}-rev-{case_rev}"]

        items: list[dict[str, Any]] = []
        knowledge_warnings_set: set[str] = set()
        hyp_map = self.ranking_cfg.get("hypothetical_examples", {})

        for rule in self.rules:
            if cand_type not in rule.get("applies_to", []):
                continue
            trig = rule.get("trigger_flag")
            if trig == "recurrence_flagged" and not recurrence_flagged:
                continue
            if trig == "prior_recovery_evidence" and not prior_recovery_evidence:
                continue

            valid_refs, ref_warns = self._validate_source_refs(
                rule.get("source_refs", []), jurisdiction=jurisdiction
            )
            knowledge_warnings_set.update(ref_warns)
            if not valid_refs:
                continue  # Never emit recommendation without valid registered source

            # Hard gate checks — NEVER bypassed by BM25 score, LLM output, or caller flags
            blocked_reasons: list[str] = []
            if rule.get("require_reviewed_case") and not is_reviewed:
                blocked_reasons.append(f"requires reviewed_disturbance state (current: {review_state})")
            if rule.get("physical_intervention") and low_coverage:
                blocked_reasons.append("valid observation coverage below 50%")
            if rule.get("requires_reference_ecosystem") and not has_ref_eco:
                blocked_reasons.append("missing verified reference ecosystem")
            if rule.get("requires_chemistry_data") and not has_chemistry:
                blocked_reasons.append("missing accredited chemistry/lab data")
            if rule.get("requires_engineering_review") and not has_eng_review:
                blocked_reasons.append("requires qualified engineering review")
            if strict_access_gate and rule.get("requires_access_safety") and not has_access_safety:
                blocked_reasons.append("missing land access permission / safety clearance")

            if rule.get("physical_intervention") and not is_reviewed:
                # Strictly hide unreviewed physical intervention drafts from actionable proposals
                continue

            status = "needs_verification" if blocked_reasons else "draft"
            approval_status = "blocked" if blocked_reasons else "pending"
            unc_level = "high" if (blocked_reasons or not has_field_survey) else "medium"
            unc_reasons = list(blocked_reasons) if blocked_reasons else ["field verification recommended"]
            if rule.get("requires_access_safety") and not has_access_safety and not strict_access_gate:
                unc_reasons.append("land access permission required before physical execution")
            if origin == "synthetic_demo":
                unc_reasons.append("synthetic demonstration data")

            cov_pct = f"{float(coverage) * 100.0:.1f}" if coverage is not None else "unknown"
            area_txt = f"{float(area_ha):.2f}" if area_ha is not None else "unknown"
            rationale = str(rule.get("rationale_template", "")).format(
                area_ha=area_txt, coverage_pct=cov_pct
            )
            if rule["rule_id"] in bm25_scores:
                rationale = f"{rationale} [BM25 relevance={bm25_scores[rule['rule_id']]:.2f}]"

            option_score = None
            rkey = rule.get("ranking_key")
            if custom_criteria and rule["rule_id"] in custom_criteria:
                option_score = score_option(
                    custom_criteria[rule["rule_id"]],
                    self.ranking_cfg,
                    data_origin=origin,
                    gate_passed=not blocked_reasons,
                    criteria_provenance="specialist_scored",
                )
            elif include_hypothetical_scores and rkey and rkey in hyp_map:
                option_score = score_option(
                    hyp_map[rkey],
                    self.ranking_cfg,
                    data_origin="synthetic_demo",
                    gate_passed=not blocked_reasons,
                    criteria_provenance="hypothetical_example",
                )

            items.append(
                {
                    "action_id": f"ACT-{rule['rule_id']}-{case_rev}",
                    "rule_id": rule["rule_id"],
                    "category": rule["category"],
                    "title": rule["title"],
                    "status": status,
                    "rationale": rationale,
                    "evidence_ids": ev_ids,
                    "source_refs": valid_refs,
                    "prerequisites": list(rule.get("prerequisites", [])),
                    "required_data": list(rule.get("required_data", [])),
                    "contraindications": list(rule.get("contraindications", [])),
                    "responsible_role": rule.get("responsible_role", "environmental specialist"),
                    "review_priority": (case.get("priority") or {}).get("level", "not_evaluated"),
                    "uncertainty": {"level": unc_level, "reasons": unc_reasons},
                    "option_score": option_score,
                    "monitoring_indicators": list(rule.get("monitoring_indicators", [])),
                    "approval_required": True,
                    "approval_status": approval_status,
                    "revision": 1,
                    "specialist_note": None,
                }
            )

        # Optional grounded RAG explanation layer (strictly post-gate, safe deterministic fallback).
        allowed_src_ids = {
            ref["source_id"] for it in items for ref in it.get("source_refs", [])
        }
        retrieved_passages = (
            self.knowledge_index.retrieve(
                query_text,
                top_k=8,
                min_score=_MIN_RAG_BM25_SCORE,
                allowed_source_ids=allowed_src_ids,
            )
            if allowed_src_ids and self.mode in {"rules_plus_bm25", "rag_optional"}
            else []
        )
        effective_provider = self.rag_provider if self.mode == "rag_optional" else DisabledLLMProvider()
        items, rag_meta, rag_warnings = apply_optional_rag_explanations(
            provider=effective_provider,
            case=case,
            gate_trace=gate_trace,
            deterministic_items=items,
            retrieved_passages=retrieved_passages,
            allowed_source_ids=allowed_src_ids,
            allowed_evidence_ids=set(ev_ids),
        )
        warnings.extend(rag_warnings)

        items = rank_options(items)
        if not items:
            decision_status = "not_eligible"
            warnings.append("No eligible rules matched the current case type and verification state.")
        elif all(it["status"] == "needs_verification" for it in items):
            decision_status = "needs_verification"
        else:
            decision_status = "draft"

        if include_hypothetical_scores:
            warnings.append(
                "Option scores use illustrative hypothetical rubric values from configs/ranking.yaml "
                "(labeled synthetic_demo); NOT real site preferences or ecological forecasts."
            )

        return {
            "schema_version": "1.0",
            "rec_set_id": f"RECSET-{uuid.uuid4().hex[:10].upper()}",
            "case_id": case_id,
            "case_revision": case_rev,
            "data_origin": origin,
            "decision_status": decision_status,
            "rule_version": self.rule_version,
            "mode": self.mode,
            "gate_trace": gate_trace,
            "missing_evidence": missing_evidence,
            "what_to_check_next": what_to_check_next,
            "impact_summary": impact_summary,
            "recommendations": items,
            "knowledge_warnings": sorted(knowledge_warnings_set),
            "rag_metadata": rag_meta,
            "warnings": warnings,
            "generated_at": datetime.now(UTC),
        }

    def compare_options_with_weights(
        self,
        rec_set: dict[str, Any],
        scenarios: dict[str, dict[str, float]],
        *,
        criteria_overrides: dict[str, dict[str, float | None]] | None = None,
    ) -> dict[str, Any]:
        """Run read-only MCDA what-if weight comparison on an existing RecommendationSet."""
        return compare_weight_scenarios(
            list(rec_set.get("recommendations", [])),
            scenarios,
            self.ranking_cfg,
            criteria_overrides=criteria_overrides,
        )
