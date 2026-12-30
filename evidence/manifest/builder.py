"""Canonical JSON evidence manifests, SHA-256 hashing, ZIP packaging, and verification."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

CHUNK_SIZE = 65_536


def canonical_json_bytes(obj: Any) -> bytes:
    """Serialize deterministically: UTF-8, sorted keys, compact separators, no NaN."""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return text.encode("utf-8")


def sha256_file(path: Path) -> tuple[str, int]:
    """Compute streaming SHA-256 hex digest and exact byte size of a file."""
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_safe_archive_path(rel_path: str) -> bool:
    """Reject absolute paths, backslashes, drive prefixes, and parent traversal."""
    if not rel_path or "\\" in rel_path or rel_path.startswith("/") or "\x00" in rel_path:
        return False
    p = PurePosixPath(rel_path)
    if p.is_absolute() or ":" in p.parts[0]:
        return False
    return all(part not in ("", ".", "..") for part in p.parts)


def build_manifest(
    *,
    case_id: str,
    case_revision: int,
    data_origin: str,
    analysis_job_id: str,
    source_items: list[dict[str, Any]],
    analysis_parameters: dict[str, Any],
    algorithm_version: str,
    model_id: str | None,
    crs: str | None,
    resolution_m: float,
    valid_coverage_fraction: float | None,
    review_state: str,
    audit_event_ids: list[str],
    files: list[tuple[str, Path, str]],
    code_commit: str | None = None,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """Build deterministic manifest dict referencing actual byte hashes of every payload file."""
    ts = (created_at or datetime.now(UTC)).astimezone(UTC).isoformat().replace("+00:00", "Z")
    entries: list[dict[str, Any]] = []
    for rel_path, abs_path, media_type in sorted(files, key=lambda x: x[0]):
        if not is_safe_archive_path(rel_path):
            raise ValueError(f"Unsafe manifest relative path rejected: {rel_path}")
        digest, size = sha256_file(abs_path)
        entries.append(
            {
                "path": rel_path,
                "media_type": media_type,
                "bytes": size,
                "sha256": digest,
            }
        )

    return {
        "schema_version": "1.0",
        "case_id": case_id,
        "case_revision": case_revision,
        "data_origin": data_origin,
        "created_at": ts,
        "analysis_job_id": analysis_job_id,
        "algorithm_version": algorithm_version,
        "model_id": model_id,
        "code_commit": code_commit,
        "measurement_crs": crs,
        "effective_grid_resolution_m": resolution_m,
        "valid_coverage_fraction": valid_coverage_fraction,
        "review_state": review_state,
        "source_items": source_items,
        "analysis_parameters": analysis_parameters,
        "audit_event_ids": audit_event_ids,
        "files": entries,
        "disclaimer": (
            "SHA-256 hashes verify byte integrity relative to this manifest. They do not "
            "establish original source authenticity, chain-of-custody admissibility, or legal guilt."
        ),
    }


def write_evidence_bundle(
    output_zip: Path,
    manifest: dict[str, Any],
    files: list[tuple[str, Path, str]],
    signature_metadata: dict[str, Any] | None = None,
) -> tuple[str, int, str]:
    """Write deterministic ZIP bundle containing payload files, manifest.json, and optional sig.

    Returns (bundle_sha256, bundle_bytes, manifest_sha256).
    """
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    manifest_bytes = canonical_json_bytes(manifest)
    manifest_sha = sha256_bytes(manifest_bytes)

    with zipfile.ZipFile(output_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path, abs_path, _ in sorted(files, key=lambda x: x[0]):
            if not is_safe_archive_path(rel_path):
                raise ValueError(f"Unsafe zip entry rejected: {rel_path}")
            zinfo = zipfile.ZipInfo(rel_path, date_time=(2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            with abs_path.open("rb") as src:
                zf.writestr(zinfo, src.read())

        m_info = zipfile.ZipInfo("manifest.json", date_time=(2026, 1, 1, 0, 0, 0))
        m_info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(m_info, manifest_bytes)

        if signature_metadata is not None:
            sig_info = zipfile.ZipInfo("manifest.sig.json", date_time=(2026, 1, 1, 0, 0, 0))
            sig_info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(sig_info, canonical_json_bytes(signature_metadata))

    bundle_sha, bundle_bytes = sha256_file(output_zip)
    return bundle_sha, bundle_bytes, manifest_sha


def verify_evidence_bundle(
    zip_path: Path,
    expected_manifest_sha256: str | None = None,
    public_key_pem: bytes | None = None,
    max_total_uncompressed_bytes: int = 100 * 1024 * 1024,
) -> dict[str, Any]:
    """Verify ZIP archive safety, manifest hashes, unexpected files, and optional Ed25519 sig."""
    now = datetime.now(UTC)
    mismatched: list[str] = []
    missing: list[str] = []
    unexpected: list[str] = []
    rejected: list[str] = []
    checked_files = 0
    sig_checked = False
    sig_valid: bool | None = None
    manifest_sha: str | None = None

    if not zip_path.exists():
        return {
            "verified": False,
            "status": "failed",
            "checked_files": 0,
            "mismatched_files": [],
            "missing_files": ["<bundle_zip>"],
            "unexpected_files": [],
            "rejected_paths": [],
            "signature_checked": False,
            "signature_valid": None,
            "manifest_sha256_computed": None,
            "checked_at": now,
        }

    with zipfile.ZipFile(zip_path, mode="r") as zf:
        total_uncompressed = 0
        present_names: set[str] = set()
        seen_raw_names: set[str] = set()
        for info in zf.infolist():
            name = info.filename
            if name in seen_raw_names:
                rejected.append(f"<duplicate_entry:{name}>")
                continue
            seen_raw_names.add(name)
            if not is_safe_archive_path(name) or (info.external_attr >> 16) & 0o170000 == 0o120000:
                rejected.append(name)
                continue
            total_uncompressed += info.file_size
            if total_uncompressed > max_total_uncompressed_bytes:
                rejected.append(f"<zip_bomb_limit_exceeded:{name}>")
                return {
                    "verified": False,
                    "status": "failed",
                    "checked_files": 0,
                    "mismatched_files": [],
                    "missing_files": [],
                    "unexpected_files": [],
                    "rejected_paths": rejected,
                    "signature_checked": False,
                    "signature_valid": None,
                    "manifest_sha256_computed": None,
                    "checked_at": now,
                }
            present_names.add(name)

        if rejected or "manifest.json" not in present_names:
            if "manifest.json" not in present_names:
                missing.append("manifest.json")
            return {
                "verified": False,
                "status": "failed",
                "checked_files": 0,
                "mismatched_files": [],
                "missing_files": missing,
                "unexpected_files": [],
                "rejected_paths": rejected,
                "signature_checked": False,
                "signature_valid": None,
                "manifest_sha256_computed": None,
                "checked_at": now,
            }

        raw_manifest = zf.read("manifest.json")
        manifest_sha = sha256_bytes(raw_manifest)
        if expected_manifest_sha256 and manifest_sha != expected_manifest_sha256:
            mismatched.append("manifest.json")

        manifest = json.loads(raw_manifest.decode("utf-8"))
        listed_paths: set[str] = set()
        actual_streamed_total = len(raw_manifest)

        for entry in manifest.get("files", []):
            rel_path = entry["path"]
            if not is_safe_archive_path(rel_path):
                rejected.append(rel_path)
                continue
            listed_paths.add(rel_path)
            if rel_path not in present_names:
                missing.append(rel_path)
                continue
            h = hashlib.sha256()
            size = 0
            with zf.open(rel_path, "r") as member:
                while True:
                    chunk = member.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    actual_streamed_total += len(chunk)
                    if actual_streamed_total > max_total_uncompressed_bytes:
                        rejected.append(f"<zip_bomb_limit_exceeded:{rel_path}>")
                        return {
                            "verified": False,
                            "status": "failed",
                            "checked_files": checked_files,
                            "mismatched_files": mismatched,
                            "missing_files": missing,
                            "unexpected_files": unexpected,
                            "rejected_paths": rejected,
                            "signature_checked": False,
                            "signature_valid": None,
                            "manifest_sha256_computed": manifest_sha,
                            "checked_at": now,
                        }
                    h.update(chunk)
                    size += len(chunk)
            checked_files += 1
            if h.hexdigest() != entry["sha256"] or size != int(entry["bytes"]):
                mismatched.append(rel_path)

        allowed_meta = {"manifest.json", "manifest.sig.json"}
        for name in sorted(present_names - listed_paths - allowed_meta):
            unexpected.append(name)

        if "manifest.sig.json" in present_names and public_key_pem is not None:
            from evidence.sign.ed25519 import verify_signature_bytes

            sig_checked = True
            try:
                sig_obj = json.loads(zf.read("manifest.sig.json").decode("utf-8"))
                sig_valid = verify_signature_bytes(
                    canonical_payload=raw_manifest,
                    signature_b64=sig_obj["signature_b64"],
                    public_key_pem=public_key_pem,
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                sig_valid = False

    verified = (
        not mismatched
        and not missing
        and not unexpected
        and not rejected
        and (sig_valid is not False)
    )
    return {
        "verified": verified,
        "status": "verified" if verified else "failed",
        "checked_files": checked_files,
        "mismatched_files": mismatched,
        "missing_files": missing,
        "unexpected_files": unexpected,
        "rejected_paths": rejected,
        "signature_checked": sig_checked,
        "signature_valid": sig_valid,
        "manifest_sha256_computed": manifest_sha,
        "checked_at": now,
    }


def safe_resolve_child(base_dir: Path, filename: str) -> Path:
    """Resolve a filename safely within base_dir without allowing path traversal."""
    if os.path.basename(filename) != filename or not filename or filename in (".", ".."):
        raise ValueError(f"Unsafe filename rejected: {filename}")
    base = base_dir.resolve()
    target = (base / filename).resolve()
    if base not in target.parents:
        raise ValueError(f"Resolved path escapes target directory: {filename}")
    return target
