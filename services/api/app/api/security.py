"""Cybersecurity helpers: rate limiting, filename sanitization, and structured safe logging."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import deque
from pathlib import Path

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_SAFE_REQ_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")
logger = logging.getLogger("terrashield.api")


def sanitize_request_id(raw: str | None) -> str | None:
    """Strip unsafe characters from incoming X-Request-ID values to prevent log/header injection."""
    if not raw:
        return None
    cleaned = _SAFE_REQ_ID_RE.sub("", str(raw))[:64]
    return cleaned or None


def sanitize_download_filename(filename: str) -> str:
    """Produce a safe ASCII basename for Content-Disposition headers."""
    base = Path(filename).name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "artifact.bin"


def sanitize_free_text(text: str | None, max_len: int = 2000) -> str:
    """Strip null bytes and control characters while keeping readable text/newlines."""
    if not text:
        return ""
    cleaned = "".join(ch for ch in str(text) if ch in ("\n", "\r", "\t") or ord(ch) >= 32)
    return cleaned.strip()[:max_len]


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP.

    Designed for single-process P0 modular monolith; replace with Redis-backed limiter
    for multi-instance deployments.
    """

    def __init__(self, max_requests: int = 180, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = float(window_seconds)
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            dq = self._hits.setdefault(key, deque())
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def log_http_event(
    *,
    request_id: str,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    actor_role: str | None = None,
) -> None:
    """Emit safely serialized structured JSON log entry with non-sensitive fields only."""
    logger.info(
        json.dumps(
            {
                "event": "http_request",
                "request_id": request_id,
                "method": method,
                "path": sanitize_free_text(path, max_len=240),
                "status": int(status_code),
                "duration_ms": round(float(duration_ms), 2),
                "actor_role": actor_role or "anonymous",
            },
            separators=(",", ":"),
        )
    )
