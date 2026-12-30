import { type CSSProperties, useId, useMemo, useState } from "react";
import type { ArtifactInfo, DateWindow, UserRole } from "../../api/types";
import { useArtifactImage } from "../../api/useArtifactImage";

type PairMode = "rgb" | "false_color" | "ndvi";

const PAIR_DEFS: Record<PairMode, { label: string; before: string; after: string }> = {
  rgb: { label: "True-Color RGB (B04/B03/B02)", before: "before_rgb", after: "after_rgb" },
  false_color: {
    label: "SWIR False-Color (B12/B08/B04)",
    before: "before_false_color",
    after: "after_false_color",
  },
  ndvi: { label: "NDVI Composite", before: "ndvi_before", after: "ndvi_after" },
};

export function BeforeAfterSwipe({
  artifacts,
  beforeWindow,
  afterWindow,
  role,
  origin,
}: {
  artifacts: ArtifactInfo[];
  beforeWindow: DateWindow;
  afterWindow: DateWindow;
  role: UserRole;
  origin: string;
}) {
  const [pairMode, setPairMode] = useState<PairMode>("rgb");
  const [splitPct, setSplitPct] = useState(50);
  const [overlayMask, setOverlayMask] = useState(false);
  const [overlayQuality, setOverlayQuality] = useState(false);
  const sliderId = useId();
  const modeId = useId();

  const byKind = useMemo(() => {
    const m = new Map<string, ArtifactInfo>();
    for (const a of artifacts) {
      if (!m.has(a.kind)) m.set(a.kind, a);
    }
    return m;
  }, [artifacts]);

  const def = PAIR_DEFS[pairMode];
  const { src: beforeSrc } = useArtifactImage(byKind.get(def.before)?.download_url, role);
  const { src: afterSrc } = useArtifactImage(byKind.get(def.after)?.download_url, role);
  const { src: maskSrc } = useArtifactImage(
    overlayMask ? byKind.get("change_mask_png")?.download_url : undefined,
    role,
  );
  const { src: qualSrc } = useArtifactImage(
    overlayQuality ? byKind.get("quality_mask_png")?.download_url : undefined,
    role,
  );

  const sliderStyle = {
    "--attr-min": 0,
    "--attr-max": 100,
    "--control-value": splitPct,
  } as CSSProperties;

  return (
    <div className="card stack">
      <div className="map-toolbar">
        <div>
          <h3 className="sub-heading" style={{ margin: 0 }}>
            Synchronized Before / After Comparison
          </h3>
          <p className="field-hint" style={{ margin: 0 }}>
            Origin: <strong>{origin}</strong> · Display-stretched previews (NOT raw reflectance)
          </p>
        </div>

        <div className="inline-actions">
          <div className="field">
            <label htmlFor={modeId} className="visually-hidden">
              Comparison band composite
            </label>
            <select
              id={modeId}
              value={pairMode}
              onChange={(e) => setPairMode(e.target.value as PairMode)}
            >
              {(Object.keys(PAIR_DEFS) as PairMode[]).map((k) => (
                <option key={k} value={k}>
                  {PAIR_DEFS[k].label}
                </option>
              ))}
            </select>
          </div>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={overlayMask}
              disabled={!byKind.has("change_mask_png")}
              onChange={(e) => setOverlayMask(e.target.checked)}
            />
            Mask
          </label>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={overlayQuality}
              disabled={!byKind.has("quality_mask_png")}
              onChange={(e) => setOverlayQuality(e.target.checked)}
            />
            Quality
          </label>
        </div>
      </div>

      {beforeSrc && afterSrc ? (
        <>
          <div className="swipe-stage">
            <img
              src={afterSrc}
              alt={`After imagery (${afterWindow.start} to ${afterWindow.end}), ${def.label}`}
              className="swipe-img"
            />
            <img
              src={beforeSrc}
              alt={`Before imagery (${beforeWindow.start} to ${beforeWindow.end}), ${def.label}`}
              className="swipe-img"
              style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
            />
            {overlayMask && maskSrc && (
              <img src={maskSrc} alt="Candidate change mask overlay" className="swipe-img" />
            )}
            {overlayQuality && qualSrc && (
              <img src={qualSrc} alt="Cloud and shadow quality mask overlay" className="swipe-img" />
            )}
            <div className="swipe-divider" style={{ insetInlineStart: `${splitPct}%` }} aria-hidden="true" />
            <span className="swipe-tag swipe-tag--before">
              Before: {beforeWindow.start} → {beforeWindow.end}
            </span>
            <span className="swipe-tag swipe-tag--after">
              After: {afterWindow.start} → {afterWindow.end}
            </span>
          </div>

          <div className="field">
            <label htmlFor={sliderId}>
              Swipe position: {splitPct}% Before / {100 - splitPct}% After
            </label>
            <input
              id={sliderId}
              type="range"
              className="ts-slider"
              min={0}
              max={100}
              step={1}
              value={splitPct}
              style={sliderStyle}
              aria-valuetext={`${splitPct} percent before imagery, ${100 - splitPct} percent after imagery`}
              onChange={(e) => setSplitPct(Number(e.target.value))}
            />
          </div>
        </>
      ) : (
        <div className="empty-state">
          Before/after preview PNGs are not available for this selection yet. Run an analysis job or
          select a generated case to inspect imagery.
        </div>
      )}
    </div>
  );
}
