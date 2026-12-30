"""CLI tool to verify TerraShield evidence bundle ZIP archives.

Usage:
    python -m evidence.verify_cli path/to/BND-XXXX.zip [--expected-manifest-sha256 HEX] [--public-key pub.pem]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evidence.manifest.builder import verify_evidence_bundle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a TerraShield evidence bundle ZIP.")
    parser.add_argument("bundle_zip", type=Path, help="Path to evidence bundle .zip archive")
    parser.add_argument(
        "--expected-manifest-sha256",
        type=str,
        default=None,
        help="Optional recorded manifest.json SHA-256 hex digest",
    )
    parser.add_argument(
        "--public-key",
        type=Path,
        default=None,
        help="Optional Ed25519 public key PEM file for signature verification",
    )
    args = parser.parse_args(argv)
    pub_pem = args.public_key.read_bytes() if args.public_key else None
    result = verify_evidence_bundle(
        zip_path=args.bundle_zip,
        expected_manifest_sha256=args.expected_manifest_sha256,
        public_key_pem=pub_pem,
    )
    printable = dict(result)
    printable["checked_at"] = result["checked_at"].isoformat()
    print(json.dumps(printable, indent=2))
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
