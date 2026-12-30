import { useCallback, useEffect, useState } from "react";
import { terrashieldApi } from "../api/client";
import type {
  AnalysisJobResponse,
  CaseSummary,
  DemoSiteInfo,
  PublicConfig,
  ReadinessInfo,
  RecommendationSet,
  RecoveryPlan,
  SourceRegistryRecord,
  UserRole,
} from "../api/types";
import { OriginBadge, StatusPill } from "../components/StatusPrimitives";
import { AnalysesPanel } from "../features/analyses/AnalysesPanel";
import { CasesWorkspace } from "../features/cases/CasesWorkspace";
import { TerraMap } from "../features/map/TerraMap";
import beforeImage from "../features/map/singrauli/before.png";
import afterImage from "../features/map/singrauli/after.png";
import corners from "../features/map/singrauli/corners.json";
import { RecoveryWorkspace } from "../features/recovery/RecoveryWorkspace";
import { SourcesView } from "../features/sources/SourcesView";

type NavSection = "overview" | "investigate" | "cases" | "recovery" | "sources";

const NAV_ITEMS: Array<{ id: NavSection; label: string; title: string }> = [
  { id: "overview", label: "Overview", title: "Overview" },
  { id: "investigate", label: "Investigate", title: "New Analysis" },
  { id: "cases", label: "Case queue", title: "Case Queue" },
  { id: "recovery", label: "Recovery plans", title: "Recovery Plans" },
  { id: "sources", label: "Sources / About", title: "Sources & Limitations" },
];

export function App() {
  const [section, setSection] = useState<NavSection>("overview");
  const [role, setRole] = useState<UserRole>("analyst");
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [ready, setReady] = useState<ReadinessInfo | null>(null);
  const [sites, setSites] = useState<DemoSiteInfo[]>([]);
  const [sources, setSources] = useState<SourceRegistryRecord[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [jobs, setJobs] = useState<AnalysisJobResponse[]>([]);
  const [plans, setPlans] = useState<RecoveryPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [overviewSiteId, setOverviewSiteId] = useState<string>("");
  const [showBefore, setShowBefore] = useState(false);
  const [prefillCaseId, setPrefillCaseId] = useState<string | null>(null);
  const [prefillRecSet, setPrefillRecSet] = useState<RecommendationSet | null>(null);

  const notify = useCallback((msg: string) => {
    setError(null);
    setNotice(msg);
  }, []);

  const reportError = useCallback((msg: string) => {
    setError(msg);
  }, []);

  const loadDashboard = useCallback(async (activeRole: UserRole) => {
    setLoading(true);
    setError(null);
    try {
      const [cfg, siteList, sourceList, casePage, jobList, planList] = await Promise.all([
        terrashieldApi.getPublicConfig(),
        terrashieldApi.listDemoSites(),
        terrashieldApi.listSources(),
        terrashieldApi.listCases(activeRole),
        terrashieldApi.listAnalyses(activeRole, 20),
        terrashieldApi.listPlans(activeRole),
      ]);
      setConfig(cfg);
      setSites(siteList);
      setOverviewSiteId((prev) => prev || siteList[0]?.site_id || "");
      setSources(sourceList);
      setCases(casePage.items);
      setJobs(jobList);
      setPlans(planList);
      try {
        setReady(await terrashieldApi.getReady());
      } catch {
        setReady(null);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? `API unavailable: ${err.message}. Start FastAPI on port 8000 to inspect live backend state.`
          : "API unavailable.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshCases = useCallback(
    async (filters?: { state?: string; type?: string; origin?: string; search?: string }) => {
      try {
        const page = await terrashieldApi.listCases(role, filters);
        setCases(page.items);
      } catch (err) {
        reportError(err instanceof Error ? err.message : "Failed to filter cases.");
      }
    },
    [role, reportError],
  );

  useEffect(() => {
    void loadDashboard(role);
  }, [loadDashboard, role]);

  useEffect(() => {
    const active = NAV_ITEMS.find((item) => item.id === section);
    document.title = `${active?.title ?? "Workspace"} | TerraShield — Environmental Investigation & Recovery`;
  }, [section]);

  function openCase(caseId: string) {
    setSelectedCaseId(caseId);
    setSection("cases");
  }

  function openRecoveryBuilder(caseId: string, recSet: RecommendationSet) {
    setPrefillCaseId(caseId);
    setPrefillRecSet(recSet);
    setSection("recovery");
  }

  const overviewSite = sites.find((s) => s.site_id === overviewSiteId) ?? sites[0] ?? null;
  const singrauli = overviewSite?.site_id === "singrauli-s2";
  const syntheticBoundary = overviewSite?.site_id === "toy-grid-demo";

  return (
    <>
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      <header className="site-header">
        <div className="header-inner">
          <div className="brand-group">
            <span className="brand-mark" aria-hidden="true">
              TS
            </span>
            <a
              href="#overview"
              className="brand-title"
              onClick={(e) => {
                e.preventDefault();
                setSection("overview");
              }}
            >
              TerraShield
            </a>
            <span className="mode-badge">
              Mode: {config?.app_mode ?? "offline_demo"}
            </span>
          </div>

          <nav className="site-nav" aria-label="Primary">
            <ul>
              {NAV_ITEMS.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    className="nav-button"
                    aria-current={section === item.id ? "page" : undefined}
                    onClick={() => setSection(item.id)}
                  >
                    {item.label}
                  </button>
                </li>
              ))}
            </ul>
          </nav>

          <div className="role-selector">
            <label htmlFor="demo-role-select">Demo role:</label>
            <select
              id="demo-role-select"
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
            >
              <option value="demo_viewer">Demo viewer (read-only)</option>
              <option value="analyst">Analyst</option>
              <option value="ecology_specialist">Ecology specialist</option>
              <option value="field_team">Field team</option>
              <option value="land_manager">Land manager</option>
              <option value="admin">Admin</option>
            </select>
          </div>
        </div>
      </header>

      <div className="disclaimer-bar" role="note">
        <div className="disclaimer-inner">
          <strong>Decision-support prototype:</strong> Detected land-cover change is{" "}
          <strong>not</strong> proof of illegality or environmental crime. Synthetic fixtures
          are explicitly labeled and local demo roles never represent official government approvals.
        </div>
      </div>

      <main id="main-content" className="main-container" tabIndex={-1}>
        {error && (
          <div className="alert-box alert-box--error map-toolbar" role="alert" style={{ marginBlockEnd: "1rem" }}>
            <span>{error}</span>
            <button type="button" className="btn btn--secondary btn--sm" onClick={() => setError(null)}>
              Dismiss
            </button>
          </div>
        )}
        {notice && (
          <div className="alert-box alert-box--ok map-toolbar" role="status" aria-live="polite" style={{ marginBlockEnd: "1rem" }}>
            <span>{notice}</span>
            <button type="button" className="btn btn--secondary btn--sm" onClick={() => setNotice(null)}>
              Dismiss
            </button>
          </div>
        )}

        {section === "overview" && (
          <section className="stack">
            <div>
              <h1 className="page-title">TerraShield Investigation &amp; Recovery Workspace</h1>
              <p className="page-subtitle">
                Detect Change. Verify Evidence. Guide Recovery. Map-first workspace connected to the
                FastAPI backend (<span className="mono">35 paths / 40 ops</span>).
              </p>
            </div>

            <div className="kpi-grid">
              <div className="card">
                <p className="kpi-label">Recent Analyses</p>
                <p className="kpi-value">{loading ? "—" : jobs.length}</p>
                <p className="kpi-hint">Actual persisted SQLite jobs</p>
              </div>
              <div className="card">
                <p className="kpi-label">Candidate Cases</p>
                <p className="kpi-value">{loading ? "—" : cases.length}</p>
                <p className="kpi-hint">Visible to role: {role}</p>
              </div>
              <div className="card">
                <p className="kpi-label">Recovery Plans</p>
                <p className="kpi-value">{loading ? "—" : plans.length}</p>
                <p className="kpi-hint">Draft and specialist-reviewed plans</p>
              </div>
              <div className="card">
                <p className="kpi-label">Registered Sources</p>
                <p className="kpi-value">{loading ? "—" : sources.length}</p>
                <p className="kpi-hint">Versioned registry entries</p>
              </div>
            </div>

            <div className="workspace-grid">
              <div className="stack">
                {singrauli && (
                  <div className="inline-actions" role="group" aria-label="Satellite acquisition">
                    <button className={showBefore ? "btn" : "btn btn--secondary"}
                      aria-pressed={showBefore} onClick={() => setShowBefore(true)}>
                      Before · 27 Nov 2019
                    </button>
                    <button className={showBefore ? "btn btn--secondary" : "btn"}
                      aria-pressed={!showBefore} onClick={() => setShowBefore(false)}>
                      After · 25 Nov 2026
                    </button>
                  </div>
                )}
                <TerraMap
                  title={overviewSite ? overviewSite.label : "Cached AOI Preview"}
                  origin={overviewSite?.data_origin ?? "synthetic_demo"}
                  boundaryStatus={syntheticBoundary ? "synthetic_demo" : "unavailable"}
                  boundarySynthetic={syntheticBoundary}
                  previewSrc={singrauli ? (showBefore ? beforeImage : afterImage) : undefined}
                  overlayBoundsWgs84={singrauli ? corners : undefined}
                  aoiGeoJson={overviewSite?.aoi_geojson ?? null}
                  role={role}
                  showControls={false}
                  dateCaption={
                    singrauli
                      ? `Contains modified Copernicus Sentinel data ${showBefore ? "2019" : "2026"}`
                      : overviewSite
                      ? `${overviewSite.recommended_before.start}..${overviewSite.recommended_before.end} vs ${overviewSite.recommended_after.start}..${overviewSite.recommended_after.end}`
                      : undefined
                  }
                />
              </div>

              <div className="stack">
                <div className="card stack">
                  <h2 className="section-heading" style={{ margin: 0 }}>
                    Active Engine Disclosures
                  </h2>
                  <div className="badge-row">
                    <StatusPill tone="synthetic" symbol="◆">
                      Not a trained neural model
                    </StatusPill>
                    <StatusPill tone="neutral">Uncalibrated</StatusPill>
                    <StatusPill tone="info">
                      LLM: {config?.llm_enabled ? "enabled" : "disabled"}
                    </StatusPill>
                  </div>
                  <p style={{ margin: 0, fontSize: "0.88rem" }}>
                    Detector:{" "}
                    <span className="mono">
                      {config?.ml_status.active_model ?? "spectral-baseline-screen (baseline-v1)"}
                    </span>
                    <br />
                    Recommendations:{" "}
                    <span className="mono">{config?.recommendation_mode ?? "rules_plus_bm25"}</span>
                  </p>
                  {sites.length > 0 && (
                    <div className="field">
                      <label htmlFor="overview-site-select">Study area</label>
                      <select
                        id="overview-site-select"
                        value={overviewSite?.site_id ?? ""}
                        onChange={(e) => setOverviewSiteId(e.target.value)}
                      >
                        {sites.map((s) => (
                          <option key={s.site_id} value={s.site_id}>
                            {s.label} ({s.data_origin})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                  <div className="inline-actions">
                    <button type="button" className="btn" onClick={() => setSection("investigate")}>
                      New Analysis
                    </button>
                    <button type="button" className="btn btn--secondary" onClick={() => setSection("cases")}>
                      Open Case Queue
                    </button>
                    <button type="button" className="btn btn--secondary" onClick={() => void loadDashboard(role)}>
                      Refresh
                    </button>
                  </div>
                </div>

                <div className="card stack">
                  <h2 className="section-heading" style={{ margin: 0 }}>
                    Recent Analysis Activity
                  </h2>
                  {jobs.length === 0 ? (
                    <p className="empty-state" style={{ margin: 0 }}>
                      Open <strong>Investigate</strong> to run your first analysis.
                    </p>
                  ) : (
                    <ul className="timeline-list">
                      {jobs.slice(0, 4).map((j) => (
                        <li key={j.job_id} className="timeline-item">
                          <div className="map-toolbar">
                            <span className="mono">{j.job_id}</span>
                            <OriginBadge origin={j.data_origin} />
                          </div>
                          <div className="field-hint">
                            {j.status} · {j.stage}
                            {j.case_ids.map((cid) => (
                              <span key={cid}>
                                {" "}
                                ·{" "}
                                <button type="button" className="btn-link" onClick={() => openCase(cid)}>
                                  {cid}
                                </button>
                              </span>
                            ))}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          </section>
        )}

        {section === "investigate" && (
          <AnalysesPanel
            initialSiteId={overviewSiteId}
            sites={sites}
            jobs={jobs}
            config={config}
            role={role}
            onRefresh={() => loadDashboard(role)}
            onOpenCase={openCase}
            onNotify={notify}
            onError={reportError}
          />
        )}

        {section === "cases" && (
          <CasesWorkspace
            cases={cases}
            selectedCaseId={selectedCaseId}
            onSelectCase={setSelectedCaseId}
            role={role}
            onRefreshCases={refreshCases}
            onOpenRecoveryPlanBuilder={openRecoveryBuilder}
            onNotify={notify}
            onError={reportError}
          />
        )}

        {section === "recovery" && (
          <RecoveryWorkspace
            cases={cases}
            plans={plans}
            prefillCaseId={prefillCaseId}
            prefillRecSet={prefillRecSet}
            onClearPrefill={() => {
              setPrefillCaseId(null);
              setPrefillRecSet(null);
            }}
            role={role}
            onRefresh={() => loadDashboard(role)}
            onNotify={notify}
            onError={reportError}
          />
        )}

        {section === "sources" && (
          <SourcesView sources={sources} config={config} ready={ready} />
        )}
      </main>

      <footer className="site-footer">
        TerraShield 2.0 Research Prototype — Greenovate 2027. Decision support only; no automatic
        claims of environmental crime or unverified ecological outcomes.
      </footer>
    </>
  );
}
