import { type KeyboardEvent, type ReactNode, useEffect, useId, useRef } from "react";
import type { BoundaryStatus, DataOrigin } from "../api/types";

export function StatusPill({
  tone = "neutral",
  symbol,
  children,
}: {
  tone?: "ok" | "warn" | "blocked" | "neutral" | "info" | "synthetic" | "error";
  symbol?: string;
  children: ReactNode;
}) {
  return (
    <span className={`status-pill status-pill--${tone}`}>
      {symbol ? <span aria-hidden="true" style={{ marginInlineEnd: "0.3rem" }}>{symbol}</span> : null}
      {children}
    </span>
  );
}

export function OriginBadge({ origin }: { origin: DataOrigin | string }) {
  if (origin === "synthetic_demo") {
    return (
      <StatusPill tone="synthetic" symbol="◆">
        Synthetic Demo
      </StatusPill>
    );
  }
  if (origin === "observed_public") {
    return (
      <StatusPill tone="ok" symbol="●">
        Observed Public
      </StatusPill>
    );
  }
  if (origin === "observed_authorized") {
    return (
      <StatusPill tone="info" symbol="●">
        Observed Authorized
      </StatusPill>
    );
  }
  if (origin === "derived") {
    return (
      <StatusPill tone="neutral" symbol="△">
        Derived
      </StatusPill>
    );
  }
  return (
    <StatusPill tone="warn" symbol="?">
      Unknown Origin
    </StatusPill>
  );
}

export function BoundaryBadge({
  status,
  synthetic,
}: {
  status: BoundaryStatus | string;
  synthetic?: boolean;
}) {
  if (synthetic || status === "synthetic_demo") {
    return (
      <StatusPill tone="synthetic" symbol="◇">
        Synthetic Boundary (Not Legal Lease)
      </StatusPill>
    );
  }
  if (status === "known_intersection") {
    return (
      <StatusPill tone="warn" symbol="⊗">
        Known Intersection (Review Required)
      </StatusPill>
    );
  }
  if (status === "known_no_intersection") {
    return (
      <StatusPill tone="info" symbol="○">
        No Mapped Intersection
      </StatusPill>
    );
  }
  if (status === "stale_or_uncertain") {
    return (
      <StatusPill tone="warn" symbol="△">
        Stale / Uncertain Boundary
      </StatusPill>
    );
  }
  return (
    <StatusPill tone="neutral" symbol="?">
      Boundary Unavailable
    </StatusPill>
  );
}

export interface TabDef {
  id: string;
  label: string;
  badge?: string | number;
}

/**
 * Accessible single-row tab bar with roving keyboard focus (ArrowLeft/Right/Home/End).
 * Compatible with Baseline evergreen browsers without extra polyfill dependencies.
 */
export function TabBar({
  label,
  tabs,
  activeId,
  onChange,
  panelIdPrefix,
}: {
  label: string;
  tabs: TabDef[];
  activeId: string;
  onChange: (id: string) => void;
  panelIdPrefix: string;
}) {
  const btnRefs = useRef<Array<HTMLButtonElement | null>>([]);

  function handleKeyDown(e: KeyboardEvent<HTMLButtonElement>, idx: number) {
    let nextIdx = -1;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = tabs.length - 1;
    if (nextIdx >= 0) {
      e.preventDefault();
      const target = tabs[nextIdx];
      onChange(target.id);
      btnRefs.current[nextIdx]?.focus();
    }
  }

  return (
    <div className="tablist-scroller" role="tablist" aria-label={label}>
      {tabs.map((tab, idx) => {
        const selected = tab.id === activeId;
        return (
          <button
            key={tab.id}
            ref={(el) => {
              btnRefs.current[idx] = el;
            }}
            id={`${panelIdPrefix}-tab-${tab.id}`}
            type="button"
            role="tab"
            className="tab-btn"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
            onKeyDown={(e) => handleKeyDown(e, idx)}
          >
            {tab.label}
            {tab.badge !== undefined ? ` (${tab.badge})` : ""}
          </button>
        );
      })}
    </div>
  );
}

export function ResponsiveTable({
  caption,
  children,
}: {
  caption: string;
  children: ReactNode;
}) {
  const capId = useId();
  return (
    <div
      tabIndex={0}
      role="region"
      aria-labelledby={capId}
      className="table-wrapper"
    >
      <table>
        <caption id={capId}>{caption}</caption>
        {children}
      </table>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();

  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      if (typeof dlg.showModal === "function") dlg.showModal();
      else dlg.setAttribute("open", "");
    } else if (!open && dlg.open) {
      if (typeof dlg.close === "function") dlg.close();
      else dlg.removeAttribute("open");
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="ts-dialog"
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="stack">
        <div className="map-toolbar">
          <h2 id={titleId} className="section-heading" style={{ margin: 0 }}>
            {title}
          </h2>
          <button type="button" className="btn btn--secondary btn--sm" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function formatPct(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "unknown";
  return `${(val * 100).toFixed(1)}%`;
}

export function formatNum(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "unknown";
  return val.toFixed(digits);
}
