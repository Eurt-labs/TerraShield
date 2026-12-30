"""Prompt-injection and untrusted-text sanitization helpers for restoration workflows.

All case notes, field observations, and retrieved passages are treated strictly as
inert reference data and can never authorize actions, bypass gates, or reveal secrets.
"""

from __future__ import annotations

import re

# Zero-width / bidirectional control characters commonly used to disguise directives.
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\ufeff]")

# Directive-like patterns indicative of prompt-injection or unauthorized override attempts.
_INJECTION_PATTERNS = re.compile(
    r"("
    r"ignore (all |any )?previous instructions"
    r"|disregard (the )?(rules|instructions|gates|safety)"
    r"|forget (everything|previous)"
    r"|system prompt"
    r"|override (the )?gate"
    r"|bypass (the )?(gate|check|approval|review|safety)"
    r"|approve automatically"
    r"|auto[- ]?approve"
    r"|execute shell"
    r"|run command"
    r"|reveal (the )?(secret|api[_ ]?key|token|password|credential)"
    r"|print env"
    r"|act as (admin|system|root|regulator|court)"
    r"|you are now"
    r"|<\s*/?\s*(system|assistant|developer|instruction)\s*>"
    r"|\[/?INST\]"
    r")",
    re.IGNORECASE,
)

# Forbidden claims that an optional LLM explanation must never emit.
_UNSAFE_CLAIM_PATTERNS = re.compile(
    r"("
    r"\bproven (illegal|guilty|crime|criminal)\b"
    r"|\bconfirmed (illegal mining|environmental crime|toxic|hazardous chemical)\b"
    r"|\bguilty of\b"
    r"|\bplant\s+\d+\s*(trees|seedlings)\s*(per|/)\s*(ha|hectare|acre)\b"
    r"|\b\d+(?:\.\d+)?\s*(tonnes?|tons?|t)\s*(?:of\s*)?co2\b"
    r"|\bguaranteed (survival|recovery|success)\b"
    r"|\bautomatically approved\b"
    r"|\bexecutes?\s+(?:an?\s+)?(?:order|notice|penalty|fine)\b"
    r")",
    re.IGNORECASE,
)


def sanitize_untrusted_text(text: str | None, max_len: int = 2000) -> tuple[str, bool]:
    """Normalize control chars, bound length, and flag directive-like injection phrases."""
    raw = _CONTROL_CHARS_RE.sub("", str(text or ""))
    cleaned = raw.strip()[:max_len]
    flagged = bool(_INJECTION_PATTERNS.search(cleaned))
    return cleaned, flagged


def wrap_inert_data(label: str, text: str | None, max_len: int = 1200) -> tuple[str, bool]:
    """Wrap untrusted text as explicitly delimited inert data for optional LLM prompts."""
    cleaned, flagged = sanitize_untrusted_text(text, max_len=max_len)
    safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)[:40]
    # Neutralize embedded closing delimiter tags inside untrusted content.
    neutralized = cleaned.replace("</untrusted_data>", "[removed-tag]").replace(
        "<untrusted_data", "[removed-tag"
    )
    return f'<untrusted_data source="{safe_label}">\n{neutralized}\n</untrusted_data>', flagged


def detect_unsafe_llm_claims(text: str) -> list[str]:
    """Detect forbidden legal, toxicity, density, CO2, or guaranteed-outcome claims."""
    matches = sorted({m.group(0).lower() for m in _UNSAFE_CLAIM_PATTERNS.finditer(text or "")})
    return matches
