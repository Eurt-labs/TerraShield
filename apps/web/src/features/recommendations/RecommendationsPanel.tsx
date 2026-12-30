import { type FormEvent, useState } from "react";
import { terrashieldApi } from "../../api/client";
import type {
  CaseContextResponse,
  CaseDetail,
  RecommendationItem,
  RecommendationSet,
  ScenarioCompareResult,
  UserRole,
} from "../../api/types";
import {
  OriginBadge,
  ResponsiveTable,
  StatusPill,
  formatNum,
} from "../../components/StatusPrimitives";

function availabilityTone(status: string): "ok" | "warn" | "neutral" | "synthetic" {
  if (status === "known") return "ok";
  if (status === "synthetic") return "synthetic";
  if (status === "stale") return "warn";
  return "neutral";
}

export function RecommendationsPanel({
  caseDetail,
  context,
  recSets,
  role,
  onReload,
  onCreatePlan,
  onNotify,
  onError,
}: {
  caseDetail: CaseDetail;
  context: CaseContextResponse | null;
  recSets: RecommendationSet[];
  role: UserRole;
  onReload: () => Promise<void>;
  onCreatePlan: (recSet: RecommendationSet) => void;
  onNotify: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [includeHypothetical, setIncludeHypothetical] = useState(true);
  const [strictAccess, setStrictAccess] = useState(false);
  const [generating, setGenerating] = useState(false);

  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [reviewReason, setReviewReason] = useState("");
  const [reviewDecision, setReviewDecision] = useState<"approve" | "reject" | "request_data">(
    "request_data",
  );

  // What-if scenario weights
  const [ecoBenefitW, setEcoBenefitW] = useState(0.7);
  const [ecoFeasW, setEcoFeasW] = useState(0.15);
  const [ecoAlignW, setEcoAlignW] = useState(0.15);
  const [feasBenefitW, setFeasBenefitW] = useState(0.15);
  const [feasFeasW, setFeasFeasW] = useState(0.7);
  const [feasAlignW, setFeasAlignW] = useState(0.15);
  const [comparing, setComparing] = useState(false);
  const [compareResult, setCompareResult] = useState<ScenarioCompareResult | null>(null);

  const activeSet = recSets[0] ?? null;
  const canGenerate = ["analyst", "ecology_specialist", "admin"].includes(role);
  const canApprove = ["ecology_specialist", "admin"].includes(role);

  async function handleGenerate() {
    setGenerating(true);
    try {
      const rs = await terrashieldApi.generateRecommendations(
        caseDetail.case_id,
        {
          expected_case_revision: caseDetail.revision,
          include_hypothetical_scores: includeHypothetical,
          strict_access_gate: strictAccess,
          jurisdiction: "india",
        },
        role,
      );
      onNotify(
        `Generated ${rs.recommendations.length} recommendation(s) under ${rs.rule_version} (${rs.decision_status}).`,
      );
      setCompareResult(null);
      await onReload();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to generate recommendations.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleReviewItem(e: FormEvent, item: RecommendationItem) {
    e.preventDefault();
    if (reviewReason.trim().length < 3) {
      onError("Provide a specialist rationale (at least 3 characters).");
      return;
    }
    try {
      await terrashieldApi.reviewRecommendation(
        item.action_id,
        {
          expected_revision: item.revision,
          decision: reviewDecision,
          reason: reviewReason.trim(),
        },
        role,
      );
      setReviewingId(null);
      setReviewReason("");
      onNotify(`Updated ${item.action_id} (${reviewDecision}).`);
      await onReload();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Recommendation review failed.");
    }
  }

  async function handleCompare(e: FormEvent) {
    e.preventDefault();
    if (!activeSet) return;
    const sum1 = ecoBenefitW + ecoFeasW + ecoAlignW;
    const sum2 = feasBenefitW + feasFeasW + feasAlignW;
    if (Math.abs(sum1 - 1.0) > 1e-3 || Math.abs(sum2 - 1.0) > 1e-3) {
      onError(
        `Each weight scenario must sum to 1.0 (got ${sum1.toFixed(2)} and ${sum2.toFixed(2)}).`,
      );
      return;
    }
    setComparing(true);
    try {
      const res = await terrashieldApi.compareRecommendations(
        caseDetail.case_id,
        {
          rec_set_id: activeSet.rec_set_id,
          scenarios: {
            ecology_first: {
              ecological_benefit: ecoBenefitW,
              practical_feasibility: ecoFeasW,
              local_alignment: ecoAlignW,
            },
            feasibility_first: {
              ecological_benefit: feasBenefitW,
              practical_feasibility: feasFeasW,
              local_alignment: feasAlignW,
            },
          },
        },
        role,
      );
      setCompareResult(res);
      onNotify(
        res.rank_reversal_detected
          ? "What-if complete: rank reversal detected across weight profiles."
          : "What-if complete: top-ranked option remained consistent.",
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "MCDA comparison failed.");
    } finally {
      setComparing(false);
    }
  }

  return (
    <div className="stack">
      {/* Impact Assessment Features */}
      <div className="card stack">
        <div className="map-toolbar">
          <div>
            <h3 className="sub-heading" style={{ margin: 0 }}>
              Environmental Receptor &amp; Impact Screening
            </h3>
            <p className="field-hint" style={{ margin: 0 }}>
              Optical proxies are NOT biodiversity, soil chemistry, or water toxicity measurements.
            </p>
          </div>
          {context?.impact_summary && (
            <div className="badge-row">
              {Object.entries(context.impact_summary).map(([k, v]) => (
                <StatusPill key={k} tone={availabilityTone(k)}>
                  {k}: {v}
                </StatusPill>
              ))}
            </div>
          )}
        </div>

        {context?.features && context.features.length > 0 ? (
          <div className="split-grid">
            {context.features.map((feat) => (
              <div key={feat.feature_id} className="metric-box stack" style={{ gap: "0.3rem" }}>
                <div className="map-toolbar" style={{ gap: "0.35rem" }}>
                  <span className="metric-box__label">{feat.receptor.replace(/_/g, " ")}</span>
                  <StatusPill tone={availabilityTone(feat.status)}>{feat.status}</StatusPill>
                </div>
                <strong>{feat.name}</strong>
                <div className="mono">
                  {feat.value === null || feat.value === undefined
                    ? "unknown"
                    : `${String(feat.value)}${feat.unit ? ` ${feat.unit}` : ""}`}
                </div>
                <span className="field-hint">{feat.interpretation_limit}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="empty-state" style={{ margin: 0 }}>No impact context loaded.</p>
        )}

        {context?.receptor_overlays && context.receptor_overlays.length > 0 && (
          <ResponsiveTable caption="Geospatial receptor overlays (projected distance in metres)">
            <thead>
              <tr>
                <th scope="col">Layer</th>
                <th scope="col">Type</th>
                <th scope="col">Distance (m)</th>
                <th scope="col">Overlap (ha)</th>
                <th scope="col">Synthetic?</th>
                <th scope="col">Redistribution</th>
              </tr>
            </thead>
            <tbody>
              {context.receptor_overlays.map((ov, i) => (
                <tr key={`${ov.layer_id}-${i}`}>
                  <th scope="row" className="mono">{ov.layer_id}</th>
                  <td>{ov.category ?? ov.layer_type ?? "context"}</td>
                  <td>{formatNum(ov.distance_m ?? ov.min_distance_m, 1)}</td>
                  <td>{formatNum(ov.overlap_area_ha, 3)}</td>
                  <td>{ov.synthetic ? "Yes (synthetic_demo)" : "No"}</td>
                  <td>{ov.redistribution_allowed ? "Permitted" : "Restricted / check license"}</td>
                </tr>
              ))}
            </tbody>
          </ResponsiveTable>
        )}
      </div>

      {/* What Must Be Checked Next */}
      {context?.what_to_check_next && context.what_to_check_next.length > 0 && (
        <div className="card stack">
          <h3 className="sub-heading" style={{ margin: 0 }}>
            What Must Be Checked Next ({context.what_to_check_next.length})
          </h3>
          <ul className="timeline-list">
            {context.what_to_check_next.map((c, idx) => (
              <li key={idx} className="timeline-item">
                <div className="badge-row">
                  <StatusPill tone={c.priority === "high" ? "warn" : "neutral"}>
                    {c.priority}
                  </StatusPill>
                  <strong>{c.item}</strong>
                </div>
                <div className="field-hint">
                  Role: {c.responsible_role} · {c.reason}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Generate Recommendations Controls */}
      <div className="card stack">
        <div className="map-toolbar">
          <div>
            <h3 className="sub-heading" style={{ margin: 0 }}>
              Source-Backed Recommendations (Deterministic Rules + Optional RAG)
            </h3>
            <p className="field-hint" style={{ margin: 0 }}>
              Hard eligibility gates execute BEFORE ranking or optional LLM explanations.
              LLM explanations are disabled by default (<span className="mono">LLM_PROVIDER=disabled</span>).
            </p>
          </div>
          {activeSet && canGenerate && (
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => onCreatePlan(activeSet)}
            >
              Draft Recovery Plan from Set →
            </button>
          )}
        </div>

        <div className="inline-actions">
          <label className="field-inline">
            <input
              type="checkbox"
              checked={includeHypothetical}
              onChange={(e) => setIncludeHypothetical(e.target.checked)}
            />
            Include illustrative hypothetical MCDA scores (<span className="mono">synthetic_demo</span>)
          </label>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={strictAccess}
              onChange={(e) => setStrictAccess(e.target.checked)}
            />
            Enforce strict access/safety gate on drafts
          </label>
          <button
            type="button"
            className="btn"
            disabled={generating || !canGenerate}
            onClick={() => void handleGenerate()}
          >
            {generating ? "Generating…" : "Generate Recommendations"}
          </button>
        </div>
        {!canGenerate && (
          <p className="field-hint" style={{ margin: 0 }}>
            Switch demo role to Analyst, Ecology Specialist, or Admin to generate recommendations.
          </p>
        )}
      </div>

      {/* Active Recommendation Set */}
      {activeSet && (
        <div className="stack">
          <div className="card stack">
            <div className="map-toolbar">
              <div>
                <h3 className="sub-heading" style={{ margin: 0 }}>
                  Set <span className="mono">{activeSet.rec_set_id}</span> · Rule version{" "}
                  <span className="mono">{activeSet.rule_version}</span>
                </h3>
                <p className="field-hint" style={{ margin: 0 }}>
                  Mode: <span className="mono">{activeSet.mode}</span> · RAG:{" "}
                  {activeSet.rag_metadata?.used
                    ? `used (${activeSet.rag_metadata.provider})`
                    : "disabled / deterministic fallback"}
                </p>
              </div>
              <div className="badge-row">
                <OriginBadge origin={activeSet.data_origin} />
                <StatusPill
                  tone={
                    activeSet.decision_status === "draft"
                      ? "info"
                      : activeSet.decision_status === "needs_verification"
                        ? "warn"
                        : "blocked"
                  }
                >
                  {activeSet.decision_status}
                </StatusPill>
              </div>
            </div>

            {activeSet.warnings.length > 0 && (
              <div className="alert-box alert-box--warn">
                {activeSet.warnings.map((w, i) => (
                  <div key={i}>{w}</div>
                ))}
              </div>
            )}

            <h4 className="sub-heading" style={{ margin: 0 }}>
              Hard Eligibility Gate Trace ({activeSet.gate_trace.length} gates)
            </h4>
            <ResponsiveTable caption="Deterministic hard eligibility gates evaluated prior to ranking">
              <thead>
                <tr>
                  <th scope="col">Gate</th>
                  <th scope="col">Status</th>
                  <th scope="col">Reason</th>
                </tr>
              </thead>
              <tbody>
                {activeSet.gate_trace.map((g) => (
                  <tr key={g.gate}>
                    <th scope="row" className="mono">{g.gate}</th>
                    <td>
                      <StatusPill tone={g.passed ? "ok" : "blocked"} symbol={g.passed ? "✓" : "✕"}>
                        {g.passed ? "Pass" : "Blocked / Missing"}
                      </StatusPill>
                    </td>
                    <td>{g.reason}</td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>

            {activeSet.knowledge_warnings.length > 0 && (
              <details>
                <summary className="field-hint" style={{ cursor: "pointer", fontWeight: 600 }}>
                  Source Applicability &amp; Verification Notices ({activeSet.knowledge_warnings.length})
                </summary>
                <ul className="field-hint">
                  {activeSet.knowledge_warnings.map((kw, i) => (
                    <li key={i}>{kw}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>

          {/* Option Cards */}
          <div className="split-grid">
            {activeSet.recommendations.map((item) => (
              <article key={item.action_id} className="card stack">
                <div className="map-toolbar">
                  <div className="badge-row">
                    <StatusPill
                      tone={
                        item.status === "approved"
                          ? "ok"
                          : item.status === "rejected"
                            ? "error"
                            : item.status === "needs_verification"
                              ? "blocked"
                              : "info"
                      }
                    >
                      {item.status}
                    </StatusPill>
                    <span className="mono">{item.rule_id}</span>
                  </div>
                  {item.option_score && (
                    <StatusPill tone={item.option_score.score_out_of_5 !== null ? "synthetic" : "neutral"}>
                      {item.option_score.score_out_of_5 !== null
                        ? `${item.option_score.score_out_of_5.toFixed(2)} / 5${
                            item.option_score.is_tied ? " (tied)" : ""
                          }`
                        : "Score blocked / missing"}
                    </StatusPill>
                  )}
                </div>

                <h4 className="sub-heading" style={{ margin: 0 }}>{item.title}</h4>
                <p style={{ margin: 0, fontSize: "0.9rem" }}>{item.rationale}</p>

                <div className="field-hint">
                  <strong>Role:</strong> {item.responsible_role} ·{" "}
                  <strong>Uncertainty:</strong> {item.uncertainty.level} (
                  {item.uncertainty.reasons.join("; ")})
                </div>
                <div className="field-hint">
                  <strong>Sources:</strong>{" "}
                  {item.source_refs.map((s) => `${s.source_id} (${s.version})`).join(", ")}
                </div>
                {item.prerequisites.length > 0 && (
                  <div className="field-hint">
                    <strong>Prerequisites:</strong> {item.prerequisites.join("; ")}
                  </div>
                )}
                {item.contraindications.length > 0 && (
                  <div className="field-hint" style={{ color: "#6a281d" }}>
                    <strong>Safety / limits:</strong> {item.contraindications.join("; ")}
                  </div>
                )}
                {item.specialist_note && (
                  <div className="alert-box">
                    <strong>Specialist note:</strong> {item.specialist_note}
                  </div>
                )}

                {canApprove && reviewingId !== item.action_id && (
                  <div>
                    <button
                      type="button"
                      className="btn btn--secondary btn--sm"
                      onClick={() => {
                        setReviewingId(item.action_id);
                        setReviewDecision("request_data");
                        setReviewReason("");
                      }}
                    >
                      Specialist Review (Rev {item.revision})
                    </button>
                  </div>
                )}

                {canApprove && reviewingId === item.action_id && (
                  <form className="stack" onSubmit={(e) => void handleReviewItem(e, item)}>
                    <div className="field">
                      <label htmlFor={`rec-dec-${item.action_id}`}>Decision</label>
                      <select
                        id={`rec-dec-${item.action_id}`}
                        value={reviewDecision}
                        onChange={(e) =>
                          setReviewDecision(
                            e.target.value as "approve" | "reject" | "request_data",
                          )
                        }
                      >
                        <option value="request_data">Request more data</option>
                        <option value="approve">Approve (blocked if prerequisites missing)</option>
                        <option value="reject">Reject</option>
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor={`rec-reason-${item.action_id}`}>Rationale</label>
                      <input
                        id={`rec-reason-${item.action_id}`}
                        type="text"
                        required
                        minLength={3}
                        value={reviewReason}
                        onChange={(e) => setReviewReason(e.target.value)}
                      />
                    </div>
                    <div className="inline-actions">
                      <button type="submit" className="btn btn--sm">Save Review</button>
                      <button
                        type="button"
                        className="btn btn--secondary btn--sm"
                        onClick={() => setReviewingId(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                )}
              </article>
            ))}
          </div>

          {/* What-if MCDA Comparison */}
          <form className="card stack" onSubmit={(e) => void handleCompare(e)}>
            <h3 className="sub-heading" style={{ margin: 0 }}>
              Multi-Criteria What-If Option Comparison
            </h3>
            <p className="field-hint" style={{ margin: 0 }}>
              Test alternative expert weight profiles (each scenario must sum to 1.0). Hard-gate
              blocked options never receive a numeric score. Illustrative scores are labeled{" "}
              <span className="mono">synthetic_demo</span>.
            </p>
            <div className="split-grid">
              <fieldset className="fieldset-box">
                <legend>Scenario A: Ecology-first (sum {(ecoBenefitW + ecoFeasW + ecoAlignW).toFixed(2)})</legend>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="w-eb">Ecological benefit</label>
                    <input id="w-eb" type="number" step="0.05" min="0" max="1" value={ecoBenefitW} onChange={(e) => setEcoBenefitW(Number(e.target.value))} />
                  </div>
                  <div className="field">
                    <label htmlFor="w-ef">Feasibility</label>
                    <input id="w-ef" type="number" step="0.05" min="0" max="1" value={ecoFeasW} onChange={(e) => setEcoFeasW(Number(e.target.value))} />
                  </div>
                  <div className="field">
                    <label htmlFor="w-ea">Local alignment</label>
                    <input id="w-ea" type="number" step="0.05" min="0" max="1" value={ecoAlignW} onChange={(e) => setEcoAlignW(Number(e.target.value))} />
                  </div>
                </div>
              </fieldset>
              <fieldset className="fieldset-box">
                <legend>Scenario B: Feasibility-first (sum {(feasBenefitW + feasFeasW + feasAlignW).toFixed(2)})</legend>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="w-fb">Ecological benefit</label>
                    <input id="w-fb" type="number" step="0.05" min="0" max="1" value={feasBenefitW} onChange={(e) => setFeasBenefitW(Number(e.target.value))} />
                  </div>
                  <div className="field">
                    <label htmlFor="w-ff">Feasibility</label>
                    <input id="w-ff" type="number" step="0.05" min="0" max="1" value={feasFeasW} onChange={(e) => setFeasFeasW(Number(e.target.value))} />
                  </div>
                  <div className="field">
                    <label htmlFor="w-fa">Local alignment</label>
                    <input id="w-fa" type="number" step="0.05" min="0" max="1" value={feasAlignW} onChange={(e) => setFeasAlignW(Number(e.target.value))} />
                  </div>
                </div>
              </fieldset>
            </div>
            <div>
              <button type="submit" className="btn btn--secondary" disabled={comparing}>
                {comparing ? "Comparing…" : "Compare Weight Scenarios"}
              </button>
            </div>

            {compareResult && (
              <div className="stack">
                <div className="badge-row">
                  <StatusPill tone={compareResult.rank_reversal_detected ? "warn" : "info"}>
                    {compareResult.rank_reversal_detected
                      ? "△ Rank reversal detected across scenarios"
                      : "Same top option across scenarios"}
                  </StatusPill>
                  <span className="field-hint">{compareResult.note}</span>
                </div>
                {Object.entries(compareResult.scenarios).map(([scName, rows]) => (
                  <ResponsiveTable key={scName} caption={`Scenario: ${scName}`}>
                    <thead>
                      <tr>
                        <th scope="col">Rank</th>
                        <th scope="col">Rule</th>
                        <th scope="col">Option</th>
                        <th scope="col">Gate</th>
                        <th scope="col">Score / 5</th>
                        <th scope="col">Provenance</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={`${scName}-${r.action_id}`}>
                          <th scope="row">
                            {r.option_score.rank_position ?? "—"}
                            {r.option_score.is_tied ? " (tied)" : ""}
                          </th>
                          <td className="mono">{r.rule_id}</td>
                          <td>{r.title}</td>
                          <td>{r.gate_passed ? "Pass" : "Blocked"}</td>
                          <td className="mono">
                            {r.option_score.score_out_of_5 !== null
                              ? r.option_score.score_out_of_5.toFixed(2)
                              : "blocked/null"}
                          </td>
                          <td>{r.option_score.criteria_provenance ?? r.option_score.data_origin}</td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                ))}
              </div>
            )}
          </form>
        </div>
      )}
    </div>
  );
}
