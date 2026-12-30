# Setup, Deployment & Troubleshooting Guide (`v1.0.0-qa-integration`)

## 1. Local Offline Setup (P0 Default — Recommended)
Zero Docker, cloud accounts, database servers, or external API keys required.

- **Prerequisites:** Python 3.12+ with [`uv`](https://docs.astral.sh/uv/), Node.js 22+ with `npm`
  (on Windows PowerShell with script execution disabled, use `npm.cmd`).

```bash
# 1. Configure safe local defaults
cp .env.example .env

# 2. Install locked Python environment (90 resolved packages)
uv sync --extra dev --extra signing

# 3. Verify/regenerate deterministic offline synthetic fixtures (data/demo/)
uv run python scripts/seed_demo.py

# 4. Run FastAPI backend (http://localhost:8000, Swagger UI at /docs)
uv run python -m uvicorn app.main:app --app-dir services/api --port 8000

# 5. In a second terminal, install & start frontend (http://localhost:5173)
cd apps/web
npm ci
npm run dev
```

*(SQLite WAL database is created and migrated automatically at `DATABASE_URL` —
`./data/runtime/terrashield.db` — including migrations `001_initial_sqlite` and
`002_backend_security_sqlite`.)*

## 2. Environment Variable Reference (`.env.example`)
| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` / `APP_MODE` | `development` / `offline_demo` | Startup fails fast outside `offline_demo`/dev if demo auth or weak `AUTH_SECRET` remain enabled |
| `DATABASE_URL` | `sqlite:///./data/runtime/terrashield.db` | Local SQLite WAL DB path (use PostgreSQL/PostGIS in production) |
| `MAX_AOI_KM2` / `MAX_WINDOW_DAYS` | `250.0` / `120` | Bounds AOI size and scene search span |
| `MAX_JOB_WORKERS` / `MAX_UPLOAD_BYTES` | `2` / `5242880` | Bounds background job concurrency and `verify-upload` ZIP size |
| `STAC_ENDPOINT` / `STAC_ALLOWED_HOSTS` | Earth Search v1 allowlist | Strict SSRF allowlist for optional live STAC discovery |
| `RECOMMENDATION_MODE` / `LLM_PROVIDER` | `rules` / `disabled` | Offline deterministic engine (`rules_plus_bm25` active); optional LLM disabled by default |
| `DEMO_AUTH_ENABLED` / `AUTH_SECRET` | `true` / placeholder | **Dev/demo only** — must be `false` + >=32-char random secret in production |
| `EVIDENCE_SIGNING_ENABLED` / `*_KEY_PATH` | `false` / empty | Optional Ed25519 manifest signing and public-key verification |
| `RATE_LIMIT_ENABLED` / `*_PER_MINUTE` | `true` / `180` | Single-process sliding-window API rate limit (`429` + `Retry-After`) |
| `ALLOWED_ORIGINS` | `localhost:5173`, `127.0.0.1:5173` | Explicit CORS allowlist |

## 3. Optional Live Satellite Discovery (Outside Offline Sandbox)
```bash
# Discover public Sentinel-2 L2A scenes (read-only metadata check)
uv run python scripts/fetch_singrauli_demo.py --dry-run

# Optional download of clipped public COGs into data/raw/ (git-ignored)
uv run python scripts/fetch_singrauli_demo.py --download
```

## 4. Optional Docker Compose Starter
[`docker-compose.yml`](../docker-compose.yml) is provided for teams running Docker.
**Honest verification note:** Docker is **not installed** in this workspace, so `docker-compose.yml`
and `services/api/migrations/002_postgis_target.sql` have **not** been executed locally.

## 5. Production Hardening Checklist (Before Any Non-Local Deployment)
- [ ] Set `APP_ENV=production`, `APP_MODE=live_authorized`, and `DEMO_AUTH_ENABLED=false`.
- [ ] Replace local HMAC demo auth with real IdP / OAuth2 / OIDC authentication and rotate `AUTH_SECRET` (>=32 random bytes).
- [ ] Migrate persistence to PostgreSQL + PostGIS using `services/api/migrations/002_postgis_target.sql`, enforcing `INSERT, SELECT`-only grants on `audit_events` + external WORM backup anchoring.
- [ ] Move raster/export artifacts to private object storage with short-lived presigned URLs.
- [ ] Replace `BoundedJobRunner` thread pool and in-memory `SlidingWindowRateLimiter` with a durable queue (Redis/Celery/Cloud Tasks) and shared Redis rate limiter.
- [ ] Configure TLS termination, narrow `ALLOWED_ORIGINS`, Content-Security-Policy, and external secret management.
- [ ] Store Ed25519 signing keys in a KMS/HSM — never commit private keys to git.
- [ ] Confirm dataset, model weight, boundary, and guidance licenses before any public redistribution.

## 6. Troubleshooting
| Symptom | Likely Cause | Fix |
|---|---|---|
| `npm.ps1` `SecurityError` on Windows PowerShell | Execution policy disables `.ps1` wrappers | Run `npm.cmd` and `npx.cmd` instead |
| `API unavailable` banner in UI | FastAPI not running on port `8000` | From the repository root, run `uv run python -m uvicorn app.main:app --app-dir services/api --port 8000` |
| `ModuleNotFoundError: No module named 'evidence'` at API startup | The Python import path omits the repository root | Run Uvicorn through `uv run python -m uvicorn` from the repository root as shown above |
| `NO_SCENES_FOUND` | Custom dates/AOI do not match cached demo windows | Select one of the 3 cached demo sites or expand date window |
| `INSUFFICIENT_COVERAGE` | Valid both-epochs pixels `< 50%` (e.g., heavy clouds) | Expected truthful outcome; pick clearer matched-season windows |
| `403 FORBIDDEN` | `demo_viewer` or `analyst` attempted restricted action | Switch demo role selector (`ecology_specialist` / `admin` for approvals) |
| `409 CONFLICT` | Stale `expected_revision`, invalid transition, or missing `prerequisites_verified` | Refresh case/plan to load latest revision and confirm prerequisites |
| Map shows SVG grid instead of WebGL | Headless browser / `jsdom` / WebGL disabled | Expected offline fallback; open in WebGL-enabled Chrome/Edge/Firefox for MapLibre |
| `SECURITY_MISCONFIGURATION` at startup | `APP_ENV=production` with `DEMO_AUTH_ENABLED=true` or weak `AUTH_SECRET` | Set `DEMO_AUTH_ENABLED=false` and strong `AUTH_SECRET` |
