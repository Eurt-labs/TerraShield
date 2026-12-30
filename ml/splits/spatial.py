"""Spatial-block dataset splitter preventing train/val/test site leakage."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SiteRecord:
    site_id: str
    region: str
    block_key: str
    country: str = ""
    bbox: tuple[float, float, float, float] | None = None


def assign_spatial_splits(
    records: list[SiteRecord],
    holdout_countries: set[str] | None = None,
    val_fraction: float = 0.15,
    test_fraction: float = 0.15,
    seed: str = "terrashield-split-v1",
) -> dict[str, list[SiteRecord]]:
    """Assign records deterministically by block_key so co-located tiles never split."""
    if not (0.0 <= val_fraction < 1.0) or not (0.0 <= test_fraction < 1.0):
        raise ValueError("val_fraction and test_fraction must be in [0, 1).")
    if val_fraction + test_fraction >= 1.0:
        raise ValueError("val_fraction + test_fraction must be strictly less than 1.0.")

    holdout_set = {c.strip().lower() for c in (holdout_countries or set())}
    splits: dict[str, list[SiteRecord]] = {
        "train": [],
        "val": [],
        "test": [],
        "india_holdout": [],
    }
    block_assignment: dict[str, str] = {}

    for rec in records:
        if rec.country and rec.country.strip().lower() in holdout_set:
            splits["india_holdout"].append(rec)
            continue
        bkey = rec.block_key
        if bkey not in block_assignment:
            digest = hashlib.sha256(f"{seed}:{bkey}".encode()).digest()
            u = int.from_bytes(digest[:4], "big") / 2**32
            if u < test_fraction:
                block_assignment[bkey] = "test"
            elif u < test_fraction + val_fraction:
                block_assignment[bkey] = "val"
            else:
                block_assignment[bkey] = "train"
        splits[block_assignment[bkey]].append(rec)
    return splits


def _bboxes_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def verify_no_spatial_leakage(splits: dict[str, list[SiteRecord]]) -> None:
    """Assert zero shared block_keys, site_ids, or overlapping bboxes across split partitions."""
    names = list(splits.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            na, nb = names[i], names[j]
            blocks_a = {r.block_key for r in splits[na]}
            blocks_b = {r.block_key for r in splits[nb]}
            shared_blocks = blocks_a & blocks_b
            if shared_blocks:
                raise ValueError(
                    f"Spatial block leakage detected between {na} and {nb}: {sorted(shared_blocks)}"
                )
            sites_a = {r.site_id for r in splits[na]}
            sites_b = {r.site_id for r in splits[nb]}
            shared_sites = sites_a & sites_b
            if shared_sites:
                raise ValueError(
                    f"Site ID leakage detected between {na} and {nb}: {sorted(shared_sites)}"
                )
            for ra in splits[na]:
                if ra.bbox is None:
                    continue
                for rb in splits[nb]:
                    if rb.bbox is not None and _bboxes_overlap(ra.bbox, rb.bbox):
                        raise ValueError(
                            f"Bounding-box overlap leakage between {na}:{ra.site_id} and "
                            f"{nb}:{rb.site_id}"
                        )


def save_split_manifest(
    splits: dict[str, list[SiteRecord]],
    output_path: Path,
    *,
    seed: str,
) -> dict[str, Any]:
    """Write deterministic JSON split manifest with SHA-256 hash after verifying zero leakage."""
    verify_no_spatial_leakage(splits)
    body = {
        "seed": seed,
        "counts": {k: len(v) for k, v in splits.items()},
        "splits": {
            k: [
                {
                    "site_id": r.site_id,
                    "region": r.region,
                    "block_key": r.block_key,
                    "country": r.country,
                    "bbox": list(r.bbox) if r.bbox is not None else None,
                }
                for r in sorted(v, key=lambda rec: (rec.block_key, rec.site_id))
            ]
            for k, v in sorted(splits.items())
        },
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    split_sha = hashlib.sha256(canonical).hexdigest()
    body["split_sha256"] = split_sha
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return body
