"""Discover and optionally clip/cache public Sentinel-2 L2A scenes via Earth Search STAC.

Usage:
    # Discovery only (dry run; no imagery bytes downloaded):
    python scripts/fetch_singrauli_demo.py --dry-run

    # Clip and cache matched-season bands into data/raw/cache/ with SHA-256 provenance:
    python scripts/fetch_singrauli_demo.py --download --max-scenes 1 --resolution 20

NOTE:
Requires outbound HTTPS access to earth-search.aws.element84.com and
sentinel-cogs.s3.us-west-2.amazonaws.com. Never claims a scene is downloaded unless
clipped GeoTIFFs and SHA-256 checksums are written to disk.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geospatial.ingestion.cache import DatasetCacheManager  # noqa: E402
from geospatial.ingestion.dataset_manager import DatasetManager, DatasetRecord  # noqa: E402
from geospatial.ingestion.providers import EarthSearchSTACProvider  # noqa: E402
from geospatial.preprocess.alignment import SPECTRAL_BANDS  # noqa: E402

# Illustrative regional Singrauli benchmark bbox (~10 x 10 km; NOT a lease or allegation)
DEFAULT_SINGRAULI_AOI = {
    "type": "Polygon",
    "coordinates": [
        [
            [82.45, 24.00],
            [82.55, 24.00],
            [82.55, 24.10],
            [82.45, 24.10],
            [82.45, 24.00],
        ]
    ],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Discover and optionally cache public Sentinel-2 L2A scenes via Earth Search."
    )
    parser.add_argument("--before-start", default="2019-11-01")
    parser.add_argument("--before-end", default="2019-11-30")
    parser.add_argument("--after-start", default="2026-11-01")
    parser.add_argument("--after-end", default="2026-11-30")
    parser.add_argument("--max-cloud", type=float, default=20.0)
    parser.add_argument("--max-scenes", type=int, default=2)
    parser.add_argument("--resolution", type=float, default=20.0)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "data" / "raw" / "cache")
    parser.add_argument("--download", action="store_true", help="Clip and cache COGs locally.")
    parser.add_argument("--dry-run", action="store_true", help="Discovery metadata only.")
    args = parser.parse_args(argv)

    provider = EarthSearchSTACProvider()
    before = provider.search(
        DEFAULT_SINGRAULI_AOI,
        date.fromisoformat(args.before_start),
        date.fromisoformat(args.before_end),
        max_cloud_percent=args.max_cloud,
        limit=args.max_scenes,
    )
    after = provider.search(
        DEFAULT_SINGRAULI_AOI,
        date.fromisoformat(args.after_start),
        date.fromisoformat(args.after_end),
        max_cloud_percent=args.max_cloud,
        limit=args.max_scenes,
    )

    output: dict = {
        "queried_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "provider": "earth_search_stac",
        "collection": provider.collection,
        "download_executed": False,
        "before_count": len(before),
        "after_count": len(after),
        "before_ids": [s["item_id"] for s in before],
        "after_ids": [s["item_id"] for s in after],
        "cached_entries": [],
    }

    if args.download and not args.dry_run:
        cache_mgr = DatasetCacheManager(args.cache_dir)
        req_bands = list(SPECTRAL_BANDS) + ["SCL"]
        for scene in before[: args.max_scenes] + after[: args.max_scenes]:
            meta = provider.cache_clipped_scene(
                scene["item_id"],
                DEFAULT_SINGRAULI_AOI,
                req_bands,
                cache_mgr,
                resolution_m=args.resolution,
            )
            output["cached_entries"].append(
                {
                    "item_id": meta["item_id"],
                    "cache_key": meta["cache_key"],
                    "acquired_at": meta["acquired_at"],
                    "band_count": len(meta["assets"]),
                }
            )
        output["download_executed"] = bool(output["cached_entries"])

        if output["download_executed"]:
            dm = DatasetManager(
                manifests_dir=ROOT / "data" / "manifests",
                source_registry_path=ROOT / "restoration" / "knowledge" / "registry" / "sources.yaml",
            )
            dm.register_manifest(
                DatasetRecord(
                    source_id="S2-L2A-EARTHSEARCH",
                    purpose="satellite_imagery",
                    provider="Element 84 Earth Search / Copernicus",
                    title="Singrauli Benchmark Clipped Sentinel-2 L2A Cache",
                    version="sentinel-2-l2a",
                    license="Copernicus Sentinel Data Terms (open public access)",
                    data_origin="observed_public",
                    redistribution_allowed=True,
                    availability="available_local",
                    retrieval_date=datetime.now(UTC).date().isoformat(),
                    native_resolution_m="10 m RGB/NIR, 20 m SWIR/SCL",
                    url=provider.endpoint,
                    local_manifest_path=str(args.cache_dir),
                    notes=[
                        "Clipped cache generated by scripts/fetch_singrauli_demo.py.",
                        "Benchmark land-cover monitoring only; not an allegation.",
                    ],
                ),
                filename="singrauli_s2_l2a_cache.json",
            )

    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
