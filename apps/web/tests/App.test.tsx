import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/app/App";

describe("TerraShield App Shell", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/config/public")) {
          return new Response(
            JSON.stringify({
              app_name: "TerraShield",
              tagline: "Detect Change. Verify Evidence. Guide Recovery.",
              app_mode: "offline_demo",
              recommendation_mode: "rules",
              llm_enabled: false,
              evidence_signing_enabled: false,
              demo_auth_enabled: true,
              limits: {
                max_aoi_km2: 250,
                max_scenes_per_window: 5,
                max_window_days: 120,
                max_job_workers: 2,
                max_upload_bytes: 5242880,
              },
              supported_analysis_types: ["mine_candidate", "forest_disturbance"],
              disclaimer: "Decision support only.",
              ml_status: {
                active_model: "spectral-baseline-screen (baseline-v1)",
                is_trained_model: false,
                calibrated: false,
              },
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/api/v1/cases")) {
          return new Response(JSON.stringify({ items: [], total: 0, cursor: 0, next_cursor: null }), {
            status: 200,
          });
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );
  });

  it("renders truthful disclaimer, landmarks, and primary heading", async () => {
    render(<App />);
    expect(
      screen.getByRole("heading", { level: 1, name: /TerraShield Investigation/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument();
    expect(screen.getByText(/proof of illegality/i)).toBeInTheDocument();
    expect(await screen.findByText(/Not a trained neural model/i)).toBeInTheDocument();
  });
});
