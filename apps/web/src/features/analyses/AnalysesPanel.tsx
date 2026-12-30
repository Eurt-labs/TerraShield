import { type FormEvent, useEffect, useState } from "react";
import { ApiError, terrashieldApi } from "../../api/client";
import type {
  AnalysisJobResponse,
  AnalysisResultsResponse,
  DemoSiteInfo,
  GeoJSONPolygon,
  PublicConfig,
  SceneSearchResponse,
  UserRole,
} from "../../api/types";
import { OriginBadge, ResponsiveTable, StatusPill } from "../../components/StatusPrimitives";
import { BeforeAfterSwipe } from "../map/BeforeAfterSwipe";
import { TerraMap } from "../map/TerraMap";
import { AreaDrawingMap } from "./AreaDrawingMap";

export function AnalysesPanel({
  initialSiteId,
  sites,
  jobs,
  config,
  role,
  onRefresh,
  onOpenCase,
  onNotify,
  onError,
}: {
  initialSiteId: string;
  sites: DemoSiteInfo[];
  jobs: AnalysisJobResponse[];
  config: PublicConfig | null;
  role: UserRole;
  onRefresh: () => Promise<void>;
  onOpenCase: (caseId: string) => void;
  onNotify: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [selectedSiteId, setSelectedSiteId] = useState(initialSiteId);
  const [areaMode, setAreaMode] = useState<"cached" | "draw" | "import">("cached");
  const [drawnArea, setDrawnArea] = useState<GeoJSONPolygon | null>(null);
  const [customGeoJson, setCustomGeoJson] = useState("");
  const [siteLabel, setSiteLabel] = useState(sites[0]?.label ?? "");
  const [provider, setProvider] = useState<"local_demo" | "earth_search_stac">("local_demo");
  const [beforeStart, setBeforeStart] = useState(sites[0]?.recommended_before.start ?? "2019-11-01");
  const [beforeEnd, setBeforeEnd] = useState(sites[0]?.recommended_before.end ?? "2019-11-30");
  const [afterStart, setAfterStart] = useState(sites[0]?.recommended_after.start ?? "2026-11-01");
  const [afterEnd, setAfterEnd] = useState(sites[0]?.recommended_after.end ?? "2026-11-30");
  const [runMine, setRunMine] = useState(true);
  const [runForest, setRunForest] = useState(initialSiteId !== "singrauli-s2");
  const [maxCloud, setMaxCloud] = useState(20);
  const [targetRes, setTargetRes] = useState(20);
  const [minPixels, setMinPixels] = useState(4);
  const [idempotencyKey, setIdempotencyKey] = useState("");

  const [scenes, setScenes] = useState<SceneSearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<AnalysisJobResponse | null>(null);
  const [results, setResults] = useState<AnalysisResultsResponse | null>(null);

  const selectedSite = sites.find((s) => s.site_id === selectedSiteId) ?? sites[0] ?? null;

  useEffect(() => {
    if (!selectedSite || areaMode !== "cached") return;
    setSiteLabel(selectedSite.label);
    setBeforeStart(selectedSite.recommended_before.start);
    setBeforeEnd(selectedSite.recommended_before.end);
    setAfterStart(selectedSite.recommended_after.start);
    setAfterEnd(selectedSite.recommended_after.end);
  }, [selectedSite, areaMode]);

  // Poll active queued/running job truthfully until terminal state
  useEffect(() => {
    if (!activeJobId) return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      void terrashieldApi
        .getAnalysis(activeJobId, role)
        .then((job) => {
          if (cancelled) return;
          setActiveJob(job);
          if (["succeeded", "failed", "cancelled"].includes(job.status)) {
            window.clearInterval(timer);
            setActiveJobId(null);
            void onRefresh();
            if (job.status === "succeeded") {
              onNotify(
                `Job ${job.job_id} finished (${job.stage}): ${job.case_ids.length} candidate case(s) created.`,
              );
            }
          }
        })
        .catch(() => {
          window.clearInterval(timer);
        });
    }, 600);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeJobId, role, onRefresh, onNotify]);

  function resolveAoi(): GeoJSONPolygon | null {
    if (areaMode === "cached") {
      return selectedSite?.aoi_geojson ?? null;
    }
    if (areaMode === "draw") {
      if (!drawnArea) onError("Finish drawing the study area before running an analysis.");
      return drawnArea;
    }
    try {
      const parsed = JSON.parse(customGeoJson) as GeoJSONPolygon & { geometry?: GeoJSONPolygon };
      if (parsed.geometry && (parsed.geometry.type === "Polygon" || parsed.geometry.type === "MultiPolygon")) {
        return parsed.geometry;
      }
      if (parsed.type === "Polygon" || parsed.type === "MultiPolygon") {
        return parsed;
      }
      onError("GeoJSON must be a Polygon, MultiPolygon, or Feature containing one.");
      return null;
    } catch {
      onError("Invalid GeoJSON syntax.");
      return null;
    }
  }

  async function handleSearchScenes() {
    const aoi = resolveAoi();
    if (!aoi) return;
    setSearching(true);
    setScenes(null);
    try {
      const res = await terrashieldApi.searchScenes(
        {
          aoi,
          before: { start: beforeStart, end: beforeEnd },
          after: { start: afterStart, end: afterEnd },
          provider,
          max_cloud_percent: maxCloud,
          limit: config?.limits.max_scenes_per_window ?? 5,
        },
        role,
      );
      setScenes(res);
      onNotify(
        `Scene search returned ${res.before_scenes.length} before and ${res.after_scenes.length} after scene(s).`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Scene discovery failed.");
    } finally {
      setSearching(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const aoi = resolveAoi();
    if (!aoi) return;
    const analysisTypes: Array<"mine_candidate" | "forest_disturbance"> = [];
    if (runMine) analysisTypes.push("mine_candidate");
    if (runForest) analysisTypes.push("forest_disturbance");
    if (analysisTypes.length === 0) {
      onError("Select at least one analysis type.");
      return;
    }
    setSubmitting(true);
    setResults(null);
    try {
      const job = await terrashieldApi.createAnalysis(
        {
          aoi,
          before: { start: beforeStart, end: beforeEnd },
          after: { start: afterStart, end: afterEnd },
          provider,
          analysis_types: analysisTypes,
          pipeline_version: "baseline-v1",
          site_label: siteLabel || undefined,
          options: {
            max_scene_cloud_percent: maxCloud,
            target_resolution_m: targetRes,
            cloud_dilation_pixels: 1,
            min_component_pixels: minPixels,
          },
        },
        role,
        idempotencyKey.trim() || undefined,
      );
      setActiveJobId(job.job_id);
      setActiveJob(job);
      onNotify(`Queued analysis job ${job.job_id} (${job.status}).`);
      await onRefresh();
    } catch (err) {
      onError(
        err instanceof ApiError
          ? `${err.message} (${err.status})`
          : "Failed to queue analysis.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  function chooseAreaMode(mode: typeof areaMode) {
    setAreaMode(mode);
    setProvider(mode === "cached" ? "local_demo" : "earth_search_stac");
    setScenes(null);
    setDrawnArea(null);
    setRunForest(mode === "cached" && selectedSite?.site_id !== "singrauli-s2");
    if (mode !== "cached") setSiteLabel("");
  }

  async function showResults(jobId: string) {
    try {
      setResults(await terrashieldApi.getAnalysisResults(jobId, role));
    } catch (err) {
      onError(err instanceof Error ? err.message : "Could not load analysis results.");
    }
  }

  const acquisitions = (results?.result_summary.source_acquisitions ?? []) as {
    epoch: "before" | "after"; item_id: string; acquired_at: string;
  }[];
  function acquisitionWindow(epoch: "before" | "after") {
    const days = acquisitions.filter((source) => source.epoch === epoch)
      .map((source) => source.acquired_at.slice(0, 10)).sort();
    return { start: days[0] ?? "unavailable", end: days.at(-1) ?? "unavailable" };
  }

  async function handleCancel(jobId: string) {
    try {
      const updated = await terrashieldApi.cancelAnalysis(jobId, role);
      setActiveJob(updated);
      onNotify(`Cancelled job ${jobId}.`);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Could not cancel job.");
    }
  }

  function handleImportFile(file: File | undefined) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      chooseAreaMode("import");
      setCustomGeoJson(String(reader.result ?? ""));
    };
    reader.readAsText(file);
  }

  return (
    <section className="stack">
      <div>
        <h1 className="page-title">New Analysis &amp; Scene Discovery</h1>
        <p className="page-subtitle">
          Draw a study area for Sentinel-2 analysis, import a GeoJSON polygon, or use a cached site.
          The spectral baseline screens for change candidates.
        </p>
      </div>

      <div className="split-grid">
        <form className="card stack" onSubmit={(e) => void handleSubmit(e)} aria-labelledby="analysis-form-heading">
          <h2 id="analysis-form-heading" className="section-heading" style={{ margin: 0 }}>
            Configure Bounded Analysis
          </h2>

          <fieldset className="fieldset-box">
            <legend>Area of Interest (AOI)</legend>
            <label className="field-inline">
              <input
                type="radio"
                name="aoi-mode"
                checked={areaMode === "cached"}
                onChange={() => chooseAreaMode("cached")}
              />
              Use a cached study area
            </label>
            <label className="field-inline">
              <input
                type="radio"
                name="aoi-mode"
                checked={areaMode === "draw"}
                onChange={() => chooseAreaMode("draw")}
              />
              Draw on the map
            </label>
            <label className="field-inline">
              <input
                type="radio"
                name="aoi-mode"
                checked={areaMode === "import"}
                onChange={() => chooseAreaMode("import")}
              />
              Paste or import GeoJSON Polygon (EPSG:4326)
            </label>
          </fieldset>

          {areaMode === "draw" && <AreaDrawingMap onAreaChange={setDrawnArea} />}
          {areaMode === "cached" && (
            <div className="field">
              <label htmlFor="demo-site-select">Cached study area</label>
              <select
                id="demo-site-select"
              value={selectedSite?.site_id ?? ""}
                onChange={(e) => {
                  setSelectedSiteId(e.target.value);
                  setRunForest(e.target.value !== "singrauli-s2");
                  setScenes(null);
                }}
              >
                {sites.map((s) => (
                  <option key={s.site_id} value={s.site_id}>
                    {s.label} ({s.data_origin})
                  </option>
                ))}
              </select>
              {selectedSite && (
                <div className="field-hint">
                  <OriginBadge origin={selectedSite.data_origin} /> {selectedSite.description}{" "}
                  <em>{selectedSite.boundary_note}</em>
                </div>
              )}
            </div>
          )}
          {areaMode === "import" && (
            <div className="stack">
              <div className="field">
                <label htmlFor="geojson-file">Import GeoJSON file</label>
                <input
                  id="geojson-file"
                  type="file"
                  accept=".json,.geojson,application/geo+json,application/json"
                  onChange={(e) => handleImportFile(e.target.files?.[0])}
                />
              </div>
              <div className="field">
                <label htmlFor="geojson-paste">GeoJSON Polygon (lon, lat)</label>
                <textarea
                  id="geojson-paste"
                  className="mono"
                  value={customGeoJson}
                  onChange={(e) => setCustomGeoJson(e.target.value)}
                  placeholder='{"type":"Polygon","coordinates":[[[82.45,24.0],[82.55,24.0],[82.55,24.1],[82.45,24.1],[82.45,24.0]]]}'
                />
              </div>
            </div>
          )}

          <div className="form-grid">
            <div className="field">
              <label htmlFor="site-label-input">Site label</label>
              <input
                id="site-label-input"
                type="text"
                value={siteLabel}
                maxLength={160}
                onChange={(e) => setSiteLabel(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="provider-select">Imagery Provider</label>
              <select
                id="provider-select"
                value={provider}
                onChange={(e) => setProvider(e.target.value as "local_demo" | "earth_search_stac")}
              >
                <option value="local_demo">Cached imagery and fixtures (offline)</option>
                <option value="earth_search_stac">Sentinel-2 via Earth Search (online)</option>
              </select>
            </div>
          </div>

          <div className="form-grid">
            <div className="field">
              <label htmlFor="before-start">Before start</label>
              <input id="before-start" type="date" value={beforeStart} required onChange={(e) => setBeforeStart(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="before-end">Before end</label>
              <input id="before-end" type="date" value={beforeEnd} required onChange={(e) => setBeforeEnd(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="after-start">After start</label>
              <input id="after-start" type="date" value={afterStart} required onChange={(e) => setAfterStart(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="after-end">After end</label>
              <input id="after-end" type="date" value={afterEnd} required onChange={(e) => setAfterEnd(e.target.value)} />
            </div>
          </div>
          <p className="field-hint" style={{ margin: 0 }}>
            Use matched seasonal windows (e.g., dry season vs dry season, max window{" "}
            {config?.limits.max_window_days ?? 120} days, max AOI {config?.limits.max_aoi_km2 ?? 250} km²).
          </p>

          <fieldset className="fieldset-box">
            <legend>Screening Modules</legend>
            <div className="inline-actions">
              <label className="field-inline">
                <input type="checkbox" checked={runMine} onChange={(e) => setRunMine(e.target.checked)} />
                Mining footprint / bare-soil candidate
              </label>
              <label className="field-inline">
                <input type="checkbox" checked={runForest} onChange={(e) => setRunForest(e.target.checked)} />
                Forest / vegetation disturbance screening
              </label>
            </div>
          </fieldset>

          <div className="form-grid">
            <div className="field">
              <label htmlFor="max-cloud">Max scene cloud (%)</label>
              <input id="max-cloud" type="number" min={0} max={100} value={maxCloud} onChange={(e) => setMaxCloud(Number(e.target.value))} />
            </div>
            <div className="field">
              <label htmlFor="target-res">Target grid (m)</label>
              <input id="target-res" type="number" min={10} max={60} step={10} value={targetRes} onChange={(e) => setTargetRes(Number(e.target.value))} />
            </div>
            <div className="field">
              <label htmlFor="min-pixels">Min component pixels</label>
              <input id="min-pixels" type="number" min={1} max={500} value={minPixels} onChange={(e) => setMinPixels(Number(e.target.value))} />
            </div>
            <div className="field">
              <label htmlFor="idem-key">Idempotency-Key (optional)</label>
              <input id="idem-key" type="text" maxLength={128} value={idempotencyKey} onChange={(e) => setIdempotencyKey(e.target.value)} />
            </div>
          </div>

          <div className="inline-actions">
            <button type="button" className="btn btn--secondary" disabled={searching} onClick={() => void handleSearchScenes()}>
              {searching ? "Searching scenes…" : "Inspect Scene Availability"}
            </button>
            <button type="submit" className="btn" disabled={submitting || role === "demo_viewer"}>
              {submitting ? "Queueing…" : "Run Analysis Job"}
            </button>
          </div>
          {role === "demo_viewer" && (
            <p className="field-hint" style={{ margin: 0 }}>
              Switch demo role to <strong>Analyst</strong> or <strong>Admin</strong> to submit analysis jobs.
            </p>
          )}
        </form>

        <div className="stack">
          {activeJob && (
            <div className="card stack" role="status" aria-live="polite">
              <div className="map-toolbar">
                <h2 className="section-heading" style={{ margin: 0 }}>
                  Active Job: <span className="mono">{activeJob.job_id}</span>
                </h2>
                <StatusPill
                  tone={
                    activeJob.status === "succeeded"
                      ? "ok"
                      : activeJob.status === "failed"
                        ? "error"
                        : activeJob.status === "cancelled"
                          ? "blocked"
                          : "info"
                  }
                >
                  {activeJob.status}
                </StatusPill>
              </div>
              <p style={{ margin: 0 }}>
                Stage: <span className="mono">{activeJob.stage}</span> · Origin:{" "}
                <OriginBadge origin={activeJob.data_origin} />
              </p>
              {activeJob.progress !== null && (
                <progress
                  className="ts-progress"
                  max={1}
                  value={activeJob.progress}
                  aria-label="Job progress"
                />
              )}
              {activeJob.error_message && (
                <div className="alert-box alert-box--error">
                  <strong>{activeJob.error_code ?? "ERROR"}:</strong> {activeJob.error_message}
                </div>
              )}
              {activeJob.warnings.length > 0 && (
                <ul className="field-hint" style={{ margin: 0, paddingInlineStart: "1.2rem" }}>
                  {activeJob.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              )}
              <div className="inline-actions">
                {activeJob.status === "succeeded" && (
                  <button type="button" className="btn btn--secondary" onClick={() => void showResults(activeJob.job_id)}>
                    View imagery
                  </button>
                )}
                {["queued", "running"].includes(activeJob.status) && role !== "demo_viewer" && (
                  <button
                    type="button"
                    className="btn btn--danger btn--sm"
                    onClick={() => void handleCancel(activeJob.job_id)}
                  >
                    Cancel Job
                  </button>
                )}
                {activeJob.case_ids.map((cid) => (
                  <button
                    key={cid}
                    type="button"
                    className="btn btn--sm"
                    onClick={() => onOpenCase(cid)}
                  >
                    Open Case {cid}
                  </button>
                ))}
              </div>
            </div>
          )}

          {results && (
            <section className="stack card" aria-label="Analysis imagery">
              <h2 className="section-heading">Imagery for {results.job.job_id}</h2>
              {typeof results.result_summary.valid_coverage_fraction === "number" && (
                <p>Valid coverage across both windows: {(results.result_summary.valid_coverage_fraction * 100).toFixed(2)}%</p>
              )}
              {results.job.stage === "insufficient_coverage" && (
                <p>Cloud-free overlap was too low for change screening. Try a different date window.</p>
              )}
              <ul className="field-hint">
                {acquisitions.map((source) => (
                  <li key={`${source.epoch}-${source.item_id}`}>
                    {source.epoch === "before" ? "Before" : "After"} · {source.acquired_at} · {source.item_id}
                  </li>
                ))}
              </ul>
              {results.artifacts.some((artifact) => artifact.kind === "before_rgb") ? (
                <>
                  <TerraMap
                    title="Georeferenced analysis layers"
                    origin={results.job.data_origin}
                    role={role}
                    artifacts={results.artifacts.filter((artifact) => results.case_ids.length <= 1 || artifact.kind !== "change_mask_png")}
                    overlayBoundsWgs84={results.result_summary.overlay_bounds_wgs84}
                    resolutionLabel={typeof results.result_summary.resolution_m === "number"
                      ? `${results.result_summary.resolution_m} m grid`
                      : "Analysis grid"}
                    dateCaption={results.job.data_origin === "observed_public" ? "Contains modified Copernicus Sentinel data" : undefined}
                  />
                  <BeforeAfterSwipe
                    artifacts={results.artifacts.filter((artifact) => results.case_ids.length <= 1 || artifact.kind !== "change_mask_png")}
                    beforeWindow={acquisitionWindow("before")}
                    afterWindow={acquisitionWindow("after")}
                    origin={results.job.data_origin}
                    role={role}
                  />
                </>
              ) : <p>This run has no saved imagery. Run a new analysis to create previews.</p>}
            </section>
          )}

          {scenes && (
            <div className="card stack">
              <h2 className="section-heading" style={{ margin: 0 }}>
                Discovered Scenes ({scenes.provider})
              </h2>
              <ResponsiveTable caption="Scene availability for selected windows">
                <thead>
                  <tr>
                    <th scope="col">Epoch</th>
                    <th scope="col">Item ID</th>
                    <th scope="col">Acquired UTC</th>
                    <th scope="col">Cloud %</th>
                    <th scope="col">Cache</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...scenes.before_scenes.map((s) => ({ epoch: "Before", s })),
                    ...scenes.after_scenes.map((s) => ({ epoch: "After", s })),
                  ].map(({ epoch, s }) => (
                    <tr key={`${epoch}-${s.item_id}`}>
                      <th scope="row">{epoch}</th>
                      <td className="mono">{s.item_id}</td>
                      <td className="mono">{s.acquired_at.slice(0, 10)}</td>
                      <td>{s.cloud_cover_percent ?? "unknown"}</td>
                      <td>{s.cache_state}</td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>
              {scenes.before_scenes.length === 0 || scenes.after_scenes.length === 0 ? (
                <p className="alert-box alert-box--warn" style={{ margin: 0 }}>
                  One or both windows returned zero scenes. Expand dates or check offline demo site bounds.
                </p>
              ) : null}
            </div>
          )}

          <div className="card stack">
            <h2 className="section-heading" style={{ margin: 0 }}>
              Recent Jobs
            </h2>
            {jobs.length === 0 ? (
              <p className="empty-state" style={{ margin: 0 }}>
                No analysis jobs recorded yet.
              </p>
            ) : (
              <ResponsiveTable caption="Recent persisted analysis jobs">
                <thead>
                  <tr>
                    <th scope="col">Job ID</th>
                    <th scope="col">Status</th>
                    <th scope="col">Stage</th>
                    <th scope="col">Origin</th>
                    <th scope="col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((j) => (
                    <tr key={j.job_id}>
                      <th scope="row" className="mono">{j.job_id}</th>
                      <td>{j.status}</td>
                      <td className="mono">{j.stage}</td>
                      <td>
                        <OriginBadge origin={j.data_origin} />
                      </td>
                      <td>
                        <div className="inline-actions">
                          {j.case_ids.map((cid) => (
                            <button key={cid} type="button" className="btn-link" onClick={() => onOpenCase(cid)}>
                              {cid}
                            </button>
                          ))}
                          {j.status === "succeeded" && (
                            <button type="button" className="btn-link" onClick={() => void showResults(j.job_id)}>
                              View imagery
                            </button>
                          )}
                          {["queued", "running"].includes(j.status) && role !== "demo_viewer" && (
                            <button
                              type="button"
                              className="btn btn--danger btn--sm"
                              onClick={() => void handleCancel(j.job_id)}
                            >
                              Cancel
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
