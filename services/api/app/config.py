"""Application configuration loaded from environment and YAML config files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_mode: str = "offline_demo"
    database_url: str = "sqlite:///./data/runtime/terrashield.db"
    data_root: str = "./data"
    demo_manifest_path: str = "./data/demo/manifest.json"
    runtime_export_dir: str = "./data/exports"

    stac_endpoint: str = "https://earth-search.aws.element84.com/v1"
    stac_collection: str = "sentinel-2-l2a"
    stac_allowed_hosts: str = "earth-search.aws.element84.com,sentinel-cogs.s3.us-west-2.amazonaws.com"

    max_aoi_km2: float = 250.0
    max_scenes_per_window: int = 5
    max_job_workers: int = 2
    max_window_days: int = 120
    max_upload_bytes: int = 5242880

    pipeline_config_path: str = "./configs/thresholds.yaml"
    ranking_config_path: str = "./configs/ranking.yaml"
    restoration_rules_path: str = "./restoration/knowledge/rules"
    source_registry_path: str = "./restoration/knowledge/registry/sources.yaml"

    recommendation_mode: str = "rules"
    llm_provider: str = "disabled"
    llm_api_key: str = ""

    auth_secret: str = "change-me-local-dev-only-not-for-production"
    demo_auth_enabled: bool = True

    evidence_signing_enabled: bool = False
    evidence_signing_key_path: str = ""
    evidence_public_key_path: str = ""

    rate_limit_requests_per_minute: int = 180
    rate_limit_enabled: bool = True

    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    def validate_security_posture(self) -> None:
        """Fail fast if insecure demo defaults are enabled outside offline_demo / dev."""
        is_prod = self.app_env.lower() == "production" or self.app_mode.lower() != "offline_demo"
        if not is_prod:
            return
        if self.demo_auth_enabled:
            raise ValueError(
                "SECURITY_MISCONFIGURATION: DEMO_AUTH_ENABLED must be false in non-demo/production mode."
            )
        if (
            not self.auth_secret
            or "change-me" in self.auth_secret.lower()
            or len(self.auth_secret) < 32
        ):
            raise ValueError(
                "SECURITY_MISCONFIGURATION: AUTH_SECRET must be a strong random value (>=32 chars) "
                "in non-demo/production mode."
            )

    def resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def db_path(self) -> Path:
        url = self.database_url
        if url.startswith("sqlite:///"):
            raw = url[len("sqlite:///") :]
            p = Path(raw)
            return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()
        raise ValueError(f"Unsupported DATABASE_URL for offline SQLite adapter: {url}")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def allowed_stac_hosts(self) -> set[str]:
        return {h.strip().lower() for h in self.stac_allowed_hosts.split(",") if h.strip()}

    def load_yaml(self, path_str: str) -> dict[str, Any]:
        path = self.resolve_path(path_str)
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        return data if isinstance(data, dict) else {}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
