"""Local demo RBAC and signed-token authentication adapter.

In offline_demo mode (DEMO_AUTH_ENABLED=true), callers may select an explicitly labeled
demo role via HMAC token or X-Demo-Role header. Unauthenticated actions are NEVER
presented as official government or legal approvals.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings
from app.domain.enums import UserRole
from app.domain.workflows import has_permission


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: UserRole
    is_demo_identity: bool


def issue_demo_token(actor_id: str, role: UserRole, secret: str, ttl_hours: int = 12) -> str:
    payload = {
        "sub": actor_id,
        "role": role.value,
        "demo": True,
        "exp": int((datetime.now(UTC) + timedelta(hours=ttl_hours)).timestamp()),
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return f"{raw.decode('ascii')}.{sig}"


def verify_demo_token(token: str, secret: str) -> ActorContext | None:
    try:
        raw_b64, sig = token.split(".", 1)
        expected = hmac.new(secret.encode("utf-8"), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw_b64.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(datetime.now(UTC).timestamp()):
            return None
        return ActorContext(
            actor_id=str(payload["sub"]),
            role=UserRole(payload["role"]),
            is_demo_identity=bool(payload.get("demo", True)),
        )
    except Exception:  # noqa: BLE001
        return None


def get_current_actor(
    authorization: str | None = Header(default=None),
    x_demo_role: str | None = Header(default=None, alias="X-Demo-Role"),
    x_demo_actor: str | None = Header(default=None, alias="X-Demo-Actor"),
    settings: Settings = Depends(get_settings),
) -> ActorContext:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        actor = verify_demo_token(token, settings.auth_secret)
        if actor is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired bearer token.",
            )
        return actor

    if settings.demo_auth_enabled and settings.app_mode == "offline_demo":
        role_val = (x_demo_role or UserRole.DEMO_VIEWER.value).strip().lower()
        try:
            role = UserRole(role_val)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown demo role: {role_val}",
            ) from exc
        actor_id = "".join(ch for ch in (x_demo_actor or f"demo-{role.value}") if ord(ch) >= 32 and ch not in {'"', '\\'}).strip()[:64] or f"demo-{role.value}"
        return ActorContext(actor_id=actor_id, role=role, is_demo_identity=True)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )


def require_permission(actor: ActorContext, permission: str) -> None:
    if not has_permission(actor.role, permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Role '{actor.role.value}' lacks permission '{permission}'. "
                "Switch to an authorized role in local demo mode or authenticate."
            ),
        )
