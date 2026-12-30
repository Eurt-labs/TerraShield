import type { PublicConfig, ReadinessInfo, SourceRegistryRecord } from "../../api/types";
import { ResponsiveTable, StatusPill } from "../../components/StatusPrimitives";

export function SourcesView({
  sources,
  config,
  ready,
}: {
  sources: SourceRegistryRecord[];
  config: PublicConfig | null;
  ready: ReadinessInfo | null;
}) {
  return (
    <section className="stack">
      <div>
        <h1 className="page-title">Sources, Model Disclosures &amp; System Limitations</h1>
        <p className="page-subtitle">
          Every dataset, ecological guideline, and regulatory reference is versioned and tracked
          with verification status and redistribution constraints.
        </p>
      </div>

      <div className="split-grid">
        <div className="card stack">
          <h2 className="section-heading" style={{ margin: 0 }}>
            Model &amp; Evaluation Truthfulness Card
          </h2>
          <div className="badge-row">
            <StatusPill tone="synthetic" symbol="◆">
              Not a Trained Neural Model
            </StatusPill>
            <StatusPill tone="neutral">Uncalibrated Baseline</StatusPill>
            <StatusPill tone="warn">India Holdout: Not Evaluated</StatusPill>
          </div>
          <p style={{ margin: 0, fontSize: "0.9rem" }}>
            Active detector:{" "}
            <span className="mono">
              {config?.ml_status.active_model ?? "spectral-baseline-screen (baseline-v1)"}
            </span>
            . Real-world precision, recall, F1, IoU, and calibration metrics are{" "}
            <strong>not yet evaluated (null)</strong>. Bundled fixtures under{" "}
            <span className="mono">data/demo/</span> are strictly <strong>synthetic_demo</strong>.
          </p>
        </div>

        <div className="card stack">
          <h2 className="section-heading" style={{ margin: 0 }}>
            Knowledge &amp; Security Posture
          </h2>
          <div className="badge-row">
            <StatusPill tone="info">rules-v1.1 (11 rules)</StatusPill>
            <StatusPill tone="ok">7 Hard Gates Active</StatusPill>
            <StatusPill tone="neutral">
              LLM: {config?.llm_enabled ? "enabled" : "disabled"}
            </StatusPill>
          </div>
          <p style={{ margin: 0, fontSize: "0.9rem" }}>
            App mode: <span className="mono">{config?.app_mode ?? "offline_demo"}</span> · Rules
            loaded: <span className="mono">{ready?.rules_loaded ?? "—"}</span> · Demo sites cached:{" "}
            <span className="mono">{ready?.demo_sites_count ?? "—"}</span> · Signing:{" "}
            <span className="mono">
              {config?.evidence_signing_enabled ? "Ed25519 enabled" : "disabled"}
            </span>
            .
          </p>
        </div>
      </div>

      <div className="card">
        <ResponsiveTable caption="Registered public sources, licenses, and verification status">
          <thead>
            <tr>
              <th scope="col">Source ID</th>
              <th scope="col">Title &amp; Provider</th>
              <th scope="col">Version / Checked</th>
              <th scope="col">Jurisdiction</th>
              <th scope="col">Status</th>
              <th scope="col">License &amp; Redistribution</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((s) => (
              <tr key={s.source_id}>
                <th scope="row" className="mono">{s.source_id}</th>
                <td>
                  <strong>{s.title}</strong>
                  <div className="field-hint">{s.provider} · {s.scope}</div>
                  {s.url && (
                    <a href={s.url} target="_blank" rel="noreferrer" className="field-hint">
                      {s.url}
                    </a>
                  )}
                </td>
                <td className="mono">
                  {s.version}
                  <div className="field-hint">{s.checked_date}</div>
                </td>
                <td className="mono">{s.jurisdiction ?? "global"}</td>
                <td>
                  <StatusPill
                    tone={
                      s.verification_status === "verified_api_live"
                        ? "ok"
                        : s.verification_status.includes("pending")
                          ? "warn"
                          : "neutral"
                    }
                  >
                    {s.verification_status}
                  </StatusPill>
                </td>
                <td>
                  {s.license}
                  <div className="field-hint">{s.redistribution}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </ResponsiveTable>
      </div>

      <div className="card stack">
        <h2 className="section-heading" style={{ margin: 0 }}>
          Capability Scope (P0 vs P1 vs P2)
        </h2>
        <ResponsiveTable caption="Honest prototype scope vs future enhancements">
          <thead>
            <tr>
              <th scope="col">Tier</th>
              <th scope="col">Capabilities</th>
              <th scope="col">Explicit Limitation</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">P0 (Working Offline)</th>
              <td>
                Spectral indices (NDVI/NBR/NDMI/MNDWI/BSI), UTM/geodesic hectares, MapLibre/SVG
                comparison, SHA-256 bundles + tamper upload check, hash-chained audit, 7-gate
                <span className="mono"> rules-v1.1</span>, tie-aware MCDA + what-if, draft plans,
                semantic/seasonal monitoring.
              </td>
              <td>Synthetic offline fixtures; human verification mandatory; no legal claims.</td>
            </tr>
            <tr>
              <th scope="row">P1 (Adapters Ready)</th>
              <td>
                Earth Search STAC discovery, optional PyTorch 6-band U-Net / Siamese CD interfaces,
                optional grounded RAG (<span className="mono">LLM_PROVIDER=disabled</span>),
                Ed25519 signing, PostGIS target schema.
              </td>
              <td>No trained weights bundled; live STAC &amp; LLM disabled in offline sandbox.</td>
            </tr>
            <tr>
              <th scope="row">P2 (Out of Scope)</th>
              <td>
                Waste-dump classification, riverbed extraction enforcement, lab water toxicity,
                carbon/CO2 valuation.
              </td>
              <td>Cannot be inferred reliably from 10 m/20 m Sentinel-2 optical imagery alone.</td>
            </tr>
          </tbody>
        </ResponsiveTable>
      </div>
    </section>
  );
}
