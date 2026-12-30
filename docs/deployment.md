# Deployment & Environment Guide

## Local Offline Development (P0 Default — Recommended)
No Docker, cloud account, database server, or external API key is needed.
- Python 3.12 + `uv` (`uv sync --extra dev --extra signing`)
- Node 22 + `npm` (`cd apps/web && npm ci`)
- SQLite WAL database created automatically at `DATABASE_URL` (`./data/runtime/terrashield.db`).
- Run `uv run python scripts/seed_demo.py` to regenerate the deterministic synthetic demo fixture.

## Optional Docker Compose
A starter [`docker-compose.yml`](../docker-compose.yml) is provided for teams running Docker.
It has **not** been executed in this local workspace because Docker is not installed.

## Production Hardening Checklist (Before Any Non-Local Deployment)
- [ ] Set `APP_ENV=production`, `APP_MODE=live_authorized`, and `DEMO_AUTH_ENABLED=false`.
- [ ] Replace local HMAC demo auth with real IdP / OAuth2 / OIDC authentication and rotate `AUTH_SECRET`.
- [ ] Switch persistence to PostgreSQL + PostGIS using `services/api/migrations/002_postgis_target.sql`, enforcing `INSERT, SELECT`-only grants on `audit_events`.
- [ ] Move raster/export artifacts to private object storage with short-lived presigned URLs.
- [ ] Replace `BoundedJobRunner` thread pool with a durable queue (Redis/Celery/Cloud Tasks).
- [ ] Configure TLS, narrow `ALLOWED_ORIGINS`, request rate limits, and external secret management.
- [ ] Store Ed25519 signing keys in a KMS/HSM — never on disk in source control.
- [ ] Complete license verification for every dataset, weight file, and boundary overlay before serving publicly.
