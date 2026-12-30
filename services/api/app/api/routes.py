"""Versioned FastAPI route handlers implementing the TerraShield 2.0 shared API contract."""

from __future__ import annotations

import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from shapely.geometry import box, shape

from app.api.auth import (
    ActorContext,
    get_current_actor,
    issue_demo_token,
    require_permission,
)
from app.api.security import sanitize_download_filename, sanitize_free_text
from app.config import Settings, get_settings
from app.domain.enums import (
    MonitoringPlanStatus,
    ReviewState,
    TaskStatus,
    UserRole,
    VerificationStatus,
)
from app.domain.schemas import (
    AnalysisJobResponse,
    AnalysisRequest,
    ArtifactInfo,
    AuditEvent,
    CaseDetail,
    CaseSummary,
    DemoSiteInfo,
    EvidenceBundleInfo,
    EvidenceVerificationResult,
    FieldObservation,
    FieldObservationCreate,
    MonitoringObservationCreate,
    MonitoringReviewRequest,
    PlanCreateRequest,
    PlanPatchRequest,
    PlanReviewRequest,
    RecommendationItem,
    RecommendationReviewRequest,
    RecommendationSet,
    RecoveryPlan,
    ReviewEvent,
    ReviewRequest,
    SceneDescriptor,
    SceneSearchRequest,
    SourceRegistryRecord,
    TaskCreateRequest,
    TaskPatchRequest,
)
from app.domain.workflows import (
    TASK_EXECUTOR_ROLES,
    TASK_VERIFIER_ROLES,
    validate_case_transition,
    validate_monitoring_transition,
    validate_task_transition,
)
from app.jobs.runner import BoundedJobRunner
from app.repositories.db import TerraShieldRepository
from app.services.exporter import export_case_evidence_bundle
from app.services.pipeline import run_analysis_job
from evidence.audit.chain import verify_audit_chain
from evidence.manifest.builder import verify_evidence_bundle
from evidence.sign.ed25519 import derive_public_key_pem
from geospatial.ingestion.providers import EarthSearchSTACProvider, LocalManifestProvider
from geospatial.ingestion.validation import AOIValidationError, validate_aoi_geojson
from restoration.impact.features import (
    build_impact_features,
    summarize_impact_counts,
    summarize_missing_checks,
)
from restoration.monitoring.checks import (
    evaluate_monitoring_observation,
    evaluate_plan_monitoring_summary,
    should_suppress_duplicate_recurrence,
)
from restoration.planning.builder import build_draft_plan_artifacts
from restoration.recommendation.service import RecommendationService

router = APIRouter()


class DemoTokenRequest(BaseModel):
    actor_id: str = Field(default="demo-analyst", min_length=2, max_length=64)
    role: UserRole = UserRole.ANALYST


class GenerateRecommendationsRequest(BaseModel):
    expected_case_revision: int | None = Field(default=None, ge=1)
    include_hypothetical_scores: bool = False
    custom_criteria: dict[str, dict[str, float | None]] | None = None
    strict_access_gate: bool = False
    jurisdiction: str = Field(default="india", max_length=64)


class CompareRecommendationsRequest(BaseModel):
    rec_set_id: str | None = None
    scenarios: dict[str, dict[str, float]] = Field(min_length=1)
    criteria_overrides: dict[str, dict[str, float | None]] | None = None


def _repo(request: Request) -> TerraShieldRepository:
    return request.app.state.repo


def _local_provider(request: Request) -> LocalManifestProvider:
    return request.app.state.local_provider


def _runner(request: Request) -> BoundedJobRunner:
    return request.app.state.job_runner


def _rec_service(request: Request) -> RecommendationService:
    return request.app.state.rec_service


def _parse_bbox(raw: str | None) -> tuple[float, float, float, float] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox must contain 4 comma-separated floats: minLon,minLat,maxLon,maxLat.",
        )
    try:
        minx, miny, maxx, maxy = (float(p) for p in parts)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox values must be numeric.",
        ) from exc
    if minx >= maxx or miny >= maxy:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox must satisfy minLon < maxLon and minLat < maxLat.",
        )
    return (minx, miny, maxx, maxy)


def _format_job_response(job: dict[str, Any]) -> AnalysisJobResponse:
    return AnalysisJobResponse(
        job_id=job["job_id"],
        status=job["status"],
        stage=job["stage"],
        progress=job.get("progress"),
        created_at=job["created_at"],
        updated_at=job.get("updated_at"),
        completed_at=job.get("completed_at"),
        provider=job.get("provider", "local_demo"),
        data_origin=job.get("data_origin", "unknown"),
        source_scene_ids=job.get("source_scene_ids", []),
        warnings=job.get("warnings", []),
        error_code=job.get("error_code"),
        error_message=job.get("error_message"),
        case_ids=job.get("case_ids", []),
        links={
            **job.get("links", {}),
            "cancel": f"/api/v1/analyses/{job['job_id']}/cancel",
        },
    )


def _origin_visible_to(actor: ActorContext, origin: str | None) -> bool:
    if actor.role == UserRole.DEMO_VIEWER:
        return origin in {"synthetic_demo", "observed_public"}
    return True


def _case_visible_to(actor: ActorContext, case: dict[str, Any]) -> bool:
    return _origin_visible_to(actor, case.get("origin"))


def _validate_live_input(payload: AnalysisRequest | SceneSearchRequest, bbox: list[float]) -> None:
    if payload.provider != "earth_search_stac":
        return
    if payload.before.end >= payload.after.start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The before window must end before the after window begins.",
        )
    west, south, east, north = bbox
    if south < -80 or north > 84 or east - west > 180:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Draw a study area between 80°S and 84°N on one side of the antimeridian.",
        )


def _resolve_verification_public_key(settings: Settings) -> bytes | None:
    if settings.evidence_public_key_path:
        pub_p = settings.resolve_path(settings.evidence_public_key_path)
        if pub_p.exists():
            return pub_p.read_bytes()
    if settings.evidence_signing_enabled and settings.evidence_signing_key_path:
        priv_p = settings.resolve_path(settings.evidence_signing_key_path)
        if priv_p.exists():
            return derive_public_key_pem(priv_p)
    return None


def _tag_actor(request: Request, actor: ActorContext) -> ActorContext:
    request.state.actor_role = actor.role.value
    return actor


# --- Health, Readiness, Public Config & Auth ---


@router.get("/health", tags=["system"])
def health(request: Request) -> dict[str, str]:
    return {"status": "ok", "service": "terrashield-api", "version": request.app.version}


@router.get("/ready", tags=["system"])
def ready(request: Request, settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    local_provider = _local_provider(request)
    repo = _repo(request)
    rec_service = _rec_service(request)
    db_ok = repo.db_path.exists()
    return {
        "status": "ready" if db_ok else "degraded",
        "app_mode": settings.app_mode,
        "database_ready": db_ok,
        "migrations_applied": [m["version"] for m in repo.list_applied_migrations()],
        "demo_manifest_present": local_provider.manifest_path.exists(),
        "demo_sites_count": len(local_provider.sites),
        "sources_loaded": len(rec_service.sources),
        "rules_loaded": len(rec_service.rules),
        "active_job_workers": _runner(request).active_count(),
    }


@router.get("/api/v1/config/public", tags=["system"])
def public_config(request: Request, settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    defaults = settings.load_yaml("./configs/defaults.yaml")
    rec_mode = getattr(getattr(request.app.state, "rec_service", None), "mode", settings.recommendation_mode)
    return {
        "app_name": defaults.get("app_name", "TerraShield"),
        "tagline": defaults.get("tagline", "Detect Change. Verify Evidence. Guide Recovery."),
        "app_mode": settings.app_mode,
        "recommendation_mode": rec_mode,
        "llm_enabled": settings.llm_provider != "disabled",
        "evidence_signing_enabled": settings.evidence_signing_enabled,
        "demo_auth_enabled": settings.demo_auth_enabled and settings.app_mode == "offline_demo",
        "limits": {
            "max_aoi_km2": settings.max_aoi_km2,
            "max_scenes_per_window": settings.max_scenes_per_window,
            "max_window_days": settings.max_window_days,
            "max_job_workers": settings.max_job_workers,
            "max_upload_bytes": settings.max_upload_bytes,
            "rate_limit_requests_per_minute": settings.rate_limit_requests_per_minute,
        },
        "supported_analysis_types": defaults.get(
            "supported_analysis_types", ["mine_candidate", "forest_disturbance"]
        ),
        "disclaimer": defaults.get("disclaimer", ""),
        "ml_status": {
            "active_model": "spectral-baseline-screen (baseline-v1)",
            "is_trained_model": False,
            "calibrated": False,
        },
    }


@router.post("/api/v1/auth/demo-token", tags=["auth"])
def create_demo_token(
    payload: DemoTokenRequest,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not (settings.demo_auth_enabled and settings.app_mode == "offline_demo"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo token issuance is disabled outside offline_demo mode.",
        )
    actor_id = sanitize_free_text(payload.actor_id, max_len=64) or f"demo-{payload.role.value}"
    token = issue_demo_token(actor_id, payload.role, settings.auth_secret)
    return {
        "access_token": token,
        "token_type": "bearer",
        "actor_id": actor_id,
        "role": payload.role.value,
        "is_demo_identity": True,
        "warning": "Local demo token only; never represents official government authority.",
    }


# --- Sources & Demo Sites ---


@router.get("/api/v1/sources", response_model=list[SourceRegistryRecord], tags=["sources"])
def list_sources(request: Request) -> list[dict[str, Any]]:
    return _rec_service(request).sources


@router.get("/api/v1/demo/sites", response_model=list[DemoSiteInfo], tags=["demo"])
def list_demo_sites(request: Request) -> list[dict[str, Any]]:
    local_provider = _local_provider(request)
    local_provider.reload()
    return [
        {
            "site_id": s["site_id"],
            "label": s["label"],
            "region": s["region"],
            "data_origin": s.get("data_origin", "synthetic_demo"),
            "description": s["description"],
            "bbox": s["bbox"],
            "aoi_geojson": s["aoi_geojson"],
            "recommended_before": s["recommended_before"],
            "recommended_after": s["recommended_after"],
            "monitoring_followup": s.get("monitoring_followup"),
            "cached_scene_ids": s.get("cached_scene_ids", []),
            "boundary_note": s.get(
                "boundary_note",
                "No verified concession boundary bundled; missing remains unknown.",
            ),
        }
        for s in local_provider.sites
    ]


# --- Scene Discovery & Analyses ---


@router.post("/api/v1/scenes/search", response_model=dict[str, Any], tags=["scenes"])
def search_scenes(
    payload: SceneSearchRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    try:
        _, _, bbox = validate_aoi_geojson(payload.aoi.model_dump(), max_area_km2=settings.max_aoi_km2)
    except AOIValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    _validate_live_input(payload, bbox)

    if (payload.before.end - payload.before.start).days > settings.max_window_days or (
        payload.after.end - payload.after.start
    ).days > settings.max_window_days:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Date window exceeds max_window_days ({settings.max_window_days}).",
        )

    provider: LocalManifestProvider | EarthSearchSTACProvider
    if payload.provider == "local_demo":
        provider = _local_provider(request)
        provider.reload()
    else:
        provider = EarthSearchSTACProvider(
            endpoint=settings.stac_endpoint,
            collection=settings.stac_collection,
            allowed_hosts=settings.allowed_stac_hosts,
        )

    try:
        before_items = provider.search(
            payload.aoi.model_dump(),
            payload.before.start,
            payload.before.end,
            payload.max_cloud_percent,
            min(payload.limit, settings.max_scenes_per_window),
        )
        after_items = provider.search(
            payload.aoi.model_dump(),
            payload.after.start,
            payload.after.end,
            payload.max_cloud_percent,
            min(payload.limit, settings.max_scenes_per_window),
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return {
        "provider": payload.provider,
        "before_scenes": [SceneDescriptor(**s).model_dump(mode="json") for s in before_items],
        "after_scenes": [SceneDescriptor(**s).model_dump(mode="json") for s in after_items],
    }


@router.post(
    "/api/v1/analyses",
    response_model=AnalysisJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["analyses"],
)
def create_analysis(
    payload: AnalysisRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    settings: Settings = Depends(get_settings),
    actor: ActorContext = Depends(get_current_actor),
) -> AnalysisJobResponse:
    _tag_actor(request, actor)
    require_permission(actor, "create_analysis")
    try:
        _, _, bbox = validate_aoi_geojson(payload.aoi.model_dump(), max_area_km2=settings.max_aoi_km2)
    except AOIValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    _validate_live_input(payload, bbox)

    if (payload.before.end - payload.before.start).days > settings.max_window_days or (
        payload.after.end - payload.after.start
    ).days > settings.max_window_days:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Date window exceeds max_window_days ({settings.max_window_days}).",
        )

    repo = _repo(request)
    clean_idem = sanitize_free_text(idempotency_key, max_len=128) if idempotency_key else None
    job_id = f"job-{uuid.uuid4().hex[:10]}"
    req_dict = payload.model_dump(mode="json")
    if req_dict.get("site_label"):
        req_dict["site_label"] = sanitize_free_text(req_dict["site_label"], max_len=160)
    job = repo.create_job(
        {
            "job_id": job_id,
            "status": "queued",
            "stage": "waiting",
            "progress": 0.0,
            "provider": payload.provider,
            "data_origin": "unknown",
            "request": req_dict,
        },
        actor_id=actor.actor_id,
        actor_role=actor.role.value,
        idempotency_key=clean_idem,
    )
    if job["job_id"] != job_id:
        return _format_job_response(job)

    try:
        _runner(request).submit(
            job_id,
            run_analysis_job,
            {
                "job_id": job_id,
                "req_dict": req_dict,
                "settings": settings,
                "repo": repo,
                "local_provider": _local_provider(request),
                "actor_id": actor.actor_id,
                "actor_role": actor.role.value,
            },
        )
    except RuntimeError:
        repo.update_job(
            job_id,
            status="failed",
            stage="queue_unavailable",
            error_code="QUEUE_UNAVAILABLE",
            error_message="The analysis worker is unavailable. Start a new analysis when it is ready.",
            completed=True,
        )
        job = repo.get_job(job_id) or job
    return _format_job_response(job)


@router.get("/api/v1/analyses", response_model=list[AnalysisJobResponse], tags=["analyses"])
def list_analyses(
    request: Request,
    limit: int = Query(default=25, ge=1, le=100),
    actor: ActorContext = Depends(get_current_actor),
) -> list[AnalysisJobResponse]:
    _tag_actor(request, actor)
    jobs = _repo(request).list_jobs(limit=limit)
    visible = [j for j in jobs if _origin_visible_to(actor, j.get("data_origin"))]
    return [_format_job_response(j) for j in visible]


@router.get("/api/v1/analyses/{job_id}", response_model=AnalysisJobResponse, tags=["analyses"])
def get_analysis(
    job_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> AnalysisJobResponse:
    _tag_actor(request, actor)
    job = _repo(request).get_job(job_id)
    if not job or not _origin_visible_to(actor, job.get("data_origin")):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis job not found.")
    return _format_job_response(job)


@router.post("/api/v1/analyses/{job_id}/cancel", response_model=AnalysisJobResponse, tags=["analyses"])
def cancel_analysis(
    job_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> AnalysisJobResponse:
    _tag_actor(request, actor)
    require_permission(actor, "create_analysis")
    try:
        updated = _repo(request).cancel_job(job_id, actor.actor_id, actor.role.value)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis job not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _runner(request).request_cancel(job_id)
    return _format_job_response(updated)


@router.get("/api/v1/analyses/{job_id}/results", tags=["analyses"])
def get_analysis_results(
    job_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    repo = _repo(request)
    job = repo.get_job(job_id)
    if not job or not _origin_visible_to(actor, job.get("data_origin")):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis job not found.")
    artifacts = repo.list_artifacts(job_id=job_id)
    return {
        "job": _format_job_response(job).model_dump(mode="json"),
        "result_summary": job.get("result_summary", {}),
        "case_ids": job.get("case_ids", []),
        "artifacts": [ArtifactInfo(**a).model_dump(mode="json") for a in artifacts],
    }


# --- Cases, Context, Reviews, Field Observations ---


@router.get("/api/v1/cases", tags=["cases"])
def list_cases(
    request: Request,
    bbox: str | None = Query(default=None),
    state: str | None = Query(default=None),
    type: str | None = Query(default=None),
    origin: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    cursor: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    parsed_bbox = _parse_bbox(bbox)
    cases, total = _repo(request).list_cases(
        state=state,
        candidate_type=type,
        origin=origin,
        search=search,
        limit=limit,
        offset=cursor,
    )
    visible = [c for c in cases if _case_visible_to(actor, c)]
    if parsed_bbox:
        bb = box(*parsed_bbox)
        visible = [c for c in visible if c.get("geometry") and shape(c["geometry"]).intersects(bb)]
    return {
        "items": [CaseSummary(**c).model_dump(mode="json") for c in visible],
        "total": total if actor.role != UserRole.DEMO_VIEWER else len(visible),
        "cursor": cursor,
        "next_cursor": (cursor + limit) if (cursor + limit) < total else None,
    }


@router.get("/api/v1/cases/{case_id}", response_model=CaseDetail, tags=["cases"])
def get_case(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    case = _repo(request).get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    field_obs = _repo(request).list_field_observations(case_id)
    if actor.role == UserRole.DEMO_VIEWER:
        field_obs = [o for o in field_obs if o.get("access_scope") == "public_demo"]
    case["context_summary"] = build_impact_features(case, field_observations=field_obs)
    return case


@router.get("/api/v1/cases/{case_id}/context", tags=["cases"])
def get_case_context(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    case = _repo(request).get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    field_obs = _repo(request).list_field_observations(case_id)
    if actor.role == UserRole.DEMO_VIEWER:
        field_obs = [o for o in field_obs if o.get("access_scope") == "public_demo"]
    features = build_impact_features(case, field_observations=field_obs)
    metrics = case.get("metrics_snapshot") or {}
    return {
        "case_id": case_id,
        "case_revision": case["revision"],
        "origin": case["origin"],
        "features": features,
        "impact_summary": summarize_impact_counts(features),
        "what_to_check_next": summarize_missing_checks(features, case, field_observations=field_obs),
        "receptor_overlays": metrics.get("receptor_overlays", []),
        "persistence": metrics.get("persistence", {}),
    }


@router.post("/api/v1/cases/{case_id}/review", tags=["cases"])
def review_case(
    case_id: str,
    payload: ReviewRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "review_case")
    repo = _repo(request)
    current = repo.get_case(case_id)
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if not validate_case_transition(ReviewState(current["review_state"]), payload.target_state):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid case review transition: {current['review_state']} -> {payload.target_state.value}.",
        )
    try:
        updated_case, review_ev = repo.transition_case_review(
            case_id,
            expected_revision=payload.expected_revision,
            target_state=payload.target_state.value,
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
            reason=sanitize_free_text(payload.reason, max_len=2000),
            evidence_ids=payload.evidence_ids,
            missing_evidence=payload.missing_evidence,
        )
    except RuntimeError as exc:
        if str(exc).startswith("CONFLICT:"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Revision conflict: expected {payload.expected_revision}, current is {str(exc).split(':')[1]}.",
            ) from exc
        raise
    return {
        "case": CaseDetail(**updated_case).model_dump(mode="json"),
        "review": ReviewEvent(**review_ev).model_dump(mode="json"),
    }


@router.get("/api/v1/cases/{case_id}/reviews", response_model=list[ReviewEvent], tags=["cases"])
def list_case_reviews(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> list[dict[str, Any]]:
    _tag_actor(request, actor)
    case = _repo(request).get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return _repo(request).list_reviews(case_id)


@router.get("/api/v1/cases/{case_id}/observations", response_model=list[FieldObservation], tags=["cases"])
def list_observations(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> list[dict[str, Any]]:
    _tag_actor(request, actor)
    case = _repo(request).get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    obs_list = _repo(request).list_field_observations(case_id)
    if actor.role == UserRole.DEMO_VIEWER:
        return [o for o in obs_list if o.get("access_scope") == "public_demo"]
    return obs_list


@router.post(
    "/api/v1/cases/{case_id}/observations",
    response_model=FieldObservation,
    status_code=status.HTTP_201_CREATED,
    tags=["cases"],
)
def add_observation(
    case_id: str,
    payload: FieldObservationCreate,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "submit_field_observation")
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="latitude and longitude must both be provided or both omitted.",
        )
    repo = _repo(request)
    if not repo.get_case(case_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    obs_id = f"FOBS-{uuid.uuid4().hex[:10].upper()}"
    return repo.add_field_observation(
        {
            "observation_id": obs_id,
            "case_id": case_id,
            "actor_id": actor.actor_id,
            "actor_role": actor.role.value,
            "observation_type": sanitize_free_text(payload.observation_type, max_len=120),
            "consent_confirmed": payload.consent_confirmed,
            "access_scope": payload.access_scope,
            "measurement_value": payload.measurement_value,
            "unit": payload.unit,
            "method": sanitize_free_text(payload.method, max_len=200),
            "notes": sanitize_free_text(payload.notes, max_len=2000),
            "latitude": payload.latitude,
            "longitude": payload.longitude,
            "observed_at": (payload.observed_at or datetime.now(UTC)).isoformat().replace("+00:00", "Z"),
        }
    )


# --- Evidence, Artifacts, Export & Verify ---


@router.get("/api/v1/cases/{case_id}/evidence", tags=["evidence"])
def get_case_evidence(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    repo = _repo(request)
    case = repo.get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    artifacts = repo.list_artifacts(case_id=case_id)
    bundles = repo.list_bundles(case_id=case_id)
    return {
        "case_id": case_id,
        "case_revision": case["revision"],
        "origin": case["origin"],
        "artifacts": [ArtifactInfo(**a).model_dump(mode="json") for a in artifacts],
        "bundles": [EvidenceBundleInfo(**b).model_dump(mode="json") for b in bundles],
    }


@router.post(
    "/api/v1/cases/{case_id}/exports",
    response_model=EvidenceBundleInfo,
    status_code=status.HTTP_201_CREATED,
    tags=["evidence"],
)
def export_case_bundle(
    case_id: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "export_evidence")
    try:
        return export_case_evidence_bundle(
            case_id=case_id,
            settings=settings,
            repo=_repo(request),
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.") from exc


@router.get("/api/v1/artifacts/{artifact_id}/download", tags=["evidence"])
def download_artifact(
    artifact_id: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    actor: ActorContext = Depends(get_current_actor),
) -> FileResponse:
    _tag_actor(request, actor)
    repo = _repo(request)
    art = repo.get_artifact(artifact_id)
    if not art:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found.")
    if art.get("case_id"):
        case = repo.get_case(art["case_id"])
        if case and not _case_visible_to(actor, case):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found.")
    elif not _origin_visible_to(actor, art.get("data_origin")):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found.")
    target = Path(art["storage_path"]).resolve()
    data_root = settings.resolve_path(settings.data_root)
    export_root = settings.resolve_path(settings.runtime_export_dir)
    if data_root not in target.parents and export_root not in target.parents:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Artifact path denied.")
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact file missing on disk.")
    safe_name = sanitize_download_filename(art["filename"])
    return FileResponse(
        path=target,
        media_type=art["mime_type"],
        filename=safe_name,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post(
    "/api/v1/evidence/{bundle_id}/verify",
    response_model=EvidenceVerificationResult,
    tags=["evidence"],
)
def verify_bundle(
    bundle_id: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    repo = _repo(request)
    bundle = repo.get_bundle(bundle_id)
    if not bundle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence bundle not found.")
    case = repo.get_case(bundle["case_id"])
    if case and not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence bundle not found.")
    art = repo.get_artifact(bundle["artifact_id"])
    if not art:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bundle archive artifact missing.")
    pub_pem = _resolve_verification_public_key(settings)
    result = verify_evidence_bundle(
        zip_path=Path(art["storage_path"]),
        expected_manifest_sha256=bundle["manifest_sha256"],
        public_key_pem=pub_pem,
    )
    repo.update_bundle_verification(
        bundle_id,
        status=result["status"],
        actor_id=actor.actor_id,
        actor_role=actor.role.value,
    )
    return {
        "bundle_id": bundle_id,
        "verified": result["verified"],
        "status": VerificationStatus(result["status"]),
        "checked_files": result["checked_files"],
        "mismatched_files": result["mismatched_files"],
        "missing_files": result["missing_files"],
        "unexpected_files": result["unexpected_files"],
        "rejected_paths": result["rejected_paths"],
        "signature_checked": result["signature_checked"],
        "signature_valid": result["signature_valid"],
        "manifest_sha256_computed": result["manifest_sha256_computed"],
        "checked_at": result["checked_at"],
    }


@router.post(
    "/api/v1/evidence/verify-upload",
    response_model=EvidenceVerificationResult,
    tags=["evidence"],
)
async def verify_uploaded_bundle(
    request: Request,
    file: UploadFile = File(...),
    expected_manifest_sha256: str | None = Query(default=None, min_length=64, max_length=64),
    settings: Settings = Depends(get_settings),
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    """Safely verify an uploaded evidence ZIP archive against its manifest & optional Ed25519 key."""
    _tag_actor(request, actor)
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded bundle exceeds MAX_UPLOAD_BYTES ({settings.max_upload_bytes}).",
        )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is empty.",
        )

    pub_pem = _resolve_verification_public_key(settings)
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        try:
            result = verify_evidence_bundle(
                zip_path=tmp_path,
                expected_manifest_sha256=expected_manifest_sha256,
                public_key_pem=pub_pem,
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Uploaded file is not a valid ZIP archive: {str(exc)[:160]}",
            ) from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    return {
        "bundle_id": sanitize_download_filename(file.filename or "uploaded.zip"),
        "verified": result["verified"],
        "status": VerificationStatus(result["status"]),
        "checked_files": result["checked_files"],
        "mismatched_files": result["mismatched_files"],
        "missing_files": result["missing_files"],
        "unexpected_files": result["unexpected_files"],
        "rejected_paths": result["rejected_paths"],
        "signature_checked": result["signature_checked"],
        "signature_valid": result["signature_valid"],
        "manifest_sha256_computed": result["manifest_sha256_computed"],
        "checked_at": result["checked_at"],
    }


# --- Recommendations ---


@router.get("/api/v1/cases/{case_id}/recommendations", response_model=list[RecommendationSet], tags=["recommendations"])
def list_recommendations(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> list[dict[str, Any]]:
    _tag_actor(request, actor)
    case = _repo(request).get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return _repo(request).list_recommendation_sets(case_id)


@router.post(
    "/api/v1/cases/{case_id}/recommendations",
    response_model=RecommendationSet,
    status_code=status.HTTP_201_CREATED,
    tags=["recommendations"],
)
def generate_recommendations(
    case_id: str,
    request: Request,
    payload: GenerateRecommendationsRequest | None = None,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "generate_recommendations")
    repo = _repo(request)
    case = repo.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    req = payload or GenerateRecommendationsRequest()
    if req.expected_case_revision is not None and int(case["revision"]) != req.expected_case_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case revision conflict: expected {req.expected_case_revision}, current is {case['revision']}.",
        )
    field_obs = repo.list_field_observations(case_id)
    context_features = build_impact_features(case, field_observations=field_obs)
    rec_set = _rec_service(request).generate(
        case=case,
        context_features=context_features,
        field_observations=field_obs,
        include_hypothetical_scores=req.include_hypothetical_scores,
        custom_criteria=req.custom_criteria,
        strict_access_gate=req.strict_access_gate,
        jurisdiction=sanitize_free_text(req.jurisdiction, max_len=64) or "india",
    )
    return repo.save_recommendation_set(rec_set, actor_id=actor.actor_id, actor_role=actor.role.value)


@router.post(
    "/api/v1/cases/{case_id}/recommendations/compare",
    tags=["recommendations"],
)
def compare_recommendations(
    case_id: str,
    payload: CompareRecommendationsRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    """Read-only MCDA what-if comparison across expert weight scenarios (hard gates enforced)."""
    _tag_actor(request, actor)
    repo = _repo(request)
    case = repo.get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    rec_sets = repo.list_recommendation_sets(case_id)
    if not rec_sets:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No recommendation sets found for this case.",
        )
    target = (
        next((rs for rs in rec_sets if rs["rec_set_id"] == payload.rec_set_id), None)
        if payload.rec_set_id
        else rec_sets[0]
    )
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specified recommendation set not found.",
        )
    try:
        return _rec_service(request).compare_options_with_weights(
            target,
            payload.scenarios,
            criteria_overrides=payload.criteria_overrides,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/api/v1/recommendations/{recommendation_id}/review",
    response_model=RecommendationItem,
    tags=["recommendations"],
)
def review_recommendation(
    recommendation_id: str,
    payload: RecommendationReviewRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "approve_recommendation")
    try:
        return _repo(request).review_recommendation_item(
            recommendation_id,
            expected_revision=payload.expected_revision,
            decision=payload.decision,
            reason=sanitize_free_text(payload.reason, max_len=2000),
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found.") from exc
    except RuntimeError as exc:
        if str(exc).startswith("CONFLICT:"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Revision conflict: expected {payload.expected_revision}, current is {str(exc).split(':')[1]}.",
            ) from exc
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


# --- Recovery Plans, Tasks & Monitoring ---


@router.get("/api/v1/cases/{case_id}/plans", response_model=list[RecoveryPlan], tags=["recovery"])
def list_case_plans(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> list[dict[str, Any]]:
    _tag_actor(request, actor)
    case = _repo(request).get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return _repo(request).list_plans(case_id=case_id)


@router.post(
    "/api/v1/cases/{case_id}/plans",
    response_model=RecoveryPlan,
    status_code=status.HTTP_201_CREATED,
    tags=["recovery"],
)
def create_plan(
    case_id: str,
    payload: PlanCreateRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "create_draft_plan")
    repo = _repo(request)
    case = repo.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    rec_sets = repo.list_recommendation_sets(case_id)
    selected_recs: list[dict[str, Any]] = []
    all_recs: list[dict[str, Any]] = []
    if rec_sets:
        source_set = (
            next((rs for rs in rec_sets if rs["rec_set_id"] == payload.rec_set_id), None)
            if payload.rec_set_id
            else rec_sets[0]
        )
        if source_set:
            all_recs = list(source_set.get("recommendations", []))
            if payload.recommendation_ids:
                wanted = set(payload.recommendation_ids)
                selected_recs = [r for r in all_recs if r["action_id"] in wanted]
                disallowed = [
                    r["action_id"]
                    for r in selected_recs
                    if r.get("status") in {"rejected", "not_eligible"}
                ]
                if disallowed:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Cannot include rejected or ineligible recommendations in plan: {disallowed}",
                    )
            else:
                selected_recs = [
                    r for r in all_recs if r.get("status") not in {"rejected", "not_eligible"}
                ]
    plan_dict, tasks, indicators = build_draft_plan_artifacts(
        case=case,
        selected_recommendations=selected_recs,
        all_recommendations=all_recs,
        title=sanitize_free_text(payload.title, max_len=200),
        objectives=sanitize_free_text(payload.objectives, max_len=2000),
        author_id=actor.actor_id,
        author_role=actor.role.value,
        next_review_date=payload.next_review_date,
    )
    if payload.rec_set_id:
        plan_dict["rec_set_id"] = payload.rec_set_id
    elif rec_sets:
        plan_dict["rec_set_id"] = rec_sets[0]["rec_set_id"]
    return repo.create_plan(plan_dict, tasks, indicators, actor_id=actor.actor_id, actor_role=actor.role.value)


@router.get("/api/v1/plans", response_model=list[RecoveryPlan], tags=["recovery"])
def list_all_plans(
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> list[dict[str, Any]]:
    _tag_actor(request, actor)
    plans = _repo(request).list_plans()
    return [p for p in plans if _origin_visible_to(actor, p.get("data_origin"))]


@router.get("/api/v1/plans/{plan_id}", response_model=RecoveryPlan, tags=["recovery"])
def get_plan(
    plan_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    plan = _repo(request).get_plan(plan_id)
    if not plan or not _origin_visible_to(actor, plan.get("data_origin")):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.")
    return plan


@router.patch("/api/v1/plans/{plan_id}", response_model=RecoveryPlan, tags=["recovery"])
def patch_plan(
    plan_id: str,
    payload: PlanPatchRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "create_draft_plan")
    try:
        return _repo(request).patch_plan(
            plan_id,
            expected_revision=payload.expected_revision,
            updates=payload.model_dump(exclude={"expected_revision"}, exclude_none=True),
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.") from exc
    except RuntimeError as exc:
        if str(exc).startswith("CONFLICT:"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Revision conflict: expected {payload.expected_revision}, current is {str(exc).split(':')[1]}.",
            ) from exc
        raise


@router.post("/api/v1/plans/{plan_id}/review", response_model=RecoveryPlan, tags=["recovery"])
def review_plan(
    plan_id: str,
    payload: PlanReviewRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "approve_plan")
    try:
        return _repo(request).review_plan(
            plan_id,
            expected_revision=payload.expected_revision,
            decision=payload.decision,
            reason=sanitize_free_text(payload.reason, max_len=2000),
            prerequisites_verified=payload.prerequisites_verified,
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.") from exc
    except RuntimeError as exc:
        if str(exc).startswith("CONFLICT:"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Revision conflict: expected {payload.expected_revision}, current is {str(exc).split(':')[1]}.",
            ) from exc
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/api/v1/plans/{plan_id}/tasks", status_code=status.HTTP_201_CREATED, tags=["recovery"])
def add_plan_task(
    plan_id: str,
    payload: TaskCreateRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "create_draft_plan")
    try:
        return _repo(request).add_task(
            plan_id, payload.model_dump(), actor_id=actor.actor_id, actor_role=actor.role.value
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.") from exc


@router.patch("/api/v1/tasks/{task_id}", tags=["recovery"])
def patch_task(
    task_id: str,
    payload: TaskPatchRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "edit_task")
    repo = _repo(request)
    task = repo.get_task(task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    if payload.target_status is not None:
        current = TaskStatus(task["status"])
        if payload.target_status != current and not validate_task_transition(current, payload.target_status):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invalid task transition: {current.value} -> {payload.target_status.value}.",
            )
        if payload.target_status in {TaskStatus.VERIFIED_COMPLETE, TaskStatus.APPROVED}:
            if actor.role not in TASK_VERIFIER_ROLES:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only ecology specialists or admins can approve or verify task completion.",
                )
        elif payload.target_status in {TaskStatus.IN_PROGRESS, TaskStatus.SUBMITTED_FOR_VERIFICATION}:
            if actor.role not in TASK_EXECUTOR_ROLES:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only field teams, land managers, or admins can update execution status.",
                )
    try:
        return repo.update_task(
            task_id,
            expected_revision=payload.expected_revision,
            target_status=payload.target_status.value if payload.target_status else None,
            owner_name=sanitize_free_text(payload.owner_name, max_len=120) if payload.owner_name else None,
            due_date=str(payload.due_date) if payload.due_date else None,
            prerequisites_satisfied=payload.prerequisites_satisfied,
            evidence_refs=payload.evidence_refs,
            reason=sanitize_free_text(payload.reason, max_len=1000),
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
        )
    except RuntimeError as exc:
        if str(exc).startswith("CONFLICT:"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Revision conflict: expected {payload.expected_revision}, current is {str(exc).split(':')[1]}.",
            ) from exc
        raise


@router.get("/api/v1/plans/{plan_id}/monitoring", tags=["monitoring"])
def get_plan_monitoring(
    plan_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    plan = _repo(request).get_plan(plan_id)
    if not plan or not _origin_visible_to(actor, plan.get("data_origin")):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.")
    return {
        "plan_id": plan["plan_id"],
        "monitoring_status": plan["monitoring_status"],
        "next_review_date": plan["next_review_date"],
        "data_origin": plan["data_origin"],
        "indicators": plan["indicators"],
        "monitoring_summary": evaluate_plan_monitoring_summary(plan),
    }


@router.post(
    "/api/v1/plans/{plan_id}/monitoring/observations",
    status_code=status.HTTP_201_CREATED,
    tags=["monitoring"],
)
def add_monitoring_observation(
    plan_id: str,
    payload: MonitoringObservationCreate,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "submit_monitoring_observation")
    repo = _repo(request)
    plan = repo.get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.")
    indicator = next((i for i in plan["indicators"] if i["indicator_id"] == payload.indicator_id), None)
    if not indicator:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Indicator not found in plan.")
    effective_delta = payload.ndvi_delta_vs_baseline
    if (
        effective_delta is None
        and indicator.get("unit") == "ndvi_unitless"
        and indicator.get("baseline_value") is not None
        and payload.value is not None
    ):
        effective_delta = float(payload.value) - float(indicator["baseline_value"])

    comparability, recurrence_flagged, note = evaluate_monitoring_observation(
        indicator,
        unit=payload.unit,
        method=payload.method,
        value=payload.value,
        valid_coverage_fraction=payload.valid_coverage_fraction,
        data_origin=payload.data_origin.value,
        ndvi_delta_vs_baseline=effective_delta,
        observed_at=payload.observed_at,
    )
    duplicate_suppressed = False
    if recurrence_flagged and should_suppress_duplicate_recurrence(
        indicator.get("observations") or [],
        indicator_id=payload.indicator_id,
        observed_at=payload.observed_at,
    ):
        duplicate_suppressed = True
        note = f"{note} (Duplicate recurrence alert suppressed inside 30-day window; linked to existing alert.)"

    obs = repo.add_monitoring_observation(
        plan_id,
        {
            "indicator_id": payload.indicator_id,
            "observed_at": payload.observed_at.isoformat().replace("+00:00", "Z"),
            "value": payload.value,
            "unit": payload.unit,
            "method": payload.method,
            "valid_coverage_fraction": payload.valid_coverage_fraction,
            "source_ref": payload.source_ref,
            "evidence_refs": payload.evidence_refs,
            "comparability": comparability,
            "data_origin": payload.data_origin.value,
            "notes": f"{sanitize_free_text(payload.notes, max_len=1000)} | {note}".strip(" |"),
        },
        recurrence_flagged=recurrence_flagged and not duplicate_suppressed,
        actor_id=actor.actor_id,
        actor_role=actor.role.value,
    )
    return {
        "observation": obs,
        "recurrence_flagged": recurrence_flagged,
        "duplicate_alert_suppressed": duplicate_suppressed,
        "ndvi_delta_vs_baseline_used": effective_delta,
        "comparability_note": note,
    }


@router.post("/api/v1/plans/{plan_id}/monitoring/review", response_model=RecoveryPlan, tags=["monitoring"])
def review_monitoring(
    plan_id: str,
    payload: MonitoringReviewRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "review_monitoring")
    repo = _repo(request)
    plan = repo.get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.")
    current = MonitoringPlanStatus(plan["monitoring_status"])
    if payload.target_status != current and not validate_monitoring_transition(current, payload.target_status):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid monitoring transition: {current.value} -> {payload.target_status.value}.",
        )
    try:
        return repo.review_monitoring_plan(
            plan_id,
            target_status=payload.target_status.value,
            reason=sanitize_free_text(payload.reason, max_len=2000),
            criteria_verified=payload.criteria_verified,
            actor_id=actor.actor_id,
            actor_role=actor.role.value,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


# --- Audit Trail ---


@router.get("/api/v1/cases/{case_id}/audit", tags=["audit"])
def get_case_audit(
    case_id: str,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
) -> dict[str, Any]:
    _tag_actor(request, actor)
    require_permission(actor, "read_cases")
    repo = _repo(request)
    case = repo.get_case(case_id)
    if not case or not _case_visible_to(actor, case):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    all_events = repo.list_audit_events()
    chain_valid, broken_idx = verify_audit_chain(all_events)
    case_events = [e for e in all_events if e.get("entity_id") == case_id]
    return {
        "case_id": case_id,
        "global_chain_valid": chain_valid,
        "broken_at_index": broken_idx,
        "events": [AuditEvent(**e).model_dump(mode="json") for e in case_events],
    }
