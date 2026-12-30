import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { terrashieldApi } from "../../api/client";
import type {
  ActionTask,
  CaseSummary,
  DataOrigin,
  MonitoringPlanStatus,
  PlanMonitoringResponse,
  RecommendationSet,
  RecoveryPlan,
  TaskStatus,
  UserRole,
} from "../../api/types";
import {
  OriginBadge,
  ResponsiveTable,
  StatusPill,
  TabBar,
  formatNum,
} from "../../components/StatusPrimitives";

const PLAN_TABS = [
  { id: "tasks", label: "Action Tasks & Approval" },
  { id: "monitoring", label: "Monitoring & Prevention" },
];

export function RecoveryWorkspace({
  cases,
  plans,
  prefillCaseId,
  prefillRecSet,
  onClearPrefill,
  role,
  onRefresh,
  onNotify,
  onError,
}: {
  cases: CaseSummary[];
  plans: RecoveryPlan[];
  prefillCaseId: string | null;
  prefillRecSet: RecommendationSet | null;
  onClearPrefill: () => void;
  role: UserRole;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(plans[0]?.plan_id ?? null);
  const [tab, setTab] = useState("tasks");
  const [monitoring, setMonitoring] = useState<PlanMonitoringResponse | null>(null);

  // Plan builder state
  const [newCaseId, setNewCaseId] = useState(prefillCaseId ?? cases[0]?.case_id ?? "");
  const [newTitle, setNewTitle] = useState("Draft Recovery & Verification Plan");
  const [newObjectives, setNewObjectives] = useState(
    "Verify site condition, confirm ecological reference constraints, and track matched-season indicators.",
  );
  const [newReviewDate, setNewReviewDate] = useState("");
  const [selectedRecIds, setSelectedRecIds] = useState<string[]>([]);
  const [creatingPlan, setCreatingPlan] = useState(false);

  // Specialist plan approval gate
  const [planDecision, setPlanDecision] = useState<"approve" | "reject" | "request_changes">(
    "request_changes",
  );
  const [planReason, setPlanReason] = useState("");
  const [prereqsVerified, setPrereqsVerified] = useState(false);

  // Add task form
  const [taskTitle, setTaskTitle] = useState("");
  const [taskRole, setTaskRole] = useState("environmental specialist");
  const [taskDue, setTaskDue] = useState("");

  // Monitoring observation form
  const [obsIndId, setObsIndId] = useState("");
  const [obsDate, setObsDate] = useState("2027-11-15");
  const [obsVal, setObsVal] = useState("");
  const [obsUnit, setObsUnit] = useState("ndvi_unitless");
  const [obsMethod, setObsMethod] = useState("Sentinel-2 L2A matched-season median composite");
  const [obsCoverage, setObsCoverage] = useState("0.90");
  const [obsOrigin, setObsOrigin] = useState<DataOrigin>("synthetic_demo");
  const [obsNotes, setObsNotes] = useState("");

  // Specialist monitoring review
  const [monTarget, setMonTarget] = useState<MonitoringPlanStatus>("due_for_review");
  const [monReason, setMonReason] = useState("");
  const [criteriaVerified, setCriteriaVerified] = useState(false);

  const activePlan = plans.find((p) => p.plan_id === selectedPlanId) ?? plans[0] ?? null;

  useEffect(() => {
    if (prefillCaseId) setNewCaseId(prefillCaseId);
    if (prefillRecSet) {
      const eligible = prefillRecSet.recommendations
        .filter((r) => !["rejected", "not_eligible"].includes(r.status))
        .map((r) => r.action_id);
      setSelectedRecIds(eligible);
    }
  }, [prefillCaseId, prefillRecSet]);

  const loadMonitoring = useCallback(
    async (planId: string) => {
      try {
        const m = await terrashieldApi.getPlanMonitoring(planId, role);
        setMonitoring(m);
        if (m.indicators.length > 0) {
          const ndvi = m.indicators.find((i) => i.unit === "ndvi_unitless") ?? m.indicators[0];
          setObsIndId((prev) => (m.indicators.some((i) => i.indicator_id === prev) ? prev : ndvi.indicator_id));
        }
      } catch {
        setMonitoring(null);
      }
    },
    [role],
  );

  useEffect(() => {
    if (activePlan) void loadMonitoring(activePlan.plan_id);
    else setMonitoring(null);
  }, [activePlan, loadMonitoring]);

  const canDraft = ["analyst", "ecology_specialist", "land_manager", "admin"].includes(role);
  const canApprove = ["ecology_specialist", "admin"].includes(role);
  const canExecute = ["field_team", "land_manager", "admin"].includes(role);
  const canSubmitMon = ["analyst", "ecology_specialist", "field_team", "land_manager", "admin"].includes(role);

  const chartSeries = useMemo(() => {
    const ind = monitoring?.indicators.find((i) => i.indicator_id === obsIndId) ?? monitoring?.indicators[0];
    if (!ind) return { ind: null, points: [], hasSynthetic: false, suppressedCount: 0 };
    const pts: Array<{ date: string; value: number | null; comparability: string; origin: string }> = [];
    if (ind.baseline_value !== null) {
      pts.push({
        date: ind.baseline_date ?? "baseline",
        value: ind.baseline_value,
        comparability: "baseline",
        origin: monitoring?.data_origin ?? "unknown",
      });
    }
    let hasSynthetic = monitoring?.data_origin === "synthetic_demo";
    let suppressedCount = 0;
    for (const o of ind.observations) {
      if (o.data_origin === "synthetic_demo") hasSynthetic = true;
      const comparable = o.comparability === "comparable" || o.comparability === "synthetic_fixture";
      if (!comparable) suppressedCount += 1;
      // Do NOT plot a continuous line through non-comparable or insufficient-coverage points
      pts.push({
        date: o.observed_at.slice(0, 10),
        value: comparable ? o.value : null,
        comparability: o.comparability,
        origin: o.data_origin,
      });
    }
    return { ind, points: pts, hasSynthetic, suppressedCount };
  }, [monitoring, obsIndId]);

  async function handleCreatePlan(e: FormEvent) {
    e.preventDefault();
    if (!newCaseId) {
      onError("Select a case to link this draft plan to.");
      return;
    }
    setCreatingPlan(true);
    try {
      const created = await terrashieldApi.createPlan(
        newCaseId,
        {
          rec_set_id: prefillRecSet?.case_id === newCaseId ? prefillRecSet.rec_set_id : undefined,
          recommendation_ids:
            prefillRecSet?.case_id === newCaseId && selectedRecIds.length > 0
              ? selectedRecIds
              : undefined,
          title: newTitle.trim(),
          objectives: newObjectives.trim(),
          next_review_date: newReviewDate || null,
        },
        role,
      );
      setSelectedPlanId(created.plan_id);
      onClearPrefill();
      onNotify(`Created draft plan ${created.plan_id} (${created.tasks.length} task(s)).`);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to create draft plan.");
    } finally {
      setCreatingPlan(false);
    }
  }

  async function handleReviewPlan(e: FormEvent) {
    e.preventDefault();
    if (!activePlan) return;
    try {
      await terrashieldApi.reviewPlan(
        activePlan.plan_id,
        {
          expected_revision: activePlan.revision,
          decision: planDecision,
          reason: planReason.trim(),
          prerequisites_verified: prereqsVerified,
        },
        role,
      );
      setPlanReason("");
      setPrereqsVerified(false);
      onNotify(`Plan ${activePlan.plan_id} review recorded (${planDecision}).`);
      await onRefresh();
      await loadMonitoring(activePlan.plan_id);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Plan review rejected.");
    }
  }

  async function handleAddTask(e: FormEvent) {
    e.preventDefault();
    if (!activePlan || !taskTitle.trim()) return;
    try {
      await terrashieldApi.addPlanTask(
        activePlan.plan_id,
        {
          title: taskTitle.trim(),
          responsible_role: taskRole.trim(),
          due_date: taskDue || null,
        },
        role,
      );
      setTaskTitle("");
      onNotify(`Added draft task to ${activePlan.plan_id}.`);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to add task.");
    }
  }

  async function handleTaskTransition(task: ActionTask, targetStatus: TaskStatus) {
    try {
      await terrashieldApi.patchTask(
        task.task_id,
        {
          expected_revision: task.revision,
          target_status: targetStatus,
          reason: `Transitioned to ${targetStatus} via UI`,
        },
        role,
      );
      onNotify(`Task ${task.task_id} → ${targetStatus}.`);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Task transition failed.");
    }
  }

  async function handleAddMonObs(e: FormEvent) {
    e.preventDefault();
    if (!activePlan || !obsIndId) return;
    try {
      const res = await terrashieldApi.addMonitoringObservation(
        activePlan.plan_id,
        {
          indicator_id: obsIndId,
          observed_at: `${obsDate}T05:00:00Z`,
          value: obsVal.trim() ? Number(obsVal) : null,
          unit: obsUnit.trim(),
          method: obsMethod.trim(),
          valid_coverage_fraction: obsCoverage.trim() ? Number(obsCoverage) : null,
          data_origin: obsOrigin,
          notes: obsNotes.trim(),
        },
        role,
      );
      setObsNotes("");
      onNotify(
        `Observation saved (${res.observation.comparability})${
          res.recurrence_flagged ? " — RECURRENCE FLAGGED for reviewer!" : ""
        }${res.duplicate_alert_suppressed ? " (duplicate suppressed inside 30d window)" : ""}`,
      );
      await onRefresh();
      await loadMonitoring(activePlan.plan_id);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to record monitoring observation.");
    }
  }

  async function handleMonReview(e: FormEvent) {
    e.preventDefault();
    if (!activePlan) return;
    try {
      await terrashieldApi.reviewMonitoring(
        activePlan.plan_id,
        {
          target_status: monTarget,
          reason: monReason.trim(),
          criteria_verified: criteriaVerified,
        },
        role,
      );
      setMonReason("");
      setCriteriaVerified(false);
      onNotify(`Monitoring status updated → ${monTarget}.`);
      await onRefresh();
      await loadMonitoring(activePlan.plan_id);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Monitoring review failed.");
    }
  }

  const summary = monitoring?.monitoring_summary;

  return (
    <section className="stack">
      <div>
        <h1 className="page-title">Recovery Plans &amp; Adaptive Monitoring</h1>
        <p className="page-subtitle">
          Only draft plans are created automatically. Tasks linked to unverified recommendations
          start <strong>blocked</strong>, targets remain <strong>not set</strong> until approved,
          and monitoring plans <strong>never auto-close</strong> on greenness alone.
        </p>
      </div>

      {/* Create Draft Plan Form */}
      <form className="card stack" onSubmit={(e) => void handleCreatePlan(e)}>
        <div className="map-toolbar">
          <h2 className="section-heading" style={{ margin: 0 }}>
            Create Draft Recovery Plan
          </h2>
          {prefillRecSet && (
            <StatusPill tone="info">
              Linked set: {prefillRecSet.rec_set_id}
            </StatusPill>
          )}
        </div>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="plan-case-select">Linked Case</label>
            <select id="plan-case-select" value={newCaseId} onChange={(e) => setNewCaseId(e.target.value)}>
              <option value="">Select case…</option>
              {cases.map((c) => (
                <option key={c.case_id} value={c.case_id}>
                  {c.case_id} — {c.site_label} ({c.review_state})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="plan-title-input">Plan title *</label>
            <input id="plan-title-input" type="text" required minLength={3} value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="plan-review-dt">Next review date</label>
            <input id="plan-review-dt" type="date" value={newReviewDate} onChange={(e) => setNewReviewDate(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="plan-obj-input">Objectives *</label>
          <textarea id="plan-obj-input" required minLength={5} value={newObjectives} onChange={(e) => setNewObjectives(e.target.value)} />
        </div>
        {prefillRecSet && prefillRecSet.case_id === newCaseId && (
          <fieldset className="fieldset-box">
            <legend>Include recommendations from {prefillRecSet.rec_set_id}</legend>
            {prefillRecSet.recommendations.map((r) => (
              <label key={r.action_id} className="field-inline">
                <input
                  type="checkbox"
                  checked={selectedRecIds.includes(r.action_id)}
                  onChange={(e) =>
                    setSelectedRecIds((prev) =>
                      e.target.checked
                        ? [...prev, r.action_id]
                        : prev.filter((x) => x !== r.action_id),
                    )
                  }
                />
                <span>
                  <span className="mono">{r.rule_id}</span> — {r.title} ({r.status})
                </span>
              </label>
            ))}
          </fieldset>
        )}
        <div>
          <button type="submit" className="btn" disabled={creatingPlan || !canDraft || !newCaseId}>
            {creatingPlan ? "Creating…" : "Create Draft Plan"}
          </button>
        </div>
      </form>

      {/* Plans Selector & Active Plan */}
      <div className="cases-layout">
        <aside className="card stack" aria-label="Recovery plan list">
          <h2 className="section-heading" style={{ margin: 0 }}>
            Plans ({plans.length})
          </h2>
          {plans.length === 0 ? (
            <p className="empty-state" style={{ margin: 0 }}>No recovery plans yet.</p>
          ) : (
            <div className="stack" style={{ gap: "0.5rem" }}>
              {plans.map((p) => (
                <button
                  key={p.plan_id}
                  type="button"
                  className="case-list-item"
                  aria-current={p.plan_id === activePlan?.plan_id ? "true" : undefined}
                  onClick={() => setSelectedPlanId(p.plan_id)}
                >
                  <div className="map-toolbar">
                    <span className="mono" style={{ fontWeight: 700 }}>{p.plan_id}</span>
                    <StatusPill tone={p.status === "approved" ? "ok" : p.status === "stale" ? "blocked" : "neutral"}>
                      {p.status}
                    </StatusPill>
                  </div>
                  <div style={{ fontSize: "0.88rem", fontWeight: 600 }}>{p.title}</div>
                  <div className="badge-row">
                    <OriginBadge origin={p.data_origin} />
                    <span className="field-hint">mon: {p.monitoring_status}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </aside>

        <div className="stack">
          {!activePlan ? (
            <div className="card empty-state">Select or create a recovery plan to inspect tasks and monitoring.</div>
          ) : (
            <>
              <div className="card stack">
                <div className="map-toolbar">
                  <div>
                    <h2 className="section-heading" style={{ margin: 0 }}>
                      <span className="mono">{activePlan.plan_id}</span> (rev {activePlan.revision}) —{" "}
                      {activePlan.title}
                    </h2>
                    <p className="field-hint" style={{ margin: 0 }}>
                      Case <span className="mono">{activePlan.case_id}</span> (rev{" "}
                      {activePlan.case_revision}) · Author: {activePlan.author_role} · Approved by:{" "}
                      {activePlan.approved_by ?? "Not yet approved"}
                    </p>
                  </div>
                  <div className="badge-row">
                    <OriginBadge origin={activePlan.data_origin} />
                    <StatusPill tone={activePlan.status === "approved" ? "ok" : activePlan.status === "stale" ? "blocked" : "warn"}>
                      Plan: {activePlan.status}
                    </StatusPill>
                    <StatusPill tone={activePlan.monitoring_status === "due_for_review" || activePlan.monitoring_status === "reopened" ? "warn" : "info"}>
                      Mon: {activePlan.monitoring_status}
                    </StatusPill>
                  </div>
                </div>
                <p style={{ margin: 0 }}>{activePlan.objectives}</p>
                {activePlan.warnings.length > 0 && (
                  <div className="alert-box alert-box--warn">
                    {activePlan.warnings.map((w, i) => (
                      <div key={i}>{w}</div>
                    ))}
                  </div>
                )}
                {activePlan.rejected_alternatives.length > 0 && (
                  <div className="field-hint">
                    <strong>Rejected / excluded alternatives:</strong>{" "}
                    {activePlan.rejected_alternatives
                      .map((a) => `${a.title ?? a.action_id} (${a.status}: ${a.reason})`)
                      .join(" · ")}
                  </div>
                )}
              </div>

              <div className="tabs-shell">
                <TabBar
                  label="Recovery plan sections"
                  tabs={PLAN_TABS}
                  activeId={tab}
                  onChange={setTab}
                  panelIdPrefix="plan"
                />

                {tab === "tasks" && (
                  <div role="tabpanel" aria-labelledby="plan-tab-tasks" className="stack">
                    {/* Task Board */}
                    <div className="task-board">
                      {activePlan.tasks.map((t) => (
                        <article
                          key={t.task_id}
                          className={`task-card${
                            t.status === "blocked"
                              ? " task-card--blocked"
                              : t.status === "verified_complete"
                                ? " task-card--verified"
                                : ""
                          }`}
                        >
                          <div className="map-toolbar">
                            <span className="mono">{t.task_id}</span>
                            <StatusPill
                              tone={
                                t.status === "blocked"
                                  ? "blocked"
                                  : t.status === "verified_complete" || t.status === "approved"
                                    ? "ok"
                                    : "neutral"
                              }
                            >
                              {t.status}
                            </StatusPill>
                          </div>
                          <strong>{t.title}</strong>
                          <span className="field-hint">
                            Role: {t.responsible_role} · Owner: {t.owner_name ?? "unassigned"} · Due:{" "}
                            {t.due_date ?? "unset"}
                          </span>
                          <span className="field-hint">{t.verification_requirement}</span>
                          <div className="inline-actions">
                            {canApprove && t.status === "draft" && (
                              <button type="button" className="btn btn--sm" onClick={() => void handleTaskTransition(t, "approved")}>
                                Approve Task
                              </button>
                            )}
                            {canExecute && t.status === "approved" && (
                              <button type="button" className="btn btn--secondary btn--sm" onClick={() => void handleTaskTransition(t, "in_progress")}>
                                Start Work
                              </button>
                            )}
                            {canExecute && t.status === "in_progress" && (
                              <button type="button" className="btn btn--secondary btn--sm" onClick={() => void handleTaskTransition(t, "submitted_for_verification")}>
                                Submit Verification
                              </button>
                            )}
                            {canApprove && t.status === "submitted_for_verification" && (
                              <button type="button" className="btn btn--sm" onClick={() => void handleTaskTransition(t, "verified_complete")}>
                                Verify Complete
                              </button>
                            )}
                          </div>
                        </article>
                      ))}
                    </div>

                    <div className="split-grid">
                      {/* Specialist Plan Approval Gate */}
                      <form className="card stack" onSubmit={(e) => void handleReviewPlan(e)}>
                        <h3 className="sub-heading" style={{ margin: 0 }}>
                          Specialist Plan Approval Gate
                        </h3>
                        <div className="field">
                          <label htmlFor="plan-dec-sel">Decision</label>
                          <select
                            id="plan-dec-sel"
                            value={planDecision}
                            onChange={(e) =>
                              setPlanDecision(e.target.value as "approve" | "reject" | "request_changes")
                            }
                          >
                            <option value="request_changes">Request changes (mark blocked)</option>
                            <option value="approve">Approve plan (activates monitoring)</option>
                            <option value="reject">Reject plan</option>
                          </select>
                        </div>
                        <div className="field">
                          <label htmlFor="plan-rev-reason">Rationale *</label>
                          <input id="plan-rev-reason" type="text" required minLength={3} value={planReason} onChange={(e) => setPlanReason(e.target.value)} />
                        </div>
                        <label className="field-inline">
                          <input
                            type="checkbox"
                            checked={prereqsVerified}
                            onChange={(e) => setPrereqsVerified(e.target.checked)}
                          />
                          Required prerequisites, permissions &amp; safety checks verified
                        </label>
                        <button type="submit" className="btn" disabled={!canApprove}>
                          Submit Plan Review
                        </button>
                        {!canApprove && (
                          <span className="field-hint">Only Ecology Specialist or Admin can approve plans.</span>
                        )}
                      </form>

                      {/* Add Task */}
                      <form className="card stack" onSubmit={(e) => void handleAddTask(e)}>
                        <h3 className="sub-heading" style={{ margin: 0 }}>
                          Add Draft Task
                        </h3>
                        <div className="field">
                          <label htmlFor="new-task-title">Task title *</label>
                          <input id="new-task-title" type="text" required minLength={3} value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} />
                        </div>
                        <div className="form-grid">
                          <div className="field">
                            <label htmlFor="new-task-role">Responsible role</label>
                            <input id="new-task-role" type="text" required value={taskRole} onChange={(e) => setTaskRole(e.target.value)} />
                          </div>
                          <div className="field">
                            <label htmlFor="new-task-due">Due date</label>
                            <input id="new-task-due" type="date" value={taskDue} onChange={(e) => setTaskDue(e.target.value)} />
                          </div>
                        </div>
                        <button type="submit" className="btn btn--secondary" disabled={!canDraft}>
                          Add Draft Task
                        </button>
                      </form>
                    </div>
                  </div>
                )}

                {tab === "monitoring" && (
                  <div role="tabpanel" aria-labelledby="plan-tab-monitoring" className="stack">
                    {summary && (
                      <div className="card stack">
                        <div className="map-toolbar">
                          <h3 className="sub-heading" style={{ margin: 0 }}>
                            Monitoring Readiness Summary
                          </h3>
                          <div className="badge-row">
                            {summary.review_overdue && (
                              <StatusPill tone="error" symbol="!">Review Overdue</StatusPill>
                            )}
                            {summary.recurrence_indicator_ids.length > 0 && (
                              <StatusPill tone="warn" symbol="△">
                                Recurrence Flagged ({summary.recurrence_indicator_ids.length})
                              </StatusPill>
                            )}
                            <StatusPill tone="neutral">Auto-close: Disabled</StatusPill>
                          </div>
                        </div>
                        <div className="metric-strip">
                          <div className="metric-box">
                            <div className="metric-box__label">Indicators</div>
                            <div className="metric-box__val">{summary.indicator_count}</div>
                          </div>
                          <div className="metric-box">
                            <div className="metric-box__label">Pending Targets</div>
                            <div className="metric-box__val">{summary.indicators_pending_target}</div>
                          </div>
                          <div className="metric-box">
                            <div className="metric-box__label">Comparable Obs</div>
                            <div className="metric-box__val">{summary.comparable_observation_count}</div>
                          </div>
                          <div className="metric-box">
                            <div className="metric-box__label">Non-comparable</div>
                            <div className="metric-box__val">{summary.non_comparable_observation_count}</div>
                          </div>
                        </div>
                        <p className="field-hint" style={{ margin: 0 }}>{summary.closure_note}</p>
                      </div>
                    )}

                    {/* Indicator Table */}
                    {monitoring && (
                      <div className="card">
                        <ResponsiveTable caption="Baseline, specialist targets (null shown as not set), and latest observation">
                          <thead>
                            <tr>
                              <th scope="col">Indicator</th>
                              <th scope="col">Unit</th>
                              <th scope="col">Baseline</th>
                              <th scope="col">Target</th>
                              <th scope="col">Latest Obs</th>
                              <th scope="col">Status</th>
                            </tr>
                          </thead>
                          <tbody>
                            {monitoring.indicators.map((ind) => (
                              <tr key={ind.indicator_id}>
                                <th scope="row">{ind.name}</th>
                                <td className="mono">{ind.unit}</td>
                                <td className="mono">{formatNum(ind.baseline_value, 4)}</td>
                                <td>
                                  {ind.target_value === null ? (
                                    <span className="field-hint">not set</span>
                                  ) : (
                                    <span className="mono">{ind.target_value}</span>
                                  )}
                                </td>
                                <td className="mono">
                                  {ind.latest_observation
                                    ? `${formatNum(ind.latest_observation.value, 4)} (${ind.latest_observation.comparability})`
                                    : "no observations"}
                                </td>
                                <td>
                                  <StatusPill tone={ind.recurrence_flagged ? "warn" : "neutral"}>
                                    {ind.recurrence_flagged ? "recurrence_flagged" : ind.reviewer_status}
                                  </StatusPill>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </ResponsiveTable>
                      </div>
                    )}

                    {/* Recharts Timeline (Comparable / Labeled Synthetic Only) */}
                    {chartSeries.ind && (
                      <div className="card stack">
                        <div className="map-toolbar">
                          <div>
                            <h3 className="sub-heading" style={{ margin: 0 }}>
                              Time-Series Trend: {chartSeries.ind.name}
                            </h3>
                            <p className="field-hint" style={{ margin: 0 }}>
                              Lines never bridge non-comparable or low-coverage observations
                              {chartSeries.suppressedCount > 0
                                ? ` (${chartSeries.suppressedCount} suppressed gap(s))`
                                : ""}
                              .
                            </p>
                          </div>
                          {chartSeries.hasSynthetic && (
                            <OriginBadge origin="synthetic_demo" />
                          )}
                        </div>
                        <div className="chart-shell" role="img" aria-label={`Trend chart for ${chartSeries.ind.name}`}>
                          <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={chartSeries.points} margin={{ top: 10, right: 20, left: 4, bottom: 8 }}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#d5e1da" />
                              <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#35514c" }} />
                              <YAxis tick={{ fontSize: 11, fill: "#35514c" }} />
                              <Tooltip />
                              {chartSeries.ind.target_value !== null && (
                                <ReferenceLine
                                  y={chartSeries.ind.target_value}
                                  stroke="#0b806c"
                                  strokeDasharray="4 4"
                                  label={{ value: "Target", position: "insideTopRight", fill: "#076051", fontSize: 11 }}
                                />
                              )}
                              <Line
                                type="monotone"
                                dataKey="value"
                                stroke={chartSeries.hasSynthetic ? "#cd7a3b" : "#0b806c"}
                                strokeWidth={2.5}
                                connectNulls={false}
                                dot={{ r: 4 }}
                              />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    <div className="split-grid">
                      {/* Record Monitoring Observation */}
                      <form className="card stack" onSubmit={(e) => void handleAddMonObs(e)}>
                        <h3 className="sub-heading" style={{ margin: 0 }}>
                          Record Monitoring Observation
                        </h3>
                        <div className="field">
                          <label htmlFor="mon-ind-sel">Indicator</label>
                          <select id="mon-ind-sel" value={obsIndId} onChange={(e) => setObsIndId(e.target.value)}>
                            {(monitoring?.indicators ?? []).map((i) => (
                              <option key={i.indicator_id} value={i.indicator_id}>
                                {i.name} ({i.unit})
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="form-grid">
                          <div className="field">
                            <label htmlFor="mon-date">Observed date</label>
                            <input id="mon-date" type="date" required value={obsDate} onChange={(e) => setObsDate(e.target.value)} />
                          </div>
                          <div className="field">
                            <label htmlFor="mon-val">Measured value</label>
                            <input id="mon-val" type="number" step="any" value={obsVal} onChange={(e) => setObsVal(e.target.value)} />
                          </div>
                          <div className="field">
                            <label htmlFor="mon-cov">Valid coverage (0–1)</label>
                            <input id="mon-cov" type="number" step="0.01" min="0" max="1" value={obsCoverage} onChange={(e) => setObsCoverage(e.target.value)} />
                          </div>
                          <div className="field">
                            <label htmlFor="mon-origin">Data origin</label>
                            <select id="mon-origin" value={obsOrigin} onChange={(e) => setObsOrigin(e.target.value as DataOrigin)}>
                              <option value="synthetic_demo">synthetic_demo</option>
                              <option value="observed_public">observed_public</option>
                              <option value="observed_authorized">observed_authorized</option>
                            </select>
                          </div>
                        </div>
                        <div className="form-grid">
                          <div className="field">
                            <label htmlFor="mon-unit">Unit</label>
                            <input id="mon-unit" type="text" required value={obsUnit} onChange={(e) => setObsUnit(e.target.value)} />
                          </div>
                          <div className="field">
                            <label htmlFor="mon-method">Method</label>
                            <input id="mon-method" type="text" required value={obsMethod} onChange={(e) => setObsMethod(e.target.value)} />
                          </div>
                        </div>
                        <div className="field">
                          <label htmlFor="mon-notes">Notes</label>
                          <input id="mon-notes" type="text" value={obsNotes} onChange={(e) => setObsNotes(e.target.value)} />
                        </div>
                        <button type="submit" className="btn" disabled={!canSubmitMon || !obsIndId}>
                          Submit Observation
                        </button>
                      </form>

                      {/* Specialist Monitoring Review */}
                      <form className="card stack" onSubmit={(e) => void handleMonReview(e)}>
                        <h3 className="sub-heading" style={{ margin: 0 }}>
                          Specialist Monitoring Review
                        </h3>
                        <p className="field-hint" style={{ margin: 0 }}>
                          Reopening moves the linked case back to <span className="mono">under_review</span>.
                          Closing (<span className="mono">completed</span>) requires explicit criteria verification.
                        </p>
                        <div className="field">
                          <label htmlFor="mon-target-sel">Target status</label>
                          <select
                            id="mon-target-sel"
                            value={monTarget}
                            onChange={(e) => setMonTarget(e.target.value as MonitoringPlanStatus)}
                          >
                            <option value="active">active</option>
                            <option value="due_for_review">due_for_review</option>
                            <option value="adaptive_revision">adaptive_revision</option>
                            <option value="reopened">reopened</option>
                            <option value="completed">completed (criteria verified required)</option>
                          </select>
                        </div>
                        <div className="field">
                          <label htmlFor="mon-rev-reason">Rationale *</label>
                          <textarea id="mon-rev-reason" required minLength={3} value={monReason} onChange={(e) => setMonReason(e.target.value)} />
                        </div>
                        <label className="field-inline">
                          <input
                            type="checkbox"
                            checked={criteriaVerified}
                            onChange={(e) => setCriteriaVerified(e.target.checked)}
                          />
                          Agreed ecological &amp; governance criteria independently verified
                        </label>
                        <button type="submit" className="btn btn--secondary" disabled={!canApprove}>
                          Record Monitoring Decision
                        </button>
                      </form>
                    </div>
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
