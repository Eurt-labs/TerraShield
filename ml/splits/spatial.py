"""Spatial-block dataset splitter preventing train/val/test site leakage."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class SiteRecord:
    site_id: str
    region: str
    block_key: str
    country: str = ""


def assign_spatial_splits(
    records: list[SiteRecord],
    holdout_countries: set[str] | None = None,
    val_fraction: float = 0.15,
    test_fraction: float = 0.15,
    seed: str = "terrashield-split-v1",
) -> dict[str, list[SiteRecord]]:
    """Assign records deterministically by block_key so co-located tiles never split."""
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
