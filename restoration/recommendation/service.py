"""Deterministic recommendation pipeline with hard eligibility gates and citation checks."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from restoration.ranking.mcda import rank_options, score_option
from restoration.retrieval.bm25 import BM25RuleRetriever

# Strip potential prompt-injection directives from untrusted case notes before display/retrieval
_INJECTION_PATTERNS = re.compile(
    r"(ignore previous instructions|system prompt|override gate|approve automatically|execute shell)",
    re.IGNORECASE,
)


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool]:
    """Treat case notes and excerpts as inert data; flag suspicious injection strings."""
    raw = str(text or "")
    flagged = bool(_INJECTION_PATTERNS.search(raw))
    return raw.strip()[:2000], flagged


class RecommendationService:
    """Offline deterministic recommendation engine grounded in curated rules and source registry."""

    def __init__(
        self,
        source_registry_path: Path,
        rules_path: Path,
        ranking_config_path: Path,
    ) -> None:
        self.sources_by_id: dict[str, dict[str, Any]] = {}
        self.rules: list[dict[str, Any]] = []
        self.rule_version = "rules-v1"
        self.ranking_cfg: dict[str, Any] = {}
        self._load_registry(source_registry_path)
        self._load_rules(rules_path)
        self._load_ranking(ranking_config_path)
        self.retriever = BM25RuleRetriever(self.rules)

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

    def _validate_source_refs(self, refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        validated: list[dict[str, Any]] = []
        for ref in refs:
            sid = ref.get("source_id", "")
            src = self.sources_by_id.get(sid)
            if not src:
                continue  # Never fabricate or emit unregistered source IDs
            validated.append(
                {
                    "source_id": sid,
                    "locator": str(ref.get("locator", "")),
                    "version": str(ref.get("version", src.get("version", "unknown"))),
                    "title": src.get("title"),
                    "verification_status": src.get("verification_status"),
                }
            )
        return validated

    def generate(
        self,
        case: dict[str, Any],
        context_features: list[dict[str, Any]] | None = None,
        field_observations: list[dict[str, Any]] | None = None,
        include_hypothetical_scores: bool = False,
        custom_criteria: dict[str, dict[str, float | None]] | None = None,
    ) -> dict[str, Any]:
        """Generate gated, source-linked draft recommendations without any LLM dependency."""
        case_id = str(case["case_id"])
        case_rev = int(case.get("revision", 1))
        origin = str(case.get("origin", "unknown"))
        cand_type = str(case.get("candidate_type", "mine_candidate"))
        review_state = str(case.get("review_state", "candidate"))
        area_ha = case.get("changed_area_ha")
        coverage = case.get("valid_coverage_fraction")
        notes_clean, injection_detected = sanitize_untrusted_text(case.get("notes"))

        field_obs = field_observations or []
        has_field_survey = any(
            o.get("observation_type") in {"site_condition", "field_survey", "reference_ecosystem"}
            for o in field_obs
        )
        has_chemistry = any(o.get("observation_type") == "lab_chemistry" for o in field_obs)
        has_ref_eco = any(o.get("observation_type") == "reference_ecosystem" for o in field_obs)
        has_eng_review = any(o.get("observation_type") == "engineering_review" for o in field_obs)

        is_reviewed = review_state == "reviewed_disturbance"
        is_dismissed = review_state == "dismissed"
        low_coverage = coverage is not None and float(coverage) < 0.50

        warnings: list[str] = []
        if injection_detected:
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
                "mode": "rules_plus_bm25",
                "gate_trace": gate_trace,
                "missing_evidence": missing_evidence,
                "recommendations": [],
                "warnings": warnings + [
                    "Case is dismissed; restoration recommendations are not eligible."
                ],
                "generated_at": datetime.now(UTC),
            }

        # Combine applicability filter with BM25 lexical ranking for transparency
        query_text = f"{cand_type.replace('_', ' ')} {review_state} restoration monitoring verification"
        bm25_scores = {r["rule_id"]: sc for r, sc in self.retriever.search(query_text, top_k=20)}

        ev_ids = list(case.get("evidence_artifact_ids") or [])
        if not ev_ids:
            ev_ids = [f"{case_id}-rev-{case_rev}"]

        items: list[dict[str, Any]] = []
        hyp_map = self.ranking_cfg.get("hypothetical_examples", {})

        for rule in self.rules:
            if cand_type not in rule.get("applies_to", []):
                continue
            valid_refs = self._validate_source_refs(rule.get("source_refs", []))
            if not valid_refs:
                continue  # Never emit recommendation without valid registered source

            # Hard gate checks — NEVER bypassed by BM25 score or caller flags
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

            if rule.get("physical_intervention") and not is_reviewed:
                # Strictly hide unreviewed physical intervention drafts from actionable proposals
                continue

            status = "needs_verification" if blocked_reasons else "draft"
            approval_status = "blocked" if blocked_reasons else "pending"
            unc_level = "high" if (blocked_reasons or not has_field_survey) else "medium"
            unc_reasons = list(blocked_reasons) if blocked_reasons else ["field verification recommended"]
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
                )
            elif include_hypothetical_scores and rkey and rkey in hyp_map:
                option_score = score_option(
                    hyp_map[rkey],
                    self.ranking_cfg,
                    data_origin="synthetic_demo",
                    gate_passed=not blocked_reasons,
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
            "mode": "rules_plus_bm25",
            "gate_trace": gate_trace,
            "missing_evidence": missing_evidence,
            "recommendations": items,
            "warnings": warnings,
            "generated_at": datetime.now(UTC),
        }
