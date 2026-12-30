# Privacy, Security & Threat Model

## Key Controls Implemented in Foundation
1. **Authorization & RBAC:** Six explicit roles (`demo_viewer`, `analyst`, `ecology_specialist`, `field_team`, `land_manager`, `admin`) enforced server-side via `require_permission` and transition matrices. Demo token endpoint is disabled outside `offline_demo`.
2. **Input & SSRF protection:** GeoJSON ring closure/validity/area bounds (`validate_aoi_geojson`), date-window bounds (`MAX_WINDOW_DAYS`), strict HTTPS + host allowlist (`validate_allowlisted_url`) blocking arbitrary URL fetches.
3. **Archive & filesystem safety:** Evidence ZIP verification rejects `../`, absolute paths, backslashes, symlinks, duplicate archive names (zip shadowing), and total uncompressed sizes > 100 MB (zip-bomb guard). Artifact downloads verify resolved path stays strictly inside `data_root` or `runtime_export_dir`.
4. **Evidence integrity & audit:** Canonical sorted UTF-8 JSON (no NaN), streaming SHA-256 verification, optional Ed25519 signing adapter (private keys excluded from git), and SHA-256 hash-chained append-only `audit_events`.
5. **Prompt-injection defense:** Deterministic eligibility gates run prior to any retrieval/optional LLM; untrusted case notes containing override directives are flagged and never executed.
6. **HTTP hardening:** Request ID tracing (`X-Request-ID`), explicit CORS allowlist, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, sanitized `ErrorEnvelope` responses.
7. **Secrets hygiene:** `.env`, `*.key`, `*.pem`, `*.db`, large data, and checkpoints excluded via `.gitignore`.

## Documented Prototype Limitations
- Local `X-Demo-Role` header auth is strictly for local `offline_demo`; production deployments must disable `DEMO_AUTH_ENABLED` and replace with authenticated IdP/JWT sessions, TLS, CSRF protection (if cookies), and rate limiting.
- SQLite append-only enforcement is at the application layer; production PostGIS should enforce `INSERT, SELECT` grants only on `audit_events`.
- SHA-256 manifests prove byte integrity relative to the recorded manifest, **not** original source authenticity, chain-of-custody admissibility, or legal guilt.
- Field observations require explicit `consent_confirmed: true`; `demo_viewer` sees `public_demo` scope only.
