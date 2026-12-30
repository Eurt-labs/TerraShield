import { type CSSProperties, useEffect, useId, useMemo, useRef, useState } from "react";
import type { ArtifactInfo, DataOrigin, GeoJSONPolygon } from "../../api/types";
import { useArtifactImage } from "../../api/useArtifactImage";
import type { UserRole } from "../../api/types";
import { BoundaryBadge, OriginBadge } from "../../components/StatusPrimitives";

export type ImageLayerKind =
  | "none"
  | "before_rgb"
  | "after_rgb"
  | "before_false_color"
  | "after_false_color"
  | "ndvi_before"
  | "ndvi_after"
  | "delta_ndvi";

const BASE_LAYER_OPTIONS: Array<{ kind: ImageLayerKind; label: string }> = [
  { kind: "after_rgb", label: "After RGB" },
  { kind: "before_rgb", label: "Before RGB" },
  { kind: "after_false_color", label: "After SWIR False-Color" },
  { kind: "before_false_color", label: "Before SWIR False-Color" },
  { kind: "ndvi_after", label: "NDVI After" },
  { kind: "ndvi_before", label: "NDVI Before" },
  { kind: "delta_ndvi", label: "ΔNDVI Change" },
  { kind: "none", label: "Vectors Only" },
];

type Corners = [[number, number], [number, number], [number, number], [number, number]];

function extractRings(geom: GeoJSONPolygon | null | undefined): Array<Array<[number, number]>> {
  if (!geom || !Array.isArray(geom.coordinates)) return [];
  const rings: Array<Array<[number, number]>> = [];
  if (geom.type === "Polygon") {
    for (const r of geom.coordinates as Array<Array<[number, number]>>) {
      if (Array.isArray(r)) rings.push(r);
    }
  } else if (geom.type === "MultiPolygon") {
    for (const poly of geom.coordinates as Array<Array<Array<[number, number]>>>) {
      if (Array.isArray(poly)) {
        for (const r of poly) {
          if (Array.isArray(r)) rings.push(r);
        }
      }
    }
  }
  return rings;
}

function computeBbox(
  geoms: Array<GeoJSONPolygon | null | undefined>,
  fallbackCorners?: Corners | null,
): [number, number, number, number] {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const g of geoms) {
    for (const ring of extractRings(g)) {
      for (const pt of ring) {
        if (Array.isArray(pt) && pt.length >= 2) {
          minX = Math.min(minX, pt[0]);
          minY = Math.min(minY, pt[1]);
          maxX = Math.max(maxX, pt[0]);
          maxY = Math.max(maxY, pt[1]);
        }
      }
    }
  }
  if (fallbackCorners) {
    for (const [x, y] of fallbackCorners) {
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x);
      maxY = Math.max(maxY, y);
    }
  }
  if (!Number.isFinite(minX)) {
    return [82.45, 24.0, 82.55, 24.1];
  }
  return [minX, minY, maxX, maxY];
}

function normalizeCorners(raw: unknown): Corners | null {
  if (
    Array.isArray(raw) &&
    raw.length === 4 &&
    raw.every((pt) => Array.isArray(pt) && pt.length === 2 && typeof pt[0] === "number")
  ) {
    return raw as Corners;
  }
  return null;
}

function canUseWebGL(): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      canvas.getContext("webgl2") ||
        canvas.getContext("webgl") ||
        canvas.getContext("experimental-webgl"),
    );
  } catch {
    return false;
  }
}

function FallbackVectorSvg({
  aoiGeoJson,
  candidateGeoJson,
  overlayCorners,
  baseSrc,
  maskSrc,
  qualitySrc,
  showMask,
  showQuality,
  showAoi,
  showCandidate,
  opacity,
  title,
}: {
  aoiGeoJson?: GeoJSONPolygon | null;
  candidateGeoJson?: GeoJSONPolygon | null;
  overlayCorners?: Corners | null;
  baseSrc: string | null;
  maskSrc: string | null;
  qualitySrc: string | null;
  showMask: boolean;
  showQuality: boolean;
  showAoi: boolean;
  showCandidate: boolean;
  opacity: number;
  title: string;
}) {
  const [minX, minY, maxX, maxY] = computeBbox([aoiGeoJson, candidateGeoJson], overlayCorners);
  const dx = Math.max(maxX - minX, 0.0005);
  const dy = Math.max(maxY - minY, 0.0005);
  const padX = dx * 0.14;
  const padY = dy * 0.14;
  const w = 640;
  const h = 380;
  const x0 = minX - padX;
  const x1 = maxX + padX;
  const y0 = minY - padY;
  const y1 = maxY + padY;
  const projX = (lon: number) => ((lon - x0) / (x1 - x0)) * w;
  const projY = (lat: number) => h - ((lat - y0) / (y1 - y0)) * h;

  const ringToPath = (ring: Array<[number, number]>) =>
    ring.map(([lon, lat], i) => `${i === 0 ? "M" : "L"}${projX(lon).toFixed(1)},${projY(lat).toFixed(1)}`).join(" ") + " Z";

  const imgBox = overlayCorners
    ? {
        x: projX(Math.min(...overlayCorners.map((p) => p[0]))),
        y: projY(Math.max(...overlayCorners.map((p) => p[1]))),
        width:
          projX(Math.max(...overlayCorners.map((p) => p[0]))) -
          projX(Math.min(...overlayCorners.map((p) => p[0]))),
        height:
          projY(Math.min(...overlayCorners.map((p) => p[1]))) -
          projY(Math.max(...overlayCorners.map((p) => p[1]))),
      }
    : { x: projX(minX), y: projY(maxY), width: projX(maxX) - projX(minX), height: projY(minY) - projY(maxY) };

  return (
    <svg
      role="img"
      aria-label={title}
      viewBox={`0 0 ${w} ${h}`}
      className="map-fallback-svg"
      style={{ background: "#e9efe9" }}
    >
      <title>{title}</title>
      {/* Subtle coordinate graticule (offline neutral grid — never a fabricated basemap) */}
      {[0.2, 0.4, 0.6, 0.8].map((f) => (
        <g key={f} stroke="#c8d6cd" strokeWidth="1" strokeDasharray="3 4">
          <line x1={w * f} y1={0} x2={w * f} y2={h} />
          <line x1={0} y1={h * f} x2={w} y2={h * f} />
        </g>
      ))}
      {baseSrc && (
        <image
          href={baseSrc}
          x={imgBox.x}
          y={imgBox.y}
          width={Math.max(imgBox.width, 1)}
          height={Math.max(imgBox.height, 1)}
          preserveAspectRatio="none"
          opacity={opacity}
          style={{ imageRendering: "pixelated" }}
        />
      )}
      {showMask && maskSrc && (
        <image
          href={maskSrc}
          x={imgBox.x}
          y={imgBox.y}
          width={Math.max(imgBox.width, 1)}
          height={Math.max(imgBox.height, 1)}
          preserveAspectRatio="none"
          opacity={0.9}
          style={{ imageRendering: "pixelated" }}
        />
      )}
      {showQuality && qualitySrc && (
        <image
          href={qualitySrc}
          x={imgBox.x}
          y={imgBox.y}
          width={Math.max(imgBox.width, 1)}
          height={Math.max(imgBox.height, 1)}
          preserveAspectRatio="none"
          opacity={0.85}
          style={{ imageRendering: "pixelated" }}
        />
      )}
      {showAoi &&
        extractRings(aoiGeoJson).map((ring, idx) => (
          <path
            key={`aoi-${idx}`}
            d={ringToPath(ring)}
            fill="rgba(11, 128, 108, 0.08)"
            stroke="#0b806c"
            strokeWidth="2.2"
            strokeDasharray="6 3"
          />
        ))}
      {showCandidate &&
        extractRings(candidateGeoJson).map((ring, idx) => (
          <path
            key={`cand-${idx}`}
            d={ringToPath(ring)}
            fill="rgba(205, 122, 59, 0.35)"
            stroke="#cd7a3b"
            strokeWidth="2.5"
          />
        ))}
      <text x={10} y={18} fill="#36514d" fontSize="11" fontFamily="monospace">
        WGS84 Neutral Grid ({minX.toFixed(3)}°E..{maxX.toFixed(3)}°E, {minY.toFixed(3)}°N..{maxY.toFixed(3)}°N)
      </text>
    </svg>
  );
}

export function TerraMap({
  title,
  origin,
  boundaryStatus,
  boundarySynthetic,
  aoiGeoJson,
  candidateGeoJson,
  overlayBoundsWgs84,
  artifacts = [],
  previewSrc,
  role,
  dateCaption,
  resolutionLabel = "20 m grid (RGB/NIR native 10 m, SWIR native 20 m)",
  compact = false,
  showControls = true,
}: {
  title: string;
  origin: DataOrigin | string;
  boundaryStatus?: string;
  boundarySynthetic?: boolean;
  aoiGeoJson?: GeoJSONPolygon | null;
  candidateGeoJson?: GeoJSONPolygon | null;
  overlayBoundsWgs84?: unknown;
  artifacts?: ArtifactInfo[];
  previewSrc?: string;
  role: UserRole;
  dateCaption?: string;
  resolutionLabel?: string;
  compact?: boolean;
  showControls?: boolean;
}) {
  const [baseKind, setBaseKind] = useState<ImageLayerKind>("after_rgb");
  const [showMask, setShowMask] = useState(true);
  const [showQuality, setShowQuality] = useState(false);
  const [showAoi, setShowAoi] = useState(true);
  const [showCandidate, setShowCandidate] = useState(true);
  const [opacity, setOpacity] = useState(0.92);
  const [webglFailed, setWebglFailed] = useState(false);
  const hostRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<unknown>(null);
  const layerSelectId = useId();
  const opacityId = useId();

  const overlayCorners = useMemo(() => normalizeCorners(overlayBoundsWgs84), [overlayBoundsWgs84]);
  const artByKind = useMemo(() => {
    const m = new Map<string, ArtifactInfo>();
    for (const a of artifacts) {
      if (!m.has(a.kind)) m.set(a.kind, a);
    }
    return m;
  }, [artifacts]);

  const baseArt = baseKind !== "none" ? artByKind.get(baseKind) : undefined;
  const maskArt = artByKind.get("change_mask_png");
  const qualArt = artByKind.get("quality_mask_png");

  const { src: artifactSrc } = useArtifactImage(baseArt?.download_url, role);
  const baseSrc = previewSrc ?? artifactSrc;
  const { src: maskSrc } = useArtifactImage(showMask ? maskArt?.download_url : undefined, role);
  const { src: qualSrc } = useArtifactImage(showQuality ? qualArt?.download_url : undefined, role);

  const webglReady = useMemo(() => !webglFailed && canUseWebGL(), [webglFailed]);
  const hasImagery = artifacts.some((a) => a.mime_type === "image/png");

  useEffect(() => {
    if (!webglReady || !hostRef.current) return;
    let cancelled = false;

    void import("maplibre-gl")
      .then((ml) => {
        if (cancelled || !hostRef.current) return;
        const [minX, minY, maxX, maxY] = computeBbox([aoiGeoJson, candidateGeoJson], overlayCorners);
        const existing = mapRef.current as { remove?: () => void } | null;
        if (existing?.remove) existing.remove();

        const map = new ml.Map({
          container: hostRef.current,
          style: {
            version: 8,
            sources: {},
            layers: [
              {
                id: "ts-neutral-bg",
                type: "background",
                paint: { "background-color": "#e8eee9" },
              },
            ],
          },
          bounds: [
            [minX, minY],
            [maxX, maxY],
          ],
          fitBoundsOptions: { padding: 34, maxZoom: 15 },
          attributionControl: false,
        });
        map.addControl(new ml.NavigationControl({ showCompass: true }), "top-right");

        map.on("load", () => {
          if (cancelled) return;
          if (baseSrc && overlayCorners) {
            map.addSource("ts-base-raster", {
              type: "image",
              url: baseSrc,
              coordinates: overlayCorners,
            });
            map.addLayer({
              id: "ts-base-raster-layer",
              type: "raster",
              source: "ts-base-raster",
                paint: { "raster-opacity": previewSrc ? 1 : opacity, "raster-resampling": "nearest" },
            });
          }
          if (showMask && maskSrc && overlayCorners) {
            map.addSource("ts-mask-raster", {
              type: "image",
              url: maskSrc,
              coordinates: overlayCorners,
            });
            map.addLayer({
              id: "ts-mask-raster-layer",
              type: "raster",
              source: "ts-mask-raster",
              paint: { "raster-opacity": 0.9, "raster-resampling": "nearest" },
            });
          }
          if (showQuality && qualSrc && overlayCorners) {
            map.addSource("ts-qual-raster", {
              type: "image",
              url: qualSrc,
              coordinates: overlayCorners,
            });
            map.addLayer({
              id: "ts-qual-raster-layer",
              type: "raster",
              source: "ts-qual-raster",
              paint: { "raster-opacity": 0.85, "raster-resampling": "nearest" },
            });
          }
          if (showAoi && aoiGeoJson) {
            map.addSource("ts-aoi", {
              type: "geojson",
              data: {
                type: "Feature",
                properties: {},
                geometry: aoiGeoJson as unknown as GeoJSON.Geometry,
              },
            });
            map.addLayer({
              id: "ts-aoi-fill",
              type: "fill",
              source: "ts-aoi",
              paint: { "fill-color": "#0b806c", "fill-opacity": baseSrc ? 0 : 0.08 },
            });
            map.addLayer({
              id: "ts-aoi-line",
              type: "line",
              source: "ts-aoi",
              paint: { "line-color": "#0b806c", "line-width": 2, "line-dasharray": [3, 2] },
            });
          }
          if (showCandidate && candidateGeoJson) {
            map.addSource("ts-cand", {
              type: "geojson",
              data: {
                type: "Feature",
                properties: {},
                geometry: candidateGeoJson as unknown as GeoJSON.Geometry,
              },
            });
            map.addLayer({
              id: "ts-cand-fill",
              type: "fill",
              source: "ts-cand",
              paint: { "fill-color": "#cd7a3b", "fill-opacity": 0.35 },
            });
            map.addLayer({
              id: "ts-cand-line",
              type: "line",
              source: "ts-cand",
              paint: { "line-color": "#cd7a3b", "line-width": 2.5 },
            });
          }
        });

        map.on("error", () => {
          // Keep offline vector canvas intact on any WebGL context error
        });

        mapRef.current = map;
      })
      .catch(() => {
        if (!cancelled) setWebglFailed(true);
      });

    return () => {
      cancelled = true;
      const existing = mapRef.current as { remove?: () => void } | null;
      if (existing?.remove) {
        existing.remove();
        mapRef.current = null;
      }
    };
  }, [
    webglReady,
    aoiGeoJson,
    candidateGeoJson,
    overlayCorners,
    baseSrc,
    previewSrc,
    maskSrc,
    qualSrc,
    showMask,
    showQuality,
    showAoi,
    showCandidate,
    opacity,
  ]);

  const sliderStyle = {
    "--attr-min": 0.1,
    "--attr-max": 1,
    "--control-value": opacity,
  } as CSSProperties;

  return (
    <div className="card map-card">
      <div className="map-toolbar">
        <div>
          <h3 className="sub-heading" style={{ margin: 0 }}>
            {title}
          </h3>
          <span className="field-hint">
            Offline georeferenced canvas (zero external tile dependencies) · {resolutionLabel}
          </span>
        </div>
        <div className="badge-row">
          <OriginBadge origin={origin} />
          {boundaryStatus && (
            <BoundaryBadge status={boundaryStatus} synthetic={boundarySynthetic} />
          )}
        </div>
      </div>

      {showControls && (
        <div className="layer-toggles" role="group" aria-label="Map layer controls">
          <div className="field" style={{ minInlineSize: "11rem" }}>
            <label htmlFor={layerSelectId}>Raster Layer</label>
            <select
              id={layerSelectId}
              value={baseKind}
              onChange={(e) => setBaseKind(e.target.value as ImageLayerKind)}
              disabled={!hasImagery}
            >
              {BASE_LAYER_OPTIONS.map((opt) => (
                <option key={opt.kind} value={opt.kind}>
                  {opt.label}
                  {opt.kind !== "none" && !artByKind.has(opt.kind) ? " (unavailable)" : ""}
                </option>
              ))}
            </select>
          </div>

          <label className="field-inline">
            <input
              type="checkbox"
              checked={showMask}
              disabled={!maskArt}
              onChange={(e) => setShowMask(e.target.checked)}
            />
            Change mask
          </label>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={showQuality}
              disabled={!qualArt}
              onChange={(e) => setShowQuality(e.target.checked)}
            />
            Cloud/quality mask
          </label>
          <label className="field-inline">
            <input type="checkbox" checked={showAoi} onChange={(e) => setShowAoi(e.target.checked)} />
            AOI boundary
          </label>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={showCandidate}
              disabled={!candidateGeoJson}
              onChange={(e) => setShowCandidate(e.target.checked)}
            />
            Candidate polygons
          </label>

          <div className="field" style={{ minInlineSize: "8.5rem" }}>
            <label htmlFor={opacityId}>Opacity: {Math.round(opacity * 100)}%</label>
            <input
              id={opacityId}
              type="range"
              className="ts-slider"
              min={0.1}
              max={1}
              step={0.05}
              value={opacity}
              style={sliderStyle}
              aria-valuetext={`${Math.round(opacity * 100)} percent`}
              onChange={(e) => setOpacity(Number(e.target.value))}
            />
          </div>
        </div>
      )}

      <div className={`map-canvas-shell${compact ? " map-canvas-shell--compact" : ""}`}>
        {webglReady ? (
          <div ref={hostRef} className="maplibre-host" aria-label={title} />
        ) : (
          <FallbackVectorSvg
            aoiGeoJson={aoiGeoJson}
            candidateGeoJson={candidateGeoJson}
            overlayCorners={overlayCorners}
            baseSrc={baseSrc}
            maskSrc={maskSrc}
            qualitySrc={qualSrc}
            showMask={showMask}
            showQuality={showQuality}
            showAoi={showAoi}
            showCandidate={showCandidate}
            opacity={opacity}
            title={title}
          />
        )}
        <div className="map-overlay-caption">
          {dateCaption ? `${dateCaption} · ` : ""}
          {webglReady ? "MapLibre GL JS (offline grid)" : "WGS84 SVG grid fallback (WebGL unavailable)"}
          {" · Display-stretched previews are NOT raw reflectance."}
        </div>
      </div>

      <div className="map-legend" aria-label="Map legend">
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: "rgba(11,128,108,0.2)", borderColor: "#0b806c" }} />
          AOI extent
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: "rgba(205,122,59,0.5)", borderColor: "#cd7a3b" }} />
          Change candidate (NOT crime proof)
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: "#b46e28" }} />
          SCL shadow / masked
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: "#d2dade" }} />
          Cloud / cirrus
        </span>
      </div>
    </div>
  );
}
