import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, terrashieldApi } from "../../api/client";
import type {
  AuditResponse,
  CaseContextResponse,
  CaseDetail,
  CaseEvidenceResponse,
  CaseSummary,
  FieldObservation,
  RecommendationSet,
  ReviewEvent,
  ReviewState,
  UserRole,
} from "../../api/types";
import {
  BoundaryBadge,
  OriginBadge,
  StatusPill,
  TabBar,
  formatNum,
  formatPct,
} from "../../components/StatusPrimitives";
import { BeforeAfterSwipe } from "../map/BeforeAfterSwipe";
import { TerraMap } from "../map/TerraMap";
import { RecommendationsPanel } from "../recommendations/RecommendationsPanel";
import { EvidencePanel } from "./EvidencePanel";

const CASE_TABS = [
  { id: "map", label: "Map & Imagery" },
  { id: "review", label: "Review & Field Obs" },
  { id: "evidence", label: "Evidence & Audit" },
  { id: "impact", label: "Impact & Recommendations" },
];

export function CasesWorkspace({
  cases,
  selectedCaseId,
  onSelectCase,
  role,
  onRefreshCases,
  onOpenRecoveryPlanBuilder,
  onNotify,
  onError,
}: {
  cases: CaseSummary[];
  selectedCaseId: string | null;
  onSelectCase: (id: string) => void;
  role: UserRole;
  onRefreshCases: (filters?: {
    state?: string;
    type?: string;
    origin?: string;
    search?: string;
  }) => Promise<void>;
  onOpenRecoveryPlanBuilder: (caseId: string, recSet: RecommendationSet) => void;
  onNotify: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [filterState, setFilterState] = useState("");
  const [filterType, setFilterType] = useState("");
  const [filterOrigin, setFilterOrigin] = useState("");
  const [filterSearch, setFilterSearch] = useState("");

  const [tab, setTab] = useState("map");
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [context, setContext] = useState<CaseContextResponse | null>(null);
  const [reviews, setReviews] = useState<ReviewEvent[]>([]);
  const [observations, setObservations] = useState<FieldObservation[]>([]);
  const [evidence, setEvidence] = useState<CaseEvidenceResponse | null>(null);
  const [recSets, setRecSets] = useState<RecommendationSet[]>([]);
  const [audit, setAudit] = useState<AuditResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Case review form
  const [targetState, setTargetState] = useState<ReviewState>("under_review");
  const [reviewReason, setReviewReason] = useState("");
  const [missingInput, setMissingInput] = useState("");

  // Field observation form
  const [obsType, setObsType] = useState("site_condition");
  const [obsConsent, setObsConsent] = useState(false);
  const [obsScope, setObsScope] = useState<"restricted_team" | "internal_review" | "public_demo">("internal_review");
  const [obsMethod, setObsMethod] = useState("Authorized field transect");
  const [obsNotes, setObsNotes] = useState("");
  const [obsLat, setObsLat] = useState("");
  const [obsLon, setObsLon] = useState("");

  const effectiveCaseId = selectedCaseId ?? cases[0]?.case_id ?? null;

  const loadDetail = useCallback(
    async (caseId: string) => {
      setLoadingDetail(true);
      try {
        const [d, ctx, revs, obs, ev, recs] = await Promise.all([
          terrashieldApi.getCase(caseId, role),
          terrashieldApi.getCaseContext(caseId, role),
          terrashieldApi.listCaseReviews(caseId, role),
          terrashieldApi.listObservations(caseId, role),
          terrashieldApi.getCaseEvidence(caseId, role),
          terrashieldApi.listRecommendations(caseId, role),
        ]);
        setDetail(d);
        setContext(ctx);
        setReviews(revs);
        setObservations(obs);
        setEvidence(ev);
        setRecSets(recs);

        if (role !== "demo_viewer") {
          try {
            setAudit(await terrashieldApi.getCaseAudit(caseId, role));
          } catch {
            setAudit(null);
          }
        } else {
          setAudit(null);
        }
      } catch (err) {
        onError(err instanceof Error ? err.message : "Failed to load case details.");
      } finally {
        setLoadingDetail(false);
      }
    },
    [role, onError],
  );

  useEffect(() => {
    if (effectiveCaseId) void loadDetail(effectiveCaseId);
    else setDetail(null);
  }, [effectiveCaseId, loadDetail]);

  async function handleFilterSubmit(e: FormEvent) {
    e.preventDefault();
    await onRefreshCases({
      state: filterState || undefined,
      type: filterType || undefined,
      origin: filterOrigin || undefined,
      search: filterSearch.trim() || undefined,
    });
  }

  async function handleReviewSubmit(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      const res = await terrashieldApi.reviewCase(
        detail.case_id,
        {
          expected_revision: detail.revision,
          target_state: targetState,
          reason: reviewReason.trim(),
          missing_evidence: missingInput
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        },
        role,
      );
      setDetail(res.case);
      setReviewReason("");
      setMissingInput("");
      onNotify(
        `Case ${detail.case_id} updated: ${res.review.previous_state} → ${res.review.new_state} (rev ${res.case.revision}).`,
      );
      await Promise.all([loadDetail(detail.case_id), onRefreshCases()]);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        onError(`Revision/state conflict: ${err.message}. Reloaded latest state.`);
        await loadDetail(detail.case_id);
      } else {
        onError(err instanceof Error ? err.message : "Review failed.");
      }
    }
  }

  async function handleAddObs(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    if (!obsConsent) {
      onError("Informed consent and authorization must be confirmed before submission.");
      return;
    }
    if ((obsLat.trim() === "") !== (obsLon.trim() === "")) {
      onError("Provide both latitude and longitude, or leave both blank.");
      return;
    }
    try {
      await terrashieldApi.addObservation(
        detail.case_id,
        {
          observation_type: obsType,
          consent_confirmed: obsConsent,
          access_scope: obsScope,
          method: obsMethod.trim(),
          notes: obsNotes.trim(),
          latitude: obsLat.trim() ? Number(obsLat) : null,
          longitude: obsLon.trim() ? Number(obsLon) : null,
        },
        role,
      );
      setObsNotes("");
      setObsConsent(false);
      onNotify(`Recorded field observation (${obsType}) on ${detail.case_id}.`);
      await loadDetail(detail.case_id);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Field observation failed.");
    }
  }

  const canReview = ["analyst", "ecology_specialist", "admin"].includes(role);
  const canAddObs = ["field_team", "ecology_specialist", "admin"].includes(role);
  const metrics = detail?.metrics_snapshot ?? {};

  return (
    <section className="stack">
      <div>
        <h1 className="page-title">Case Queue &amp; Investigation Workspace</h1>
        <p className="page-subtitle">
          Physical change screening, boundary provenance, and review decisions remain strictly
          separate. <strong>Reviewed disturbance ≠ proven violation.</strong>
        </p>
      </div>

      {/* Accessible Search & Filter Form */}
      <search>
        <form className="card form-grid" onSubmit={(e) => void handleFilterSubmit(e)} aria-label="Filter cases">
          <div className="field">
            <label htmlFor="case-q">Search ID or site</label>
            <input
              id="case-q"
              type="search"
              value={filterSearch}
              onChange={(e) => setFilterSearch(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="case-state-filter">Review state</label>
            <select id="case-state-filter" value={filterState} onChange={(e) => setFilterState(e.target.value)}>
              <option value="">All states</option>
              <option value="candidate">candidate</option>
              <option value="under_review">under_review</option>
              <option value="needs_more_evidence">needs_more_evidence</option>
              <option value="reviewed_disturbance">reviewed_disturbance</option>
              <option value="dismissed">dismissed</option>
              <option value="referred">referred</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="case-type-filter">Candidate type</label>
            <select id="case-type-filter" value={filterType} onChange={(e) => setFilterType(e.target.value)}>
              <option value="">All types</option>
              <option value="mine_candidate">mine_candidate</option>
              <option value="forest_disturbance">forest_disturbance</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="case-origin-filter">Data origin</label>
            <select id="case-origin-filter" value={filterOrigin} onChange={(e) => setFilterOrigin(e.target.value)}>
              <option value="">All origins</option>
              <option value="synthetic_demo">synthetic_demo</option>
              <option value="observed_public">observed_public</option>
              <option value="observed_authorized">observed_authorized</option>
            </select>
          </div>
          <div className="field" style={{ justifyContent: "flex-end" }}>
            <button type="submit" className="btn">Apply Filters</button>
          </div>
        </form>
      </search>

      <div className="cases-layout">
        {/* Queue list */}
        <aside className="card stack" aria-label="Case queue list">
          <h2 className="section-heading" style={{ margin: 0 }}>
            Cases ({cases.length})
          </h2>
          {cases.length === 0 ? (
            <p className="empty-state" style={{ margin: 0 }}>
              No cases match your filters. Run a demo analysis from <strong>Investigate</strong>.
            </p>
          ) : (
            <div className="stack" style={{ gap: "0.55rem" }}>
              {cases.map((c) => (
                <button
                  key={c.case_id}
                  type="button"
                  className="case-list-item"
                  aria-current={c.case_id === effectiveCaseId ? "true" : undefined}
                  onClick={() => onSelectCase(c.case_id)}
                >
                  <div className="map-toolbar">
                    <span className="mono" style={{ fontWeight: 700 }}>{c.case_id}</span>
                    <StatusPill tone="neutral">{c.review_state}</StatusPill>
                  </div>
                  <div style={{ fontSize: "0.88rem", fontWeight: 600 }}>{c.site_label}</div>
                  <div className="badge-row">
                    <OriginBadge origin={c.origin} />
                    <span className="field-hint">{formatNum(c.changed_area_ha, 2)} ha</span>
                    <span className="field-hint">{c.priority.level}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </aside>

        {/* Detail Panel */}
        <div className="stack">
          {!detail ? (
            <div className="card empty-state">
              {loadingDetail ? "Loading case details…" : "Select a case from the queue to inspect imagery, evidence, and recommendations."}
            </div>
          ) : (
            <>
              <div className="card stack">
                <div className="map-toolbar">
                  <div>
                    <h2 className="section-heading" style={{ margin: 0 }}>
                      <span className="mono">{detail.case_id}</span> (rev {detail.revision}) —{" "}
                      {detail.site_label}
                    </h2>
                    <p className="field-hint" style={{ margin: 0 }}>
                      Model: <span className="mono">{detail.model_id ?? detail.algorithm_version}</span>{" "}
                      · Uncalibrated baseline · CRS:{" "}
                      <span className="mono">{detail.measurement_crs ?? "unknown"}</span>
                    </p>
                  </div>
                  <div className="badge-row">
                    <OriginBadge origin={detail.origin} />
                    <BoundaryBadge status={detail.boundary.status} synthetic={detail.boundary.synthetic} />
                    <StatusPill tone="info">{detail.review_state}</StatusPill>
                  </div>
                </div>

                <div className="metric-strip">
                  <div className="metric-box">
                    <div className="metric-box__label">Measured Area</div>
                    <div className="metric-box__val">{formatNum(detail.changed_area_ha, 4)} ha</div>
                  </div>
                  <div className="metric-box">
                    <div className="metric-box__label">Valid Coverage</div>
                    <div className="metric-box__val">{formatPct(detail.valid_coverage_fraction)}</div>
                  </div>
                  <div className="metric-box">
                    <div className="metric-box__label">Review Priority</div>
                    <div className="metric-box__val">{detail.priority.level}</div>
                  </div>
                  <div className="metric-box">
                    <div className="metric-box__label">Persistence</div>
                    <div className="metric-box__val" style={{ fontSize: "0.86rem" }}>
                      {detail.persistence_status}
                    </div>
                  </div>
                </div>

                {detail.warnings.length > 0 && (
                  <div className="alert-box alert-box--warn">
                    {detail.warnings.map((w, i) => (
                      <div key={i}>{w}</div>
                    ))}
                  </div>
                )}
              </div>

              <div className="tabs-shell">
                <TabBar
                  label="Case detail sections"
                  tabs={CASE_TABS}
                  activeId={tab}
                  onChange={setTab}
                  panelIdPrefix="case"
                />

                {tab === "map" && (
                  <div role="tabpanel" aria-labelledby="case-tab-map" className="stack">
                    <TerraMap
                      title={`${detail.case_id} Georeferenced Layers`}
                      origin={detail.origin}
                      boundaryStatus={detail.boundary.status}
                      boundarySynthetic={detail.boundary.synthetic}
                      candidateGeoJson={detail.geometry}
                      overlayBoundsWgs84={metrics.overlay_bounds_wgs84}
                      artifacts={evidence?.artifacts ?? []}
                      role={role}
                      dateCaption={`${detail.before_window.start}..${detail.before_window.end} vs ${detail.after_window.start}..${detail.after_window.end}`}
                      resolutionLabel={`${detail.effective_grid_resolution_m} m grid (B11/B12 native 20 m, B02–B08 native 10 m)`}
                    />
                    <BeforeAfterSwipe
                      artifacts={evidence?.artifacts ?? []}
                      beforeWindow={detail.before_window}
                      afterWindow={detail.after_window}
                      role={role}
                      origin={detail.origin}
                    />
                    <div className="card metric-strip">
                      <div className="metric-box">
                        <div className="metric-box__label">ΔNDVI</div>
                        <div className="metric-box__val mono">{formatNum(metrics.mean_delta_ndvi as number, 4)}</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-box__label">ΔNBR</div>
                        <div className="metric-box__val mono">{formatNum(metrics.mean_delta_nbr as number, 4)}</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-box__label">ΔBSI</div>
                        <div className="metric-box__val mono">{formatNum(metrics.mean_delta_bsi as number, 4)}</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-box__label">Geodesic Area</div>
                        <div className="metric-box__val mono">{formatNum(metrics.geodesic_area_ha as number, 4)} ha</div>
                      </div>
                    </div>
                  </div>
                )}

                {tab === "review" && (
                  <div role="tabpanel" aria-labelledby="case-tab-review" className="split-grid">
                    <form className="card stack" onSubmit={(e) => void handleReviewSubmit(e)}>
                      <h3 className="sub-heading" style={{ margin: 0 }}>
                        Record Human Review (Expected Rev: {detail.revision})
                      </h3>
                      <p className="field-hint" style={{ margin: 0 }}>
                        <span className="mono">reviewed_disturbance</span> confirms observed physical
                        change only — never illegality.
                      </p>
                      <div className="field">
                        <label htmlFor="review-target-state">Target state</label>
                        <select
                          id="review-target-state"
                          value={targetState}
                          onChange={(e) => setTargetState(e.target.value as ReviewState)}
                        >
                          <option value="under_review">under_review</option>
                          <option value="needs_more_evidence">needs_more_evidence</option>
                          <option value="reviewed_disturbance">reviewed_disturbance</option>
                          <option value="referred">referred</option>
                          <option value="dismissed">dismissed (marks dependent plans stale)</option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="review-reason">Rationale *</label>
                        <textarea
                          id="review-reason"
                          required
                          minLength={3}
                          value={reviewReason}
                          onChange={(e) => setReviewReason(e.target.value)}
                        />
                      </div>
                      <div className="field">
                        <label htmlFor="review-missing">Missing evidence (comma-separated)</label>
                        <input
                          id="review-missing"
                          type="text"
                          value={missingInput}
                          onChange={(e) => setMissingInput(e.target.value)}
                        />
                      </div>
                      <button type="submit" className="btn" disabled={!canReview}>
                        Submit Review Decision
                      </button>
                      {!canReview && (
                        <span className="field-hint">Role {role} cannot submit review decisions.</span>
                      )}

                      <h4 className="sub-heading" style={{ margin: "0.75rem 0 0" }}>
                        Review History ({reviews.length})
                      </h4>
                      {reviews.length === 0 ? (
                        <p className="empty-state" style={{ margin: 0 }}>No reviews yet.</p>
                      ) : (
                        <ol className="timeline-list">
                          {reviews.map((r) => (
                            <li key={r.review_id} className="timeline-item">
                              <strong>{r.previous_state} → {r.new_state}</strong>{" "}
                              <span className="field-hint">({r.actor_role}, rev {r.case_revision})</span>
                              <div>{r.reason}</div>
                            </li>
                          ))}
                        </ol>
                      )}
                    </form>

                    <form className="card stack" onSubmit={(e) => void handleAddObs(e)}>
                      <h3 className="sub-heading" style={{ margin: 0 }}>
                        Authorized Field Observation (Consented)
                      </h3>
                      <div className="field">
                        <label htmlFor="obs-type">Observation type</label>
                        <select id="obs-type" value={obsType} onChange={(e) => setObsType(e.target.value)}>
                          <option value="site_condition">site_condition</option>
                          <option value="field_survey">field_survey</option>
                          <option value="reference_ecosystem">reference_ecosystem</option>
                          <option value="land_access_permission">land_access_permission</option>
                          <option value="safety_clearance">safety_clearance</option>
                          <option value="stakeholder_consultation">stakeholder_consultation</option>
                          <option value="lab_chemistry">lab_chemistry</option>
                          <option value="engineering_review">engineering_review</option>
                        </select>
                      </div>
                      <div className="form-grid">
                        <div className="field">
                          <label htmlFor="obs-scope">Access scope</label>
                          <select
                            id="obs-scope"
                            value={obsScope}
                            onChange={(e) =>
                              setObsScope(
                                e.target.value as "restricted_team" | "internal_review" | "public_demo",
                              )
                            }
                          >
                            <option value="internal_review">internal_review</option>
                            <option value="restricted_team">restricted_team</option>
                            <option value="public_demo">public_demo</option>
                          </select>
                        </div>
                        <div className="field">
                          <label htmlFor="obs-method">Method *</label>
                          <input
                            id="obs-method"
                            type="text"
                            required
                            value={obsMethod}
                            onChange={(e) => setObsMethod(e.target.value)}
                          />
                        </div>
                      </div>
                      <div className="form-grid">
                        <div className="field">
                          <label htmlFor="obs-lat">Latitude (optional pair)</label>
                          <input id="obs-lat" type="number" step="any" min="-90" max="90" value={obsLat} onChange={(e) => setObsLat(e.target.value)} />
                        </div>
                        <div className="field">
                          <label htmlFor="obs-lon">Longitude (optional pair)</label>
                          <input id="obs-lon" type="number" step="any" min="-180" max="180" value={obsLon} onChange={(e) => setObsLon(e.target.value)} />
                        </div>
                      </div>
                      <div className="field">
                        <label htmlFor="obs-notes">Notes (treated as inert data)</label>
                        <textarea id="obs-notes" value={obsNotes} onChange={(e) => setObsNotes(e.target.value)} />
                      </div>
                      <label className="field-inline">
                        <input type="checkbox" checked={obsConsent} onChange={(e) => setObsConsent(e.target.checked)} />
                        Informed consent &amp; site authorization confirmed (no household PII)
                      </label>
                      <button type="submit" className="btn" disabled={!canAddObs}>
                        Record Field Observation
                      </button>
                      {!canAddObs && (
                        <span className="field-hint">Switch role to Field Team, Ecology Specialist, or Admin.</span>
                      )}

                      <h4 className="sub-heading" style={{ margin: "0.75rem 0 0" }}>
                        Attached Observations ({observations.length})
                      </h4>
                      {observations.length === 0 ? (
                        <p className="empty-state" style={{ margin: 0 }}>No observations attached yet.</p>
                      ) : (
                        <ul className="timeline-list">
                          {observations.map((o) => (
                            <li key={o.observation_id} className="timeline-item">
                              <strong>{o.observation_type}</strong>{" "}
                              <StatusPill tone="neutral">{o.verification_status}</StatusPill>
                              <div className="field-hint">{o.method} · scope: {o.access_scope}</div>
                              {o.notes && <div>{o.notes}</div>}
                            </li>
                          ))}
                        </ul>
                      )}
                    </form>
                  </div>
                )}

                {tab === "evidence" && (
                  <div role="tabpanel" aria-labelledby="case-tab-evidence">
                    <EvidencePanel
                      caseId={detail.case_id}
                      evidence={evidence}
                      audit={audit}
                      role={role}
                      onReload={() => loadDetail(detail.case_id)}
                      onNotify={onNotify}
                      onError={onError}
                    />
                  </div>
                )}

                {tab === "impact" && (
                  <div role="tabpanel" aria-labelledby="case-tab-impact">
                    <RecommendationsPanel
                      caseDetail={detail}
                      context={context}
                      recSets={recSets}
                      role={role}
                      onReload={() => loadDetail(detail.case_id)}
                      onCreatePlan={(rs) => onOpenRecoveryPlanBuilder(detail.case_id, rs)}
                      onNotify={onNotify}
                      onError={onError}
                    />
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
