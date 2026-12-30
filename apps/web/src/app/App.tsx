import { useCallback, useEffect, useState } from "react";
import { terrashieldApi } from "../api/client";
import type {
  AnalysisJobResponse,
  CaseSummary,
  DemoSiteInfo,
  PublicConfig,
  RecoveryPlanSummary,
  SourceRegistryRecord,
  UserRole,
} from "../api/types";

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
  const [sites, setSites] = useState<DemoSiteInfo[]>([]);
  const [sources, setSources] = useState<SourceRegistryRecord[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [jobs, setJobs] = useState<AnalysisJobResponse[]>([]);
  const [plans, setPlans] = useState<RecoveryPlanSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [jobMessage, setJobMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadDashboard = useCallback(async (activeRole: UserRole) => {
    setLoading(true);
    setError(null);
    try {
      const [cfg, siteList, sourceList, casePage, jobList, planList] = await Promise.all([
        terrashieldApi.getPublicConfig(),
        terrashieldApi.listDemoSites(),
        terrashieldApi.listSources(),
        terrashieldApi.listCases(activeRole),
        terrashieldApi.listAnalyses(activeRole),
        terrashieldApi.listPlans(activeRole),
      ]);
      setConfig(cfg);
      setSites(siteList);
      setSources(sourceList);
      setCases(casePage.items);
      setJobs(jobList);
      setPlans(planList);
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

  useEffect(() => {
    void loadDashboard(role);
  }, [loadDashboard, role]);

  useEffect(() => {
    const active = NAV_ITEMS.find((item) => item.id === section);
    document.title = `${active?.title ?? "Workspace"} | TerraShield — Environmental Investigation & Recovery`;
  }, [section]);

  async function handleRunDemoSite(site: DemoSiteInfo) {
    setSubmitting(true);
    setJobMessage(null);
    setError(null);
    try {
      const job = await terrashieldApi.runDemoAnalysis(site, role);
      setJobMessage(`Queued job ${job.job_id} (${job.status}) for "${site.label}".`);
      setTimeout(() => void loadDashboard(role), 800);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to queue demo analysis.");
    } finally {
      setSubmitting(false);
    }
  }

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
          <div className="alert-box alert-box--error" role="alert" style={{ marginBlockEnd: "1rem" }}>
            {error}
          </div>
        )}
        {jobMessage && (
          <div className="card" role="status" aria-live="polite" style={{ marginBlockEnd: "1rem" }}>
            {jobMessage}
          </div>
        )}

        {section === "overview" && (
          <section className="stack">
            <div>
              <h1 className="page-title">TerraShield Investigation &amp; Recovery Workspace</h1>
              <p className="page-subtitle">
                Detect Change. Verify Evidence. Guide Recovery. Foundation shell wired to FastAPI
                OpenAPI contracts.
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

            <div className="card stack">
              <h2 className="section-heading">Active Engine Status</h2>
              <p>
                Pipeline:{" "}
                <span className="mono">
                  {config?.ml_status.active_model ?? "spectral-baseline-screen (baseline-v1)"}
                </span>{" "}
                —{" "}
                <span className="status-pill status-pill--synthetic">
                  Not a trained neural model
                </span>
              </p>
              <p>
                Recommendations:{" "}
                <span className="mono">{config?.recommendation_mode ?? "rules"}</span> (LLM:{" "}
                {config?.llm_enabled ? "enabled" : "disabled by default"}).
              </p>
              <div className="inline-actions">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setSection("investigate")}
                >
                  Open demo analysis
                </button>
                <button
                  type="button"
                  className="btn btn--secondary"
                  onClick={() => void loadDashboard(role)}
                >
                  Refresh backend state
                </button>
              </div>
            </div>
          </section>
        )}

        {section === "investigate" && (
          <section className="stack">
            <div>
              <h1 className="page-title">Investigate &amp; Demo Sites</h1>
              <p className="page-subtitle">
                Run bounded offline screening on preloaded local fixtures. MapLibre GL JS
                swipe/layer workspace will be expanded inside <span className="mono">src/features/map</span>.
              </p>
            </div>
            {sites.length === 0 ? (
              <div className="empty-state">
                No cached local demo sites loaded. Run{" "}
                <span className="mono">python scripts/seed_demo.py</span> and refresh.
              </div>
            ) : (
              sites.map((site) => (
                <article key={site.site_id} className="card stack">
                  <div className="inline-actions">
                    <h2 className="section-heading" style={{ margin: 0 }}>
                      {site.label}
                    </h2>
                    <span className="status-pill status-pill--synthetic">
                      Origin: {site.data_origin}
                    </span>
                  </div>
                  <p>{site.description}</p>
                  <p className="mono">
                    Before: {site.recommended_before.start} to {site.recommended_before.end} |
                    After: {site.recommended_after.start} to {site.recommended_after.end}
                  </p>
                  <p>{site.boundary_note}</p>
                  <div className="inline-actions">
                    <button
                      type="button"
                      className="btn"
                      disabled={submitting || role === "demo_viewer"}
                      onClick={() => void handleRunDemoSite(site)}
                    >
                      {submitting ? "Queueing…" : "Run baseline screening"}
                    </button>
                    {role === "demo_viewer" && (
                      <span className="kpi-hint">
                        Switch demo role to Analyst or Admin to queue jobs.
                      </span>
                    )}
                  </div>
                </article>
              ))
            )}
          </section>
        )}

        {section === "cases" && (
          <section className="stack">
            <div>
              <h1 className="page-title">Case Queue</h1>
              <p className="page-subtitle">
                Traceable disturbance candidates — review state and legal boundary status remain
                strictly separated.
              </p>
            </div>
            <div className="card table-scroll">
              {cases.length === 0 ? (
                <p className="empty-state">
                  No cases recorded yet. Queue a demo analysis from Investigate to generate a
                  traceable candidate.
                </p>
              ) : (
                <table>
                  <caption>Persisted disturbance candidate cases</caption>
                  <thead>
                    <tr>
                      <th scope="col">Case ID</th>
                      <th scope="col">Site</th>
                      <th scope="col">Origin</th>
                      <th scope="col">Area (ha)</th>
                      <th scope="col">Boundary</th>
                      <th scope="col">Review State</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cases.map((c) => (
                      <tr key={c.case_id}>
                        <td className="mono">{c.case_id}</td>
                        <td>{c.site_label}</td>
                        <td>
                          <span className="status-pill status-pill--synthetic">{c.origin}</span>
                        </td>
                        <td>{c.changed_area_ha ?? "unknown"}</td>
                        <td>{c.boundary.status}</td>
                        <td>{c.review_state}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        )}

        {section === "recovery" && (
          <section className="stack">
            <div>
              <h1 className="page-title">Recovery Plans &amp; Monitoring</h1>
              <p className="page-subtitle">
                Draft plans require authorized specialist verification and prerequisites before
                execution.
              </p>
            </div>
            <div className="card table-scroll">
              {plans.length === 0 ? (
                <p className="empty-state">
                  No recovery plans created yet. Full plan builder UI belongs in{" "}
                  <span className="mono">src/features/recovery</span>.
                </p>
              ) : (
                <table>
                  <caption>Recovery plans linked to reviewed cases</caption>
                  <thead>
                    <tr>
                      <th scope="col">Plan ID</th>
                      <th scope="col">Case</th>
                      <th scope="col">Title</th>
                      <th scope="col">Status</th>
                      <th scope="col">Monitoring</th>
                      <th scope="col">Tasks</th>
                    </tr>
                  </thead>
                  <tbody>
                    {plans.map((p) => (
                      <tr key={p.plan_id}>
                        <td className="mono">{p.plan_id}</td>
                        <td className="mono">{p.case_id}</td>
                        <td>{p.title}</td>
                        <td>{p.status}</td>
                        <td>{p.monitoring_status}</td>
                        <td>{p.tasks.length}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        )}

        {section === "sources" && (
          <section className="stack">
            <div>
              <h1 className="page-title">Sources &amp; System Limitations</h1>
              <p className="page-subtitle">
                Versioned dataset, regulatory, and ecological knowledge registry with license and
                verification status.
              </p>
            </div>
            <div className="card table-scroll">
              <table>
                <caption>Registered public sources and verification state</caption>
                <thead>
                  <tr>
                    <th scope="col">Source ID</th>
                    <th scope="col">Title</th>
                    <th scope="col">Scope</th>
                    <th scope="col">Status</th>
                    <th scope="col">License</th>
                  </tr>
                </thead>
                <tbody>
                  {sources.map((s) => (
                    <tr key={s.source_id}>
                      <td className="mono">{s.source_id}</td>
                      <td>{s.title}</td>
                      <td>{s.scope}</td>
                      <td>{s.verification_status}</td>
                      <td>{s.license}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </main>

      <footer className="site-footer">
        TerraShield 2.0 Research Prototype — Greenovate 2027. Decision support only; no automatic
        claims of environmental crime or unverified ecological outcomes.
      </footer>
    </>
  );
}
