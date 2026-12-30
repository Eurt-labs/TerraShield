import type {
  AnalysisJobResponse,
  DemoSiteInfo,
  ErrorEnvelope,
  PaginatedCases,
  PublicConfig,
  RecoveryPlanSummary,
  SourceRegistryRecord,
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

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  role: UserRole = "demo_viewer",
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Demo-Role", role);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let envelope: ErrorEnvelope | undefined;
    try {
      envelope = (await res.json()) as ErrorEnvelope;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(
      res.status,
      envelope?.message ?? `Request failed (${res.status})`,
      envelope,
    );
  }
  return (await res.json()) as T;
}

export const terrashieldApi = {
  getPublicConfig: () => requestJson<PublicConfig>("/api/v1/config/public"),
  listSources: () => requestJson<SourceRegistryRecord[]>("/api/v1/sources"),
  listDemoSites: () => requestJson<DemoSiteInfo[]>("/api/v1/demo/sites"),
  listCases: (role: UserRole) => requestJson<PaginatedCases>("/api/v1/cases", {}, role),
  listAnalyses: (role: UserRole) =>
    requestJson<AnalysisJobResponse[]>("/api/v1/analyses?limit=10", {}, role),
  listPlans: (role: UserRole) =>
    requestJson<RecoveryPlanSummary[]>("/api/v1/plans", {}, role),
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
};
