"""Content-addressed local raster cache with SHA-256 integrity checks."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from geospatial.ingestion.validation import compute_aoi_hash

CHUNK_SIZE = 65_536


def sha256_file(path: Path) -> tuple[str, int]:
    """Compute streaming SHA-256 hex digest and byte size of a file."""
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


def compute_cache_key(
    *,
    item_id: str,
    aoi_geojson: dict[str, Any],
    bands: list[str],
    resolution_m: float,
    pipeline_version: str = "baseline-v1",
) -> str:
    """Build deterministic cache key from immutable scene ID, AOI, bands, and config."""
    payload = {
        "item_id": item_id,
        "aoi_sha256": compute_aoi_hash(aoi_geojson),
        "bands": sorted(bands),
        "resolution_m": round(float(resolution_m), 4),
        "pipeline_version": pipeline_version,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


class DatasetCacheManager:
    """Manages content-addressed local GeoTIFF caches without persisting expiring URLs."""

    def __init__(self, cache_root: Path) -> None:
        self.cache_root = Path(cache_root).resolve()
        self.cache_root.mkdir(parents=True, exist_ok=True)

    def _entry_dir(self, cache_key: str) -> Path:
        if not cache_key or any(c not in "0123456789abcdef" for c in cache_key.lower()):
            raise ValueError(f"Invalid cache key format: {cache_key!r}")
        target = (self.cache_root / cache_key.lower()).resolve()
        if self.cache_root not in target.parents:
            raise ValueError(f"Cache path escapes cache root: {cache_key!r}")
        return target

    def write_entry_metadata(
        self,
        cache_key: str,
        *,
        scene_descriptor: dict[str, Any],
        band_files: dict[str, dict[str, Any]],
        aoi_geojson: dict[str, Any],
        resolution_m: float,
        pipeline_version: str = "baseline-v1",
    ) -> dict[str, Any]:
        """Persist checksummed cache metadata for a clipped scene (strips expiring hrefs)."""
        entry_dir = self._entry_dir(cache_key)
        entry_dir.mkdir(parents=True, exist_ok=True)

        assets_record: dict[str, dict[str, Any]] = {}
        for band, meta in sorted(band_files.items()):
            abs_path = Path(meta["resolved_path"]).resolve()
            if entry_dir not in abs_path.parents and abs_path != entry_dir:
                raise ValueError(f"Cached band file escapes entry dir: {abs_path}")
            digest, size = sha256_file(abs_path)
            assets_record[band] = {
                "local_path": abs_path.relative_to(entry_dir).as_posix(),
                "scale": float(meta.get("scale", 1.0)),
                "offset": float(meta.get("offset", 0.0)),
                "nodata": meta.get("nodata"),
                "native_resolution_m": meta.get("native_resolution_m"),
                "bytes": size,
                "sha256": digest,
            }

        # Copy immutable identity metadata only — never persist expiring signed URLs
        clean_meta = {
            "cache_key": cache_key,
            "provider": scene_descriptor.get("provider"),
            "collection": scene_descriptor.get("collection"),
            "item_id": scene_descriptor["item_id"],
            "acquired_at": scene_descriptor.get("acquired_at"),
            "processing_level": scene_descriptor.get("processing_level", "L2A"),
            "processing_baseline": scene_descriptor.get("processing_baseline"),
            "epsg": scene_descriptor.get("epsg"),
            "cloud_cover_percent": scene_descriptor.get("cloud_cover_percent"),
            "license": scene_descriptor.get("license"),
            "data_origin": scene_descriptor.get("data_origin", "observed_public"),
            "bbox": scene_descriptor.get("bbox"),
            "geometry": scene_descriptor.get("geometry"),
            "aoi_sha256": compute_aoi_hash(aoi_geojson),
            "resolution_m": float(resolution_m),
            "pipeline_version": pipeline_version,
            "cached_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "assets": assets_record,
        }
        meta_path = entry_dir / "metadata.json"
        meta_path.write_text(json.dumps(clean_meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return clean_meta

    def load_entry(self, cache_key: str) -> dict[str, Any] | None:
        """Load cached scene metadata if present."""
        meta_path = self._entry_dir(cache_key) / "metadata.json"
        if not meta_path.exists():
            return None
        return json.loads(meta_path.read_text(encoding="utf-8"))

    def verify_entry(self, cache_key: str) -> tuple[bool, list[str]]:
        """Verify SHA-256 and byte sizes for every band recorded in a cached entry."""
        entry_dir = self._entry_dir(cache_key)
        meta = self.load_entry(cache_key)
        if meta is None:
            return False, ["metadata.json missing"]
        errors: list[str] = []
        for band, asset in meta.get("assets", {}).items():
            rel = asset.get("local_path", "")
            target = (entry_dir / rel).resolve()
            if entry_dir not in target.parents:
                errors.append(f"{band}: path traversal rejected ({rel})")
                continue
            if not target.exists():
                errors.append(f"{band}: file missing ({rel})")
                continue
            digest, size = sha256_file(target)
            if digest != asset.get("sha256") or size != int(asset.get("bytes", -1)):
                errors.append(f"{band}: checksum or size mismatch ({rel})")
        return len(errors) == 0, errors

    def resolve_cached_assets(self, cache_key: str) -> dict[str, dict[str, Any]]:
        """Return resolved local band asset metadata after verifying integrity."""
        ok, errs = self.verify_entry(cache_key)
        if not ok:
            raise ValueError(f"Cached entry {cache_key} failed verification: {errs}")
        entry_dir = self._entry_dir(cache_key)
        meta = self.load_entry(cache_key) or {}
        out: dict[str, dict[str, Any]] = {}
        for band, asset in meta.get("assets", {}).items():
            item = dict(asset)
            item["resolved_path"] = str((entry_dir / asset["local_path"]).resolve())
            out[band] = item
        return out

    def entry_dir(self, cache_key: str) -> Path:
        """Public validated path to a cache entry directory."""
        return self._entry_dir(cache_key)
