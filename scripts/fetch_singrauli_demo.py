# TerraShield 2.0 — Optional Live STAC Fetch Helper (Skeleton)
# Purpose: Documented boundary for future cached Singrauli Sentinel-2 L2A COG fetching.
# Not executed automatically and requires explicit user opt-in + outbound HTTPS.

"""Optional helper to discover Sentinel-2 L2A scenes for a small AOI via Earth Search STAC.

Run manually with network access:
    python scripts/fetch_singrauli_demo.py --dry-run

Does NOT claim scenes have been downloaded or validated until explicitly executed.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geospatial.ingestion.providers import EarthSearchSTACProvider  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover public Sentinel-2 L2A scenes via Earth Search STAC.")
    parser.add_argument("--before-start", default="2019-11-01")
    parser.add_argument("--before-end", default="2019-11-30")
    parser.add_argument("--after-start", default="2026-11-01")
    parser.add_argument("--after-end", default="2026-11-30")
    parser.add_argument("--max-cloud", type=float, default=20.0)
    parser.add_argument("--dry-run", action="store_true", help="List matching STAC items only (default).")
    args = parser.parse_args()

    # Illustrative regional Singrauli test bbox (NOT a concession or allegation)
    aoi = {
        "type": "Polygon",
        "coordinates": [[[82.45, 24.00], [82.55, 24.00], [82.55, 24.10], [82.45, 24.10], [82.45, 24.00]]],
    }
    provider = EarthSearchSTACProvider()
    before = provider.search(
        aoi,
        date.fromisoformat(args.before_start),
        date.fromisoformat(args.before_end),
        max_cloud_percent=args.max_cloud,
        limit=5,
    )
    after = provider.search(
        aoi,
        date.fromisoformat(args.after_start),
        date.fromisoformat(args.after_end),
        max_cloud_percent=args.max_cloud,
        limit=5,
    )
    print(
        json.dumps(
            {
                "note": "Discovery metadata only; COG clipping/caching is not yet implemented.",
                "before_count": len(before),
                "after_count": len(after),
                "before_ids": [s["item_id"] for s in before],
                "after_ids": [s["item_id"] for s in after],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
