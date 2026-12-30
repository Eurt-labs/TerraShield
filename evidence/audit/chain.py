"""Append-only audit event hashing and chain verification helpers."""

from __future__ import annotations

from typing import Any

from evidence.manifest.builder import canonical_json_bytes, sha256_bytes


def compute_event_hashes(
    *,
    entity_type: str,
    entity_id: str,
    entity_version: int,
    actor_id: str,
    actor_role: str,
    action: str,
    previous_state: str | None,
    new_state: str | None,
    reason: str | None,
    payload: dict[str, Any],
    previous_event_hash: str | None,
    created_at_iso: str,
) -> tuple[str, str]:
    """Compute (payload_sha256, chained_event_hash) deterministically."""
    payload_sha = sha256_bytes(canonical_json_bytes(payload))
    envelope = {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "entity_version": entity_version,
        "actor_id": actor_id,
        "actor_role": actor_role,
        "action": action,
        "previous_state": previous_state,
        "new_state": new_state,
        "reason": reason,
        "payload_sha256": payload_sha,
        "previous_event_hash": previous_event_hash,
        "created_at": created_at_iso,
    }
    event_hash = sha256_bytes(canonical_json_bytes(envelope))
    return payload_sha, event_hash


def verify_audit_chain(events: list[dict[str, Any]]) -> tuple[bool, int | None]:
    """Verify hash-chain continuity across ordered audit events."""
    prev_hash: str | None = None
    for idx, ev in enumerate(events):
        if ev.get("previous_event_hash") != prev_hash:
            return False, idx
        envelope = {
            "entity_type": ev["entity_type"],
            "entity_id": ev["entity_id"],
            "entity_version": ev["entity_version"],
            "actor_id": ev["actor_id"],
            "actor_role": ev["actor_role"],
            "action": ev["action"],
            "previous_state": ev.get("previous_state"),
            "new_state": ev.get("new_state"),
            "reason": ev.get("reason"),
            "payload_sha256": ev["payload_sha256"],
            "previous_event_hash": ev.get("previous_event_hash"),
            "created_at": ev["created_at"],
        }
        expected = sha256_bytes(canonical_json_bytes(envelope))
        if ev.get("event_hash") != expected:
            return False, idx
        prev_hash = ev["event_hash"]
    return True, None
