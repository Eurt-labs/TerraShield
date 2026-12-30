import type {
  ActionTask,
  AnalysisJobResponse,
  AnalysisRequest,
  AnalysisResultsResponse,
  AuditResponse,
  CaseContextResponse,
  CaseDetail,
  CaseEvidenceResponse,
  DataOrigin,
  DateWindow,
  DemoSiteInfo,
  ErrorEnvelope,
  EvidenceBundleInfo,
  EvidenceVerificationResult,
  FieldObservation,
  GeoJSONPolygon,
  MonitoringObservation,
  MonitoringPlanStatus,
  PaginatedCases,
  PlanMonitoringResponse,
  PublicConfig,
  ReadinessInfo,
  RecommendationItem,
  RecommendationSet,
  RecoveryPlan,
  ReviewEvent,
  ReviewState,
  ScenarioCompareResult,
  SceneSearchResponse,
  SourceRegistryRecord,
  TaskStatus,
  UserRole,
} from "./types";

export class ApiError extends Error {
  status: number;
  envelope?: ErrorEnvelope;

  constructor(status: number, message: string, envelope?: ErrorEnvelope) {
    super(message);
    this.status = status;
    this.envelope = envelope;
  }
}

export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  role: UserRole = "demo_viewer",
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Demo-Role", role);
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let envelope: ErrorEnvelope | undefined;
    try {
      const parsed = (await res.json()) as ErrorEnvelope & { detail?: string };
      envelope = parsed;
      throw new ApiError(
        res.status,
        parsed.message ?? parsed.detail ?? `Request failed (${res.status})`,
        envelope,
      );
    } catch (err) {
      if (err instanceof ApiError) throw err;
    }
    throw new ApiError(res.status, `Request failed (${res.status})`, envelope);
  }
  return (await res.json()) as T;
}

export async function fetchArtifactBlob(
  downloadUrl: string,
  role: UserRole,
): Promise<Blob> {
  const headers = new Headers();
  headers.set("X-Demo-Role", role);
  const url = downloadUrl.startsWith("http") ? downloadUrl : `${API_BASE}${downloadUrl}`;
  const res = await fetch(url, { headers });
  if (!res.ok) {
    throw new ApiError(res.status, `Artifact download failed (${res.status})`);
  }
  return res.blob();
}

export const terrashieldApi = {
  // System & Auth
  getHealth: () => requestJson<{ status: string }>("/health"),
  getReady: () => requestJson<ReadinessInfo>("/ready"),
  getPublicConfig: () => requestJson<PublicConfig>("/api/v1/config/public"),
  issueDemoToken: (actorId: string, role: UserRole) =>
    requestJson<{ access_token: string; role: UserRole; warning: string }>(
      "/api/v1/auth/demo-token",
      { method: "POST", body: JSON.stringify({ actor_id: actorId, role }) },
      role,
    ),

  // Sources & Demo Sites
  listSources: () => requestJson<SourceRegistryRecord[]>("/api/v1/sources"),
  listDemoSites: () => requestJson<DemoSiteInfo[]>("/api/v1/demo/sites"),

  // Scenes & Analysis Jobs
  searchScenes: (
    payload: {
      aoi: GeoJSONPolygon;
      before: DateWindow;
      after: DateWindow;
      provider: "local_demo" | "earth_search_stac";
      max_cloud_percent: number;
      limit?: number;
    },
    role: UserRole,
  ) =>
    requestJson<SceneSearchResponse>(
      "/api/v1/scenes/search",
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  createAnalysis: (
    payload: AnalysisRequest,
    role: UserRole,
    idempotencyKey?: string,
  ) =>
    requestJson<AnalysisJobResponse>(
      "/api/v1/analyses",
      {
        method: "POST",
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
        body: JSON.stringify(payload),
      },
      role,
    ),

  runDemoAnalysis: (site: DemoSiteInfo, role: UserRole) =>
    requestJson<AnalysisJobResponse>(
      "/api/v1/analyses",
      {
        method: "POST",
        body: JSON.stringify({
          aoi: site.aoi_geojson,
          before: site.recommended_before,
          after: site.recommended_after,
          provider: "local_demo",
          analysis_types: ["mine_candidate", "forest_disturbance"],
          pipeline_version: "baseline-v1",
          site_label: site.label,
        }),
      },
      role,
    ),

  listAnalyses: (role: UserRole, limit = 20) =>
    requestJson<AnalysisJobResponse[]>(`/api/v1/analyses?limit=${limit}`, {}, role),

  getAnalysis: (jobId: string, role: UserRole) =>
    requestJson<AnalysisJobResponse>(`/api/v1/analyses/${encodeURIComponent(jobId)}`, {}, role),

  cancelAnalysis: (jobId: string, role: UserRole) =>
    requestJson<AnalysisJobResponse>(
      `/api/v1/analyses/${encodeURIComponent(jobId)}/cancel`,
      { method: "POST" },
      role,
    ),

  getAnalysisResults: (jobId: string, role: UserRole) =>
    requestJson<AnalysisResultsResponse>(
      `/api/v1/analyses/${encodeURIComponent(jobId)}/results`,
      {},
      role,
    ),

  // Cases, Reviews & Field Observations
  listCases: (
    role: UserRole,
    filters: {
      state?: string;
      type?: string;
      origin?: string;
      search?: string;
      cursor?: number;
      limit?: number;
    } = {},
  ) => {
    const params = new URLSearchParams();
    if (filters.state) params.set("state", filters.state);
    if (filters.type) params.set("type", filters.type);
    if (filters.origin) params.set("origin", filters.origin);
    if (filters.search) params.set("search", filters.search);
    if (filters.cursor !== undefined) params.set("cursor", String(filters.cursor));
    if (filters.limit !== undefined) params.set("limit", String(filters.limit));
    const qs = params.toString();
    return requestJson<PaginatedCases>(`/api/v1/cases${qs ? `?${qs}` : ""}`, {}, role);
  },

  getCase: (caseId: string, role: UserRole) =>
    requestJson<CaseDetail>(`/api/v1/cases/${encodeURIComponent(caseId)}`, {}, role),

  getCaseContext: (caseId: string, role: UserRole) =>
    requestJson<CaseContextResponse>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/context`,
      {},
      role,
    ),

  reviewCase: (
    caseId: string,
    payload: {
      expected_revision: number;
      target_state: ReviewState;
      reason: string;
      evidence_ids?: string[];
      missing_evidence?: string[];
    },
    role: UserRole,
  ) =>
    requestJson<{ case: CaseDetail; review: ReviewEvent }>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/review`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  listCaseReviews: (caseId: string, role: UserRole) =>
    requestJson<ReviewEvent[]>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/reviews`,
      {},
      role,
    ),

  listObservations: (caseId: string, role: UserRole) =>
    requestJson<FieldObservation[]>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/observations`,
      {},
      role,
    ),

  addObservation: (
    caseId: string,
    payload: {
      observation_type: string;
      consent_confirmed: boolean;
      access_scope: "restricted_team" | "internal_review" | "public_demo";
      measurement_value?: number | string | null;
      unit?: string | null;
      method: string;
      notes?: string;
      latitude?: number | null;
      longitude?: number | null;
      observed_at?: string | null;
    },
    role: UserRole,
  ) =>
    requestJson<FieldObservation>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/observations`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  // Evidence, Exports, Tamper Verification & Audit
  getCaseEvidence: (caseId: string, role: UserRole) =>
    requestJson<CaseEvidenceResponse>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/evidence`,
      {},
      role,
    ),

  exportCaseBundle: (caseId: string, role: UserRole) =>
    requestJson<EvidenceBundleInfo>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/exports`,
      { method: "POST" },
      role,
    ),

  verifyBundle: (bundleId: string, role: UserRole) =>
    requestJson<EvidenceVerificationResult>(
      `/api/v1/evidence/${encodeURIComponent(bundleId)}/verify`,
      { method: "POST" },
      role,
    ),

  verifyUploadedBundle: (
    file: File,
    role: UserRole,
    expectedManifestSha256?: string,
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    const qs = expectedManifestSha256?.trim()
      ? `?expected_manifest_sha256=${encodeURIComponent(expectedManifestSha256.trim())}`
      : "";
    return requestJson<EvidenceVerificationResult>(
      `/api/v1/evidence/verify-upload${qs}`,
      { method: "POST", body: fd },
      role,
    );
  },

  getCaseAudit: (caseId: string, role: UserRole) =>
    requestJson<AuditResponse>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/audit`,
      {},
      role,
    ),

  // Recommendations & What-If Comparison
  listRecommendations: (caseId: string, role: UserRole) =>
    requestJson<RecommendationSet[]>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/recommendations`,
      {},
      role,
    ),

  generateRecommendations: (
    caseId: string,
    payload: {
      expected_case_revision?: number;
      include_hypothetical_scores?: boolean;
      custom_criteria?: Record<string, Record<string, number | null>>;
      strict_access_gate?: boolean;
      jurisdiction?: string;
    },
    role: UserRole,
  ) =>
    requestJson<RecommendationSet>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/recommendations`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  compareRecommendations: (
    caseId: string,
    payload: {
      rec_set_id?: string;
      scenarios: Record<string, Record<string, number>>;
      criteria_overrides?: Record<string, Record<string, number | null>>;
    },
    role: UserRole,
  ) =>
    requestJson<ScenarioCompareResult>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/recommendations/compare`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  reviewRecommendation: (
    recommendationId: string,
    payload: {
      expected_revision: number;
      decision: "approve" | "reject" | "request_data";
      reason: string;
    },
    role: UserRole,
  ) =>
    requestJson<RecommendationItem>(
      `/api/v1/recommendations/${encodeURIComponent(recommendationId)}/review`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  // Recovery Plans, Tasks & Monitoring
  listPlans: (role: UserRole) => requestJson<RecoveryPlan[]>("/api/v1/plans", {}, role),

  listCasePlans: (caseId: string, role: UserRole) =>
    requestJson<RecoveryPlan[]>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/plans`,
      {},
      role,
    ),

  getPlan: (planId: string, role: UserRole) =>
    requestJson<RecoveryPlan>(`/api/v1/plans/${encodeURIComponent(planId)}`, {}, role),

  createPlan: (
    caseId: string,
    payload: {
      rec_set_id?: string;
      recommendation_ids?: string[];
      title: string;
      objectives: string;
      next_review_date?: string | null;
    },
    role: UserRole,
  ) =>
    requestJson<RecoveryPlan>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/plans`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  patchPlan: (
    planId: string,
    payload: {
      expected_revision: number;
      title?: string;
      objectives?: string;
      next_review_date?: string | null;
      unresolved_risks?: string[];
    },
    role: UserRole,
  ) =>
    requestJson<RecoveryPlan>(
      `/api/v1/plans/${encodeURIComponent(planId)}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      role,
    ),

  reviewPlan: (
    planId: string,
    payload: {
      expected_revision: number;
      decision: "approve" | "reject" | "request_changes";
      reason: string;
      prerequisites_verified: boolean;
    },
    role: UserRole,
  ) =>
    requestJson<RecoveryPlan>(
      `/api/v1/plans/${encodeURIComponent(planId)}/review`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  addPlanTask: (
    planId: string,
    payload: {
      title: string;
      category?: string;
      responsible_role: string;
      owner_name?: string | null;
      due_date?: string | null;
      prerequisites?: string[];
      verification_requirement?: string;
    },
    role: UserRole,
  ) =>
    requestJson<ActionTask>(
      `/api/v1/plans/${encodeURIComponent(planId)}/tasks`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  patchTask: (
    taskId: string,
    payload: {
      expected_revision: number;
      target_status?: TaskStatus;
      owner_name?: string | null;
      due_date?: string | null;
      prerequisites_satisfied?: boolean;
      evidence_refs?: string[];
      reason?: string;
    },
    role: UserRole,
  ) =>
    requestJson<ActionTask>(
      `/api/v1/tasks/${encodeURIComponent(taskId)}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      role,
    ),

  getPlanMonitoring: (planId: string, role: UserRole) =>
    requestJson<PlanMonitoringResponse>(
      `/api/v1/plans/${encodeURIComponent(planId)}/monitoring`,
      {},
      role,
    ),

  addMonitoringObservation: (
    planId: string,
    payload: {
      indicator_id: string;
      observed_at: string;
      value?: number | null;
      unit: string;
      method: string;
      valid_coverage_fraction?: number | null;
      source_ref?: string | null;
      evidence_refs?: string[];
      data_origin: DataOrigin;
      notes?: string;
      ndvi_delta_vs_baseline?: number | null;
    },
    role: UserRole,
  ) =>
    requestJson<{
      observation: MonitoringObservation;
      recurrence_flagged: boolean;
      duplicate_alert_suppressed: boolean;
      ndvi_delta_vs_baseline_used: number | null;
      comparability_note: string;
    }>(
      `/api/v1/plans/${encodeURIComponent(planId)}/monitoring/observations`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),

  reviewMonitoring: (
    planId: string,
    payload: {
      target_status: MonitoringPlanStatus;
      reason: string;
      criteria_verified: boolean;
    },
    role: UserRole,
  ) =>
    requestJson<RecoveryPlan>(
      `/api/v1/plans/${encodeURIComponent(planId)}/monitoring/review`,
      { method: "POST", body: JSON.stringify(payload) },
      role,
    ),
};
