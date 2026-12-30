import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RecommendationsPanel } from "../src/features/recommendations/RecommendationsPanel";
import { EvidencePanel } from "../src/features/cases/EvidencePanel";
import { RecoveryWorkspace } from "../src/features/recovery/RecoveryWorkspace";
import { BeforeAfterSwipe } from "../src/features/map/BeforeAfterSwipe";
import type {
  CaseContextResponse,
  CaseDetail,
  RecommendationSet,
  RecoveryPlan,
} from "../src/api/types";

const MOCK_CASE: CaseDetail = {
  case_id: "TS-TEST01",
  revision: 2,
  site_label: "Synthetic Forest Test",
  origin: "synthetic_demo",
  candidate_type: "forest_disturbance",
  before_window: { start: "2019-11-01", end: "2019-11-30" },
  after_window: { start: "2026-11-01", end: "2026-11-30" },
  changed_area_ha: 0.16,
  valid_coverage_fraction: 0.94,
  confidence: { value: null, type: "uncalibrated_spectral_baseline", calibrated: false, note: "n/a" },
  priority: { value: 0.5, level: "elevated_review", method: "weighted", disclaimer: "heuristic" },
  boundary: {
    status: "synthetic_demo",
    layer_id: "SYNTH-01",
    source_id: null,
    as_of: "2026-11-30",
    synthetic: true,
    overlap_area_ha: 0.12,
    overlap_fraction: 0.75,
    distance_to_boundary_m: 0,
    measurement_crs: "EPSG:32644",
    note: "Synthetic demo only.",
  },
  review_state: "reviewed_disturbance",
  recommendation_status: "draft",
  updated_at: "2026-12-30T00:00:00Z",
  warnings: ["Synthetic demo fixture."],
  analysis_job_id: "job-1",
  geometry: null,
  measurement_crs: "EPSG:32644",
  source_scene_ids: ["S1"],
  effective_grid_resolution_m: 20,
  native_band_resolution_m: { B02: 10, B11: 20 },
  algorithm_version: "baseline-v1",
  model_id: "spectral-baseline-screen",
  persistence_status: "persistent_disturbance",
  evidence_artifact_ids: ["ART-1"],
  context_summary: [],
  metrics_snapshot: {},
  created_at: "2026-12-30T00:00:00Z",
  notes: null,
};

const MOCK_CTX: CaseContextResponse = {
  case_id: "TS-TEST01",
  case_revision: 2,
  origin: "synthetic_demo",
  features: [
    {
      feature_id: "f1",
      receptor: "hydrology",
      name: "Proximity to watercourse",
      value: 140.4,
      unit: "m",
      method: "projected",
      source_ids: [],
      observed_date: "2026-11-30",
      status: "synthetic",
      uncertainty: "high",
      interpretation_limit: "Not water quality.",
    },
  ],
  impact_summary: { synthetic: 1, unknown: 2, known: 0, stale: 0, not_applicable: 0 },
  what_to_check_next: [
    {
      item: "Confirm local reference ecosystem",
      receptor: "vegetation_and_habitat",
      priority: "high",
      responsible_role: "environmental specialist",
      reason: "Missing field record",
    },
  ],
  receptor_overlays: [
    { layer_id: "SYNTH-STREAM-01", category: "watercourse", distance_m: 140.4, synthetic: true, redistribution_allowed: true },
  ],
  persistence: { status: "persistent_disturbance" },
};

const MOCK_REC_SET: RecommendationSet = {
  schema_version: "1.0",
  rec_set_id: "RECSET-1",
  case_id: "TS-TEST01",
  case_revision: 2,
  data_origin: "synthetic_demo",
  decision_status: "draft",
  rule_version: "rules-v1.1",
  mode: "rules_plus_bm25",
  gate_trace: [
    { gate: "review_state_gate", passed: true, reason: "Reviewed." },
    { gate: "reference_ecosystem_gate", passed: false, reason: "Missing." },
  ],
  missing_evidence: ["verified local reference ecosystem"],
  what_to_check_next: MOCK_CTX.what_to_check_next,
  impact_summary: MOCK_CTX.impact_summary,
  recommendations: [
    {
      action_id: "ACT-1",
      rule_id: "R-FOR-001",
      category: "restoration_option",
      title: "Assess ANR suitability",
      status: "needs_verification",
      rationale: "Check resilience.",
      evidence_ids: ["ART-1"],
      source_refs: [
        {
          source_id: "SER-2026",
          locator: "p1",
          version: "3rd-ed",
          title: "SER Standards (3rd ed)",
          verification_status: "metadata_only_pending_specialist_review",
        },
      ],
      prerequisites: ["reference ecosystem"],
      required_data: ["survey"],
      contraindications: ["no blind tree planting"],
      responsible_role: "environmental specialist",
      review_priority: "elevated_review",
      uncertainty: { level: "high", reasons: ["missing reference ecosystem"] },
      option_score: {
        config_version: "ranking-v1",
        score_out_of_5: null,
        weights: { ecological_benefit: 0.45, practical_feasibility: 0.3, local_alignment: 0.25 },
        criteria_values: { ecological_benefit: 4, practical_feasibility: 4, local_alignment: 4 },
        data_origin: "synthetic_demo",
        missing_criteria: [],
        note: "blocked",
      },
      monitoring_indicators: ["NDVI trend"],
      approval_required: true,
      approval_status: "blocked",
      revision: 1,
      specialist_note: null,
    },
  ],
  knowledge_warnings: ["SER-2026 metadata only"],
  rag_metadata: {
    enabled: false,
    provider: "disabled",
    model: "none",
    used: false,
    fallback_reason: null,
    used_source_ids: [],
    used_evidence_ids: [],
    retrieved_passage_count: 1,
    summary: null,
  },
  warnings: ["Synthetic demo."],
  generated_at: "2026-12-30T00:00:00Z",
};

const MOCK_PLAN: RecoveryPlan = {
  plan_id: "PLAN-1",
  revision: 1,
  case_id: "TS-TEST01",
  case_revision: 2,
  rec_set_id: "RECSET-1",
  recommendation_ids: ["ACT-1"],
  title: "Draft Recovery Plan",
  objectives: "Verify site constraints.",
  data_origin: "synthetic_demo",
  status: "draft",
  monitoring_status: "draft",
  author_id: "analyst-1",
  author_role: "analyst",
  approved_by: null,
  approval_timestamp: null,
  prerequisites: ["access"],
  unresolved_risks: ["missing reference ecosystem"],
  rejected_alternatives: [],
  next_review_date: "2027-01-30",
  tasks: [
    {
      task_id: "TASK-1",
      plan_id: "PLAN-1",
      plan_revision: 1,
      title: "Assess ANR suitability",
      category: "restoration_option",
      responsible_role: "environmental specialist",
      owner_name: null,
      due_date: "2027-02-10",
      review_date: "2027-01-30",
      status: "blocked",
      prerequisites: ["reference ecosystem"],
      prerequisites_satisfied: false,
      verification_requirement: "BLOCKED",
      evidence_refs: [],
      revision: 1,
      updated_at: "2026-12-30T00:00:00Z",
    },
  ],
  indicators: [],
  warnings: ["Draft plan only."],
  created_at: "2026-12-30T00:00:00Z",
  updated_at: "2026-12-30T00:00:00Z",
};

describe("TerraShield Key Feature Workflows", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    if (!URL.createObjectURL) {
      Object.defineProperty(URL, "createObjectURL", { value: vi.fn(() => "blob:mock"), writable: true });
    }
    if (!URL.revokeObjectURL) {
      Object.defineProperty(URL, "revokeObjectURL", { value: vi.fn(), writable: true });
    }
  });

  it("renders before/after swipe control with accessible slider", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(new Blob(["png"], { type: "image/png" }), { status: 200 })),
    );
    render(
      <BeforeAfterSwipe
        artifacts={[
          {
            artifact_id: "A1",
            kind: "before_rgb",
            case_id: "TS-1",
            job_id: "j1",
            filename: "b.png",
            mime_type: "image/png",
            bytes_size: 10,
            sha256: "abc",
            crs: "EPSG:4326",
            resolution_m: 20,
            data_origin: "derived",
            source_refs: [],
            license: null,
            generated_at: "2026-12-30T00:00:00Z",
            download_url: "/api/v1/artifacts/A1/download",
          },
          {
            artifact_id: "A2",
            kind: "after_rgb",
            case_id: "TS-1",
            job_id: "j1",
            filename: "a.png",
            mime_type: "image/png",
            bytes_size: 10,
            sha256: "def",
            crs: "EPSG:4326",
            resolution_m: 20,
            data_origin: "derived",
            source_refs: [],
            license: null,
            generated_at: "2026-12-30T00:00:00Z",
            download_url: "/api/v1/artifacts/A2/download",
          },
        ]}
        beforeWindow={{ start: "2019-11-01", end: "2019-11-30" }}
        afterWindow={{ start: "2026-11-01", end: "2026-11-30" }}
        role="analyst"
        origin="synthetic_demo"
      />,
    );
    const slider = await screen.findByRole("slider", { name: /Swipe position/i });
    fireEvent.change(slider, { target: { value: "75" } });
    expect(slider).toHaveValue("75");
    expect(screen.getByText(/75% Before \/ 25% After/i)).toBeInTheDocument();
  });

  it("displays 7-gate trace, synthetic overlays, and what-if MCDA comparison", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            base_config_version: "ranking-v1",
            top_option_by_scenario: { ecology_first: null, feasibility_first: null },
            rank_reversal_detected: false,
            note: "Hard gates enforced.",
            scenarios: {
              ecology_first: [
                {
                  action_id: "ACT-1",
                  rule_id: "R-FOR-001",
                  title: "Assess ANR suitability",
                  gate_passed: false,
                  option_score: MOCK_REC_SET.recommendations[0].option_score,
                },
              ],
            },
          }),
          { status: 200 },
        ),
      ),
    );
    render(
      <RecommendationsPanel
        caseDetail={MOCK_CASE}
        context={MOCK_CTX}
        recSets={[MOCK_REC_SET]}
        role="ecology_specialist"
        onReload={async () => {}}
        onCreatePlan={() => {}}
        onNotify={() => {}}
        onError={() => {}}
      />,
    );
    expect(screen.getByText(/SYNTH-STREAM-01/)).toBeInTheDocument();
    expect(screen.getByText(/Confirm local reference ecosystem/i)).toBeInTheDocument();
    expect(screen.getByText(/reference_ecosystem_gate/)).toBeInTheDocument();
    expect(screen.getByText(/Score blocked \/ missing/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Compare Weight Scenarios/i }));
    await waitFor(() => expect(screen.getByText(/Hard gates enforced/i)).toBeInTheDocument());
  });

  it("renders blocked tasks, not-set targets, and disables auto-close in monitoring", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            plan_id: "PLAN-1",
            monitoring_status: "draft",
            next_review_date: "2027-01-30",
            data_origin: "synthetic_demo",
            indicators: [
              {
                indicator_id: "IND-1",
                plan_id: "PLAN-1",
                name: "Same-season NDVI",
                category: "vegetation",
                unit: "ndvi_unitless",
                method: "Sentinel-2 L2A",
                baseline_date: "2026-11-30",
                baseline_value: 0.32,
                baseline_quality: "valid_coverage=0.94",
                target_value: null,
                cadence: "annual",
                responsible_role: "analyst",
                latest_observation: null,
                observations: [],
                recurrence_flagged: false,
                reviewer_status: "pending_specialist_target",
              },
            ],
            monitoring_summary: {
              plan_id: "PLAN-1",
              monitoring_status: "draft",
              next_review_date: "2027-01-30",
              review_overdue: false,
              indicator_count: 1,
              indicators_with_targets: 0,
              indicators_pending_target: 1,
              comparable_observation_count: 0,
              non_comparable_observation_count: 0,
              targets_met_count: 0,
              targets_lagging_count: 0,
              recurrence_indicator_ids: [],
              needs_reviewer_attention: false,
              can_auto_close: false,
              closure_note: "Monitoring plans NEVER auto-close.",
            },
          }),
          { status: 200 },
        ),
      ),
    );
    render(
      <RecoveryWorkspace
        cases={[MOCK_CASE]}
        plans={[MOCK_PLAN]}
        prefillCaseId={null}
        prefillRecSet={null}
        onClearPrefill={() => {}}
        role="ecology_specialist"
        onRefresh={async () => {}}
        onNotify={() => {}}
        onError={() => {}}
      />,
    );
    expect(screen.getAllByText(/blocked/i).length).toBeGreaterThanOrEqual(1);
    fireEvent.click(screen.getByRole("tab", { name: /Monitoring & Prevention/i }));
    await waitFor(() => expect(screen.getByText(/Auto-close: Disabled/i)).toBeInTheDocument());
    expect(screen.getByRole("cell", { name: /^not set$/i })).toBeInTheDocument();
  });

  it("shows tamper failure results on evidence upload verification", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            bundle_id: "tampered.zip",
            verified: false,
            status: "failed",
            checked_files: 3,
            mismatched_files: ["summary.html"],
            missing_files: [],
            unexpected_files: [],
            rejected_paths: [],
            signature_checked: false,
            signature_valid: null,
            manifest_sha256_computed: "abc",
            disclaimer: "Byte integrity only.",
            checked_at: "2026-12-30T00:00:00Z",
          }),
          { status: 200 },
        ),
      ),
    );
    render(
      <EvidencePanel
        caseId="TS-TEST01"
        evidence={{ case_id: "TS-TEST01", case_revision: 2, origin: "synthetic_demo", artifacts: [], bundles: [] }}
        audit={{ case_id: "TS-TEST01", global_chain_valid: true, broken_at_index: null, events: [] }}
        role="analyst"
        onReload={async () => {}}
        onNotify={() => {}}
        onError={() => {}}
      />,
    );
    const fileInput = screen.getByLabelText(/Evidence ZIP file/i);
    const zip = new File(["fake"], "tampered.zip", { type: "application/zip" });
    fireEvent.change(fileInput, { target: { files: [zip] } });
    fireEvent.click(screen.getByRole("button", { name: /Run Tamper Check on Upload/i }));
    await waitFor(() => expect(screen.getByText(/INTEGRITY CHECK FAILED/i)).toBeInTheDocument());
    expect(screen.getByText(/summary.html/)).toBeInTheDocument();
  });
});
