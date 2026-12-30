"""Lexical BM25 retrieval over approved, versioned restoration rules and source excerpts."""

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
                ]
            )
            tokens = _tokenize(text)
            self._docs.append(tokens)
            for term in set(tokens):
                self._doc_freqs[term] += 1
        self._avgdl = (
            sum(len(d) for d in self._docs) / len(self._docs) if self._docs else 1.0
        )

    def search(self, query: str, top_k: int = 10) -> list[tuple[dict[str, Any], float]]:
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
            if score > 0:
                scored.append((rule, round(score, 4)))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]
