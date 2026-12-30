"""FastAPI application entrypoint for TerraShield 2.0 modular monolith."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as api_router
from app.api.security import SlidingWindowRateLimiter, log_http_event, sanitize_request_id
from app.config import Settings, get_settings
from app.domain.schemas import ErrorEnvelope
from app.jobs.runner import BoundedJobRunner
from app.repositories.db import TerraShieldRepository
from geospatial.ingestion.providers import LocalManifestProvider
from restoration.recommendation.service import RecommendationService


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    cfg.validate_security_posture()
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.rate_limit_requests_per_minute, window_seconds=60.0
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = cfg
        app.state.rate_limiter = rate_limiter
        app.state.repo = TerraShieldRepository(cfg.db_path)
        app.state.local_provider = LocalManifestProvider(cfg.resolve_path(cfg.demo_manifest_path))
        rec_mode = (
            cfg.recommendation_mode
            if cfg.recommendation_mode in {"rules", "rules_plus_bm25", "rag_optional"}
            else "rules_plus_bm25"
        )
        # Keep external/optional LLM disabled by default (LLM_PROVIDER=disabled).
        if rec_mode == "rules":
            rec_mode = "rules_plus_bm25"
        app.state.rec_service = RecommendationService(
            source_registry_path=cfg.resolve_path(cfg.source_registry_path),
            rules_path=cfg.resolve_path(cfg.restoration_rules_path),
            ranking_config_path=cfg.resolve_path(cfg.ranking_config_path),
            mode=rec_mode,
        )
        # Keep SQLite source_registry table synchronized with versioned sources.yaml
        app.state.repo.sync_source_registry(app.state.rec_service.sources)
        app.state.job_runner = BoundedJobRunner(max_workers=cfg.max_job_workers)
        try:
            yield
        finally:
            app.state.job_runner.shutdown(wait=True)

    app = FastAPI(
        title="TerraShield 2.0 API",
        version="1.0.0",
        description=(
            "Environmental Crime & Recovery Intelligence modular monolith API. "
            "Decision-support research prototype — detected land-cover changes are "
            "NOT proof of illegality or environmental crime."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Demo-Role",
            "X-Demo-Actor",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    @app.middleware("http")
    async def security_rate_limit_and_logging(request: Request, call_next):
        req_id = sanitize_request_id(request.headers.get("X-Request-ID")) or f"req-{uuid.uuid4().hex[:12]}"
        request.state.request_id = req_id
        t0 = time.perf_counter()

        if cfg.rate_limit_enabled and request.url.path not in {"/health", "/ready"}:
            client_ip = request.client.host if request.client else "unknown"
            allowed, retry_after = rate_limiter.allow(client_ip)
            if not allowed:
                body = ErrorEnvelope(
                    code="RATE_LIMITED",
                    message="Too many requests. Please wait before retrying.",
                    request_id=req_id,
                    retryable=True,
                    details={"retry_after_seconds": retry_after},
                )
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content=body.model_dump(),
                    headers={
                        "X-Request-ID": req_id,
                        "Retry-After": str(retry_after),
                        "X-Content-Type-Options": "nosniff",
                    },
                )

        response = await call_next(request)
        duration_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        log_http_event(
            request_id=req_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            actor_role=getattr(request.state, "actor_role", None),
        )
        return response

    def _error_response(
        request: Request,
        status_code: int,
        code: str,
        message: str,
        retryable: bool = False,
        details: dict | None = None,
    ) -> JSONResponse:
        req_id = getattr(request.state, "request_id", f"req-{uuid.uuid4().hex[:12]}")
        body = ErrorEnvelope(
            code=code,
            message=message,
            request_id=req_id,
            retryable=retryable,
            details=details or {},
        )
        return JSONResponse(status_code=status_code, content=body.model_dump())

    @app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            413: "PAYLOAD_TOO_LARGE",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
            503: "SERVICE_UNAVAILABLE",
        }
        return _error_response(
            request,
            exc.status_code,
            code_map.get(exc.status_code, "HTTP_ERROR"),
            str(exc.detail),
            retryable=exc.status_code in {429, 503},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(
            request,
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Request payload failed schema validation.",
            details={"errors": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]},
        )

    app.include_router(api_router)
    return app


app = create_app()
