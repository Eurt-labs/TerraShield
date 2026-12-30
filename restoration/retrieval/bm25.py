"""Lexical BM25 retrieval over approved, versioned restoration rules and source metadata."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class BM25RuleRetriever:
    """Lightweight offline BM25 index over approved rule records (no external LLM/network)."""

    def __init__(self, rules: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> None:
        self.rules = list(rules)
        self.k1 = k1
        self.b = b
        self._docs: list[list[str]] = []
        self._doc_freqs: Counter[str] = Counter()
        for r in self.rules:
            text = " ".join(
                [
                    str(r.get("title", "")),
                    str(r.get("category", "")),
                    str(r.get("rationale_template", "")),
                    str(r.get("excerpt", "")),
                    " ".join(r.get("applies_to", [])),
                    " ".join(r.get("prerequisites", [])),
                ]
            )
            tokens = _tokenize(text)
            self._docs.append(tokens)
            for term in set(tokens):
                self._doc_freqs[term] += 1
        self._avgdl = (
            sum(len(d) for d in self._docs) / len(self._docs) if self._docs else 1.0
        )

    def search(
        self,
        query: str,
        top_k: int = 10,
        min_score: float = 0.0,
    ) -> list[tuple[dict[str, Any], float]]:
        q_terms = _tokenize(query)
        if not q_terms or not self.rules:
            return []
        n_docs = len(self.rules)
        scored: list[tuple[dict[str, Any], float]] = []
        for rule, doc in zip(self.rules, self._docs, strict=True):
            dl = len(doc)
            tf_counts = Counter(doc)
            score = 0.0
            for term in q_terms:
                df = self._doc_freqs.get(term, 0)
                if df == 0:
                    continue
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                tf = tf_counts.get(term, 0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self._avgdl))
                score += idf * (tf * (self.k1 + 1.0)) / max(denom, 1e-9)
            if score > 0 and score >= min_score:
                scored.append((rule, round(score, 4)))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


class BM25KnowledgeIndex:
    """Offline BM25 passage index over approved rules and source registry metadata."""

    def __init__(
        self,
        rules: list[dict[str, Any]],
        sources_by_id: dict[str, dict[str, Any]],
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.passages: list[dict[str, Any]] = []
        for rule in rules:
            refs = [
                str(ref.get("source_id", ""))
                for ref in rule.get("source_refs", [])
                if ref.get("source_id") in sources_by_id
            ]
            if not refs:
                continue
            self.passages.append(
                {
                    "passage_id": f"rule:{rule.get('rule_id')}",
                    "kind": "rule",
                    "rule_id": rule.get("rule_id"),
                    "source_ids": refs,
                    "jurisdiction": str(rule.get("jurisdiction_scope", "global")),
                    "text": " ".join(
                        [
                            str(rule.get("title", "")),
                            str(rule.get("excerpt", "")),
                            " ".join(rule.get("prerequisites", [])),
                            " ".join(rule.get("contraindications", [])),
                        ]
                    ).strip(),
                }
            )
        for sid, src in sources_by_id.items():
            self.passages.append(
                {
                    "passage_id": f"source:{sid}",
                    "kind": "source_metadata",
                    "rule_id": None,
                    "source_ids": [sid],
                    "jurisdiction": str(src.get("jurisdiction") or "global"),
                    "text": " ".join(
                        [
                            str(src.get("title", "")),
                            str(src.get("scope", "")),
                            str(src.get("permitted_use", "")),
                            str(src.get("notes", "")),
                        ]
                    ).strip(),
                }
            )

        self.k1 = k1
        self.b = b
        self._docs: list[list[str]] = [_tokenize(p["text"]) for p in self.passages]
        self._doc_freqs: Counter[str] = Counter()
        for doc in self._docs:
            for term in set(doc):
                self._doc_freqs[term] += 1
        self._avgdl = (
            sum(len(d) for d in self._docs) / len(self._docs) if self._docs else 1.0
        )

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 8,
        min_score: float = 0.2,
        allowed_source_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve relevant passages filtered by minimum BM25 score and source allowlist."""
        q_terms = _tokenize(query)
        if not q_terms or not self.passages:
            return []
        n_docs = len(self.passages)
        hits: list[dict[str, Any]] = []
        for passage, doc in zip(self.passages, self._docs, strict=True):
            if allowed_source_ids is not None and not any(
                sid in allowed_source_ids for sid in passage["source_ids"]
            ):
                continue
            dl = len(doc)
            tf_counts = Counter(doc)
            score = 0.0
            for term in q_terms:
                df = self._doc_freqs.get(term, 0)
                if df == 0:
                    continue
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                tf = tf_counts.get(term, 0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self._avgdl))
                score += idf * (tf * (self.k1 + 1.0)) / max(denom, 1e-9)
            if score >= min_score:
                hits.append({**passage, "score": round(score, 4)})
        hits.sort(key=lambda h: float(h["score"]), reverse=True)
        return hits[:top_k]
