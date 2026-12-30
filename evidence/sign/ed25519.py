"""Optional Ed25519 manifest signing adapter (disabled by default)."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )

    CRYPTO_AVAILABLE = True
except ImportError:  # pragma: no cover
    CRYPTO_AVAILABLE = False


def sign_manifest_bytes(canonical_payload: bytes, private_key_path: Path) -> dict[str, Any]:
    if not CRYPTO_AVAILABLE:
        raise RuntimeError("cryptography package is not installed; Ed25519 signing unavailable.")
    key_bytes = private_key_path.read_bytes()
    priv = serialization.load_pem_private_key(key_bytes, password=None)
    if not isinstance(priv, Ed25519PrivateKey):
        raise ValueError("Provided key file is not an Ed25519 private key.")
    sig = priv.sign(canonical_payload)
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    key_id = hashlib.sha256(pub_pem).hexdigest()[:16]
    return {
        "algorithm": "Ed25519",
        "key_id": key_id,
        "signature_b64": base64.b64encode(sig).decode("ascii"),
    }


def verify_signature_bytes(
    canonical_payload: bytes, signature_b64: str, public_key_pem: bytes
) -> bool:
    if not CRYPTO_AVAILABLE:
        return False
    try:
        pub = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(pub, Ed25519PublicKey):
            return False
        sig = base64.b64decode(signature_b64.encode("ascii"))
        pub.verify(sig, canonical_payload)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def derive_public_key_pem(private_key_path: Path) -> bytes:
    """Derive Ed25519 public key PEM bytes from a protected local private key."""
    if not CRYPTO_AVAILABLE:
        raise RuntimeError("cryptography package is not installed.")
    priv = serialization.load_pem_private_key(private_key_path.read_bytes(), password=None)
    if not isinstance(priv, Ed25519PrivateKey):
        raise ValueError("Provided key file is not an Ed25519 private key.")
    return priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
