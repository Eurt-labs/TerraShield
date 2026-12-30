import { type FormEvent, useState } from "react";
import { terrashieldApi } from "../../api/client";
import { triggerArtifactDownload } from "../../api/useArtifactImage";
import type {
  AuditResponse,
  CaseEvidenceResponse,
  EvidenceVerificationResult,
  UserRole,
} from "../../api/types";
import { OriginBadge, ResponsiveTable, StatusPill } from "../../components/StatusPrimitives";

export function EvidencePanel({
  caseId,
  evidence,
  audit,
  role,
  onReload,
  onNotify,
  onError,
}: {
  caseId: string;
  evidence: CaseEvidenceResponse | null;
  audit: AuditResponse | null;
  role: UserRole;
  onReload: () => Promise<void>;
  onNotify: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [exporting, setExporting] = useState(false);
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [verifyResult, setVerifyResult] = useState<EvidenceVerificationResult | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [expectedHash, setExpectedHash] = useState("");
  const [uploading, setUploading] = useState(false);

  const canExport = ["analyst", "ecology_specialist", "land_manager", "admin"].includes(role);

  async function handleExport() {
    setExporting(true);
    try {
      const b = await terrashieldApi.exportCaseBundle(caseId, role);
      onNotify(`Exported evidence bundle ${b.bundle_id} (SHA-256 recorded).`);
      await onReload();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExporting(false);
    }
  }

  async function handleVerify(bundleId: string) {
    setVerifyingId(bundleId);
    try {
      const res = await terrashieldApi.verifyBundle(bundleId, role);
      setVerifyResult(res);
      onNotify(
        res.verified
          ? `Bundle ${bundleId} verified intact (${res.checked_files} files).`
          : `Integrity check FAILED for ${bundleId}!`,
      );
      await onReload();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setVerifyingId(null);
    }
  }

  async function handleVerifyUpload(e: FormEvent) {
    e.preventDefault();
    if (!uploadFile) {
      onError("Choose a ZIP evidence bundle file to verify.");
      return;
    }
    setUploading(true);
    try {
      const res = await terrashieldApi.verifyUploadedBundle(
        uploadFile,
        role,
        expectedHash.trim() || undefined,
      );
      setVerifyResult(res);
      onNotify(
        res.verified
          ? `Uploaded ZIP verified intact (${res.checked_files} files).`
          : `Uploaded ZIP integrity FAILED — tampering or missing file detected.`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Upload verification failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDownload(url: string, filename: string) {
    try {
      await triggerArtifactDownload(url, filename, role);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Download failed.");
    }
  }

  return (
    <div className="stack">
      <div className="card stack">
        <div className="map-toolbar">
          <div>
            <h3 className="sub-heading" style={{ margin: 0 }}>
              Evidence Bundles &amp; Integrity Checks
            </h3>
            <p className="field-hint" style={{ margin: 0 }}>
              SHA-256 verification confirms byte integrity relative to the manifest — it does{" "}
              <strong>not</strong> prove legal guilt or court admissibility.
            </p>
          </div>
          <button
            type="button"
            className="btn"
            disabled={exporting || !canExport}
            onClick={() => void handleExport()}
          >
            {exporting ? "Exporting…" : "Export New Bundle (ZIP)"}
          </button>
        </div>

        {evidence && evidence.bundles.length > 0 ? (
          <ResponsiveTable caption="Exported immutable evidence bundles">
            <thead>
              <tr>
                <th scope="col">Bundle ID</th>
                <th scope="col">Rev</th>
                <th scope="col">Files</th>
                <th scope="col">Origin</th>
                <th scope="col">Signature</th>
                <th scope="col">Status</th>
                <th scope="col">Manifest SHA-256</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {evidence.bundles.map((b) => (
                <tr key={b.bundle_id}>
                  <th scope="row" className="mono">{b.bundle_id}</th>
                  <td>{b.case_revision}</td>
                  <td>{b.file_count}</td>
                  <td><OriginBadge origin={b.data_origin} /></td>
                  <td>{b.signature_present ? `Ed25519 (${b.signature_key_id ?? "key"})` : "Unsigned"}</td>
                  <td>
                    <StatusPill
                      tone={
                        b.verification_status === "verified"
                          ? "ok"
                          : b.verification_status === "failed"
                            ? "error"
                            : "neutral"
                      }
                    >
                      {b.verification_status}
                    </StatusPill>
                  </td>
                  <td className="mono" title={b.manifest_sha256}>
                    {b.manifest_sha256.slice(0, 14)}…
                  </td>
                  <td>
                    <div className="inline-actions">
                      <button
                        type="button"
                        className="btn btn--secondary btn--sm"
                        onClick={() => void handleDownload(b.download_url, `${b.bundle_id}.zip`)}
                      >
                        Download
                      </button>
                      <button
                        type="button"
                        className="btn btn--sm"
                        disabled={verifyingId === b.bundle_id}
                        onClick={() => void handleVerify(b.bundle_id)}
                      >
                        {verifyingId === b.bundle_id ? "Checking…" : "Verify"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </ResponsiveTable>
        ) : (
          <p className="empty-state" style={{ margin: 0 }}>
            No evidence bundle exported yet. Click &ldquo;Export New Bundle (ZIP)&rdquo; to create a
            SHA-256 manifest, HTML/PDF report, previews, and GeoJSON package.
          </p>
        )}

        {verifyResult && (
          <div
            className={`alert-box ${verifyResult.verified ? "alert-box--ok" : "alert-box--error"}`}
            role="status"
          >
            <strong>
              {verifyResult.verified ? "✓ INTEGRITY VERIFIED" : "✕ INTEGRITY CHECK FAILED"} (
              {verifyResult.bundle_id})
            </strong>
            <div className="field-hint" style={{ color: "inherit", marginBlockStart: "0.3rem" }}>
              Checked {verifyResult.checked_files} files · Signature:{" "}
              {verifyResult.signature_checked
                ? verifyResult.signature_valid
                  ? "valid Ed25519"
                  : "INVALID Ed25519"
                : "not present"}
            </div>
            {verifyResult.mismatched_files.length > 0 && (
              <div className="mono">Mismatched: {verifyResult.mismatched_files.join(", ")}</div>
            )}
            {verifyResult.missing_files.length > 0 && (
              <div className="mono">Missing: {verifyResult.missing_files.join(", ")}</div>
            )}
            {verifyResult.unexpected_files.length > 0 && (
              <div className="mono">Unexpected: {verifyResult.unexpected_files.join(", ")}</div>
            )}
            {verifyResult.rejected_paths.length > 0 && (
              <div className="mono">Rejected unsafe paths: {verifyResult.rejected_paths.join(", ")}</div>
            )}
            <div className="field-hint" style={{ color: "inherit", marginBlockStart: "0.3rem" }}>
              {verifyResult.disclaimer}
            </div>
          </div>
        )}
      </div>

      <form className="card stack" onSubmit={(e) => void handleVerifyUpload(e)}>
        <h3 className="sub-heading" style={{ margin: 0 }}>
          Verify Uploaded Evidence ZIP (Tamper Demonstration)
        </h3>
        <p className="field-hint" style={{ margin: 0 }}>
          Upload an exported bundle (or a deliberately altered copy) to test manifest hash checking,
          zip-slip blocking, and optional Ed25519 verification via{" "}
          <span className="mono">POST /api/v1/evidence/verify-upload</span>.
        </p>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="verify-zip-file">Evidence ZIP file</label>
            <input
              id="verify-zip-file"
              type="file"
              accept=".zip,application/zip"
              onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <div className="field">
            <label htmlFor="verify-expected-sha">Expected manifest SHA-256 (optional, 64 hex)</label>
            <input
              id="verify-expected-sha"
              type="text"
              className="mono"
              maxLength={64}
              value={expectedHash}
              onChange={(e) => setExpectedHash(e.target.value)}
            />
          </div>
        </div>
        <div>
          <button type="submit" className="btn btn--secondary" disabled={uploading}>
            {uploading ? "Verifying ZIP…" : "Run Tamper Check on Upload"}
          </button>
        </div>
      </form>

      {evidence && evidence.artifacts.length > 0 && (
        <div className="card stack">
          <h3 className="sub-heading" style={{ margin: 0 }}>
            Persisted Case Artifacts ({evidence.artifacts.length})
          </h3>
          <ResponsiveTable caption="Individual raster, preview, and GeoJSON artifacts with SHA-256 digests">
            <thead>
              <tr>
                <th scope="col">Kind</th>
                <th scope="col">Filename</th>
                <th scope="col">Bytes</th>
                <th scope="col">SHA-256</th>
                <th scope="col">Download</th>
              </tr>
            </thead>
            <tbody>
              {evidence.artifacts.map((a) => (
                <tr key={a.artifact_id}>
                  <th scope="row" className="mono">{a.kind}</th>
                  <td className="mono">{a.filename}</td>
                  <td>{a.bytes_size.toLocaleString()}</td>
                  <td className="mono" title={a.sha256}>{a.sha256.slice(0, 14)}…</td>
                  <td>
                    <button
                      type="button"
                      className="btn-link"
                      onClick={() => void handleDownload(a.download_url, a.filename)}
                    >
                      Download
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </ResponsiveTable>
        </div>
      )}

      <div className="card stack">
        <div className="map-toolbar">
          <h3 className="sub-heading" style={{ margin: 0 }}>
            Hash-Chained Audit Trail
          </h3>
          {audit ? (
            <StatusPill tone={audit.global_chain_valid ? "ok" : "error"}>
              {audit.global_chain_valid ? "✓ Global Chain Valid" : `✕ Broken at #${audit.broken_at_index}`}
            </StatusPill>
          ) : (
            <StatusPill tone="neutral">Restricted to non-viewer roles</StatusPill>
          )}
        </div>
        {audit && audit.events.length > 0 ? (
          <ol className="timeline-list">
            {audit.events.map((ev) => (
              <li key={ev.event_id} className="timeline-item">
                <div>
                  <strong>{ev.action}</strong>{" "}
                  <span className="field-hint">
                    ({ev.actor_role} · {ev.created_at.slice(0, 19).replace("T", " ")} UTC)
                  </span>
                </div>
                {(ev.previous_state || ev.new_state) && (
                  <div className="mono">
                    {ev.previous_state ?? "—"} → {ev.new_state ?? "—"}
                  </div>
                )}
                {ev.reason && <div>{ev.reason}</div>}
                <div className="field-hint mono">event_hash: {ev.event_hash.slice(0, 20)}…</div>
              </li>
            ))}
          </ol>
        ) : (
          <p className="empty-state" style={{ margin: 0 }}>
            {role === "demo_viewer"
              ? "Switch role to Analyst, Ecology Specialist, or Admin to inspect the audit chain."
              : "No audit events available."}
          </p>
        )}
      </div>
    </div>
  );
}
