# Privacy, Security & Threat Model (`v0.4.0-backend-security`)

## Controls Implemented & Tested
1. **Startup posture guard (`Settings.validate_security_posture`):** Refuses to boot in `production`
   or non-`offline_demo` mode if `DEMO_AUTH_ENABLED=true` or `AUTH_SECRET` is weak/placeholder (`< 32` chars).
2. **Authorization & BOLA/IDOR defense:** Six explicit RBAC roles (`demo_viewer`, `analyst`,
   `ecology_specialist`, `field_team`, `land_manager`, `admin`) enforced server-side via
   `require_permission` and transition matrices. Object-level scoping (`_origin_visible_to`) returns
   `404` for restricted cases, jobs, plans, monitoring views, artifacts, and bundle verifications
   when accessed by `demo_viewer`; `/audit` requires `read_cases` (`403` for `demo_viewer`).
3. **Rate limiting & HTTP headers:** In-memory `SlidingWindowRateLimiter` returns HTTP `429` with
   `Retry-After` and `ErrorEnvelope(code="RATE_LIMITED")`. Every response sets `X-Request-ID`,
   `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`,
   `Permissions-Policy`, and `Cache-Control: no-store` on `/api/` routes.
4. **Input, upload & SSRF defenses:** GeoJSON ring/topology/area validation, date-window bounds,
   HTTPS + host-allowlist SSRF defense (`validate_allowlisted_url`), `sanitize_free_text()` null/control
   byte stripping, `lat`/`lon` pair consistency, and `POST /api/v1/evidence/verify-upload` capped at
   `MAX_UPLOAD_BYTES` (`413`) with streaming ZIP safety checks.
5. **Archive & filesystem safety:** Evidence ZIP verification rejects `../`, absolute paths,
   backslashes, symlinks, duplicate archive entries (zip shadowing), and uncompressed bombs > 100 MB.
   Artifact downloads enforce root containment, `sanitize_download_filename()`,
   `Content-Disposition: attachment`, `nosniff`, and `Cache-Control: private, no-store`.
6. **Evidence integrity, Ed25519 & DB-level append-only audit:** Canonical sorted UTF-8 JSON (no NaN),
   streaming SHA-256 manifests, optional Ed25519 signing/verification (`derive_public_key_pem()` or
   `EVIDENCE_PUBLIC_KEY_PATH`, tested with ephemeral key in `tmp_path`), SHA-256 hash-chained
   `audit_events`, and SQLite `BEFORE UPDATE` / `BEFORE DELETE` triggers (`002_backend_security_sqlite.sql`).
7. **Structured non-sensitive logging:** `log_http_event()` emits JSON operational fields only —
   never logs `Authorization`, tokens, cookies, API keys, or full request bodies.
8. **Prompt-injection defense:** Deterministic eligibility gates run prior to retrieval/optional LLM;
   directive-like case notes are treated strictly as inert data.

## Documented Prototype Limitations
- Local `X-Demo-Role` header auth is strictly for local `offline_demo`; production requires real
  IdP/OIDC sessions, TLS, CSRF (if cookie auth), and Redis-backed distributed rate limiting.
- SQLite append-only triggers prevent accidental/app-layer `UPDATE`/`DELETE` but cannot stop an OS
  administrator replacing the SQLite file; production needs PostgreSQL role grants + external WORM anchor.
- SHA-256 manifests and Ed25519 signatures verify byte integrity and keyholder signing relative to
  the recorded manifest — **not** legal guilt, source authenticity without key PKI, or court admissibility.
- Field observations require `consent_confirmed: true`; `demo_viewer` sees `public_demo` scope only.
