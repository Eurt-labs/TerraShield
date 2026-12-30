"""FastAPI application entrypoint for TerraShield 2.0 modular monolith."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as api_router
from app.config import Settings, get_settings
from app.domain.schemas import ErrorEnvelope
from app.jobs.runner import BoundedJobRunner
from app.repositories.db import TerraShieldRepository
from geospatial.ingestion.providers import LocalManifestProvider
from restoration.recommendation.service import RecommendationService


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = cfg
        app.state.repo = TerraShieldRepository(cfg.db_path)
        app.state.local_provider = LocalManifestProvider(cfg.resolve_path(cfg.demo_manifest_path))
        app.state.rec_service = RecommendationService(
            source_registry_path=cfg.resolve_path(cfg.source_registry_path),
            rules_path=cfg.resolve_path(cfg.restoration_rules_path),
            ranking_config_path=cfg.resolve_path(cfg.ranking_config_path),
        )
        app.state.job_runner = BoundedJobRunner(max_workers=cfg.max_job_workers)
        try:
            yield
        finally:
            app.state.job_runner.shutdown(wait=True)

    app = FastAPI(
        title="TerraShield 2.0 API",
        version="0.1.0",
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
        allow_headers=["Authorization", "Content-Type", "X-Demo-Role", "X-Demo-Actor", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def add_request_id_and_security_headers(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:12]}"
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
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
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "VALIDATION_ERROR",
            "Request payload failed schema validation.",
            details={"errors": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]},
        )

    app.include_router(api_router)
    return app


app = create_app()
