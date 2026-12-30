"""Dataset registry & provenance manifest management for external geospatial inputs."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

VALID_ORIGINS = frozenset(
    {"observed_public", "observed_authorized", "derived", "synthetic_demo", "unknown"}
)
VALID_AVAILABILITY = frozenset(
    {
        "available_local",
        "catalogued_not_downloaded",
        "restricted_no_redistribution",
        "unavailable",
    }
)
VALID_PURPOSES = frozenset(
    {
        "satellite_imagery",
        "mine_footprint_label",
        "historical_forest_baseline",
        "context_overlay",
        "permit_boundary",
        "terrain_context",
        "soil_context",
        "hydrology_context",
        "synthetic_fixture",
    }
)


@dataclass
class DatasetRecord:
    source_id: str
    purpose: str
    provider: str
    title: str
    version: str
    license: str
    data_origin: str
    redistribution_allowed: bool
    availability: str
    retrieval_date: str | None = None
    crs: str | None = None
    native_resolution_m: str | None = None
    archive_sha256: str | None = None
    url: str | None = None
    local_manifest_path: str | None = None
    is_legal_boundary: bool = False
    notes: list[str] = field(default_factory=list)

    def validate(self) -> None:
        if not self.source_id or not self.license or not self.provider:
            raise ValueError("DatasetRecord requires non-empty source_id, provider, and license.")
        if self.data_origin not in VALID_ORIGINS:
            raise ValueError(f"Invalid data_origin: {self.data_origin!r}")
        if self.availability not in VALID_AVAILABILITY:
            raise ValueError(f"Invalid availability: {self.availability!r}")
        if self.purpose not in VALID_PURPOSES:
            raise ValueError(f"Invalid purpose: {self.purpose!r}")
        # Prevent conflating historical mine footprints with legal concession boundaries
        if self.purpose == "mine_footprint_label" and self.is_legal_boundary:
            raise ValueError(
                f"{self.source_id}: mine footprint inventories MUST NOT be marked as legal boundaries."
            )
        if self.availability == "restricted_no_redistribution" and self.redistribution_allowed:
            raise ValueError(
                f"{self.source_id}: restricted dataset cannot have redistribution_allowed=True."
            )


class DatasetManager:
    """Loads, validates, and persists external dataset manifests with license stewardship."""

    def __init__(self, manifests_dir: Path, source_registry_path: Path | None = None) -> None:
        self.manifests_dir = Path(manifests_dir).resolve()
        self.source_registry_path = Path(source_registry_path).resolve() if source_registry_path else None
        self.known_registry_ids: set[str] = set()
        if self.source_registry_path and self.source_registry_path.exists():
            data = yaml.safe_load(self.source_registry_path.read_text(encoding="utf-8")) or {}
            self.known_registry_ids = {
                str(s["source_id"]) for s in data.get("sources", []) if "source_id" in s
            }

    def list_manifests(self) -> list[dict[str, Any]]:
        """Load and validate all JSON dataset manifests under manifests_dir."""
        if not self.manifests_dir.exists():
            return []
        results: list[dict[str, Any]] = []
        for path in sorted(self.manifests_dir.glob("*.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.validate_manifest_dict(raw)
            results.append(raw)
        return results

    def validate_manifest_dict(self, data: dict[str, Any]) -> DatasetRecord:
        record = DatasetRecord(
            source_id=str(data.get("source_id", "")),
            purpose=str(data.get("purpose", "")),
            provider=str(data.get("provider", "")),
            title=str(data.get("title", "")),
            version=str(data.get("version", "")),
            license=str(data.get("license", "")),
            data_origin=str(data.get("data_origin", "unknown")),
            redistribution_allowed=bool(data.get("redistribution_allowed", False)),
            availability=str(data.get("availability", "unavailable")),
            retrieval_date=data.get("retrieval_date"),
            crs=data.get("crs"),
            native_resolution_m=data.get("native_resolution_m"),
            archive_sha256=data.get("archive_sha256"),
            url=data.get("url"),
            local_manifest_path=data.get("local_manifest_path"),
            is_legal_boundary=bool(data.get("is_legal_boundary", False)),
            notes=list(data.get("notes", [])),
        )
        record.validate()
        return record

    def register_manifest(self, record: DatasetRecord, filename: str | None = None) -> Path:
        """Validate and persist a dataset provenance manifest JSON file."""
        record.validate()
        self.manifests_dir.mkdir(parents=True, exist_ok=True)
        safe_name = filename or f"{record.source_id.lower().replace('/', '_')}.json"
        if Path(safe_name).name != safe_name or not safe_name.endswith(".json"):
            raise ValueError(f"Unsafe manifest filename: {safe_name!r}")
        out = (self.manifests_dir / safe_name).resolve()
        if self.manifests_dir not in out.parents:
            raise ValueError("Manifest path escapes manifests_dir.")
        payload = asdict(record)
        payload["registered_in_source_registry"] = (
            record.source_id in self.known_registry_ids if self.known_registry_ids else None
        )
        out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return out
