import "@testing-library/jest-dom/vitest";

// Minimal ResizeObserver stub for Recharts ResponsiveContainer in jsdom.
if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

// Return null for WebGL canvas context in jsdom so TerraMap cleanly renders its SVG grid fallback.
if (typeof HTMLCanvasElement !== "undefined") {
  HTMLCanvasElement.prototype.getContext = (() => null) as typeof HTMLCanvasElement.prototype.getContext;
}
