"""Runnable offline benchmark verifying baseline adapters on bundled synthetic_demo fixtures.

IMPORTANT:
Produces `evaluation_kind: "synthetic_code_verification_only"` and explicitly sets
`real_world_accuracy_evaluated: false` and `india_holdout.evaluated: false`.
Never cite synthetic code-verification numbers as real-world satellite detection accuracy.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ml.datasets.loader import load_synthetic_benchmark_pairs  # noqa: E402
from ml.evaluate.metrics import (  # noqa: E402
    compute_binary_segmentation_metrics,
    evaluate_scene_collection,
    not_evaluated_metrics,
)
from ml.infer.base import ForestBaselineAdapter, SpectralBaselineAdapter  # noqa: E402


def run_synthetic_verification(
    demo_manifest: Path | None = None,
    thresholds_path: Path | None = None,
) -> dict[str, Any]:
    manifest = demo_manifest or (ROOT / "data" / "demo" / "manifest.json")
    t_path = thresholds_path or (ROOT / "configs" / "thresholds.yaml")
    cfg = yaml.safe_load(t_path.read_text(encoding="utf-8")) or {}
    mine_cfg = dict(cfg.get("baseline_mine_candidate", {}))
    forest_cfg = dict(cfg.get("baseline_forest_disturbance", {}))

    mine_adapter = SpectralBaselineAdapter(mine_cfg, version=str(cfg.get("version", "baseline-v1")))
    forest_adapter = ForestBaselineAdapter(forest_cfg, version="forest-baseline-v1")
    pairs = load_synthetic_benchmark_pairs(manifest)

    mine_results: list[dict[str, Any]] = []
    forest_results: list[dict[str, Any]] = []

    for pair in pairs:
        if pair.task in {"mine_candidate", "hard_negative"}:
            t0 = time.perf_counter()
            pred = mine_adapter.predict(
                pair.before_bands, pair.before_valid, pair.after_bands, pair.after_valid
            )
            ms = (time.perf_counter() - t0) * 1000.0
            m = compute_binary_segmentation_metrics(
                pred.mask, pair.ref_mask, pred.valid_mask, pair.pixel_area_m2
            )
            mine_results.append(
                {
                    "pair_id": pair.pair_id,
                    "task": pair.task,
                    "region": pair.region,
                    "windows": f"{pair.before_window} vs {pair.after_window}",
                    "data_origin": pair.data_origin,
                    "is_trained_model": pred.is_trained_model,
                    "runtime_ms": round(ms, 2),
                    "note": pair.note,
                    "metrics": m,
                }
            )
        elif pair.task == "forest_disturbance":
            t0 = time.perf_counter()
            follow = (
                [(pair.followup_bands, pair.followup_valid)]
                if (pair.followup_bands is not None and pair.followup_valid is not None)
                else None
            )
            pred = forest_adapter.predict(
                pair.before_bands,
                pair.before_valid,
                pair.after_bands,
                pair.after_valid,
                prior_forest_mask=pair.prior_forest_mask,
                followup_epochs=follow,
            )
            ms = (time.perf_counter() - t0) * 1000.0
            m = compute_binary_segmentation_metrics(
                pred.mask, pair.ref_mask, pred.valid_mask, pair.pixel_area_m2
            )
            forest_results.append(
                {
                    "pair_id": pair.pair_id,
                    "task": pair.task,
                    "region": pair.region,
                    "windows": f"{pair.before_window} vs {pair.after_window}",
                    "data_origin": pair.data_origin,
                    "is_trained_model": pred.is_trained_model,
                    "runtime_ms": round(ms, 2),
                    "persistence": pred.persistence,
                    "note": pair.note,
                    "metrics": m,
                }
            )

    report = {
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "evaluation_kind": "synthetic_code_verification_only",
        "real_world_accuracy_evaluated": False,
        "warning": (
            "Measured exclusively on bundled synthetic_demo fixtures (toy_grid, forest_persistence, "
            "hard_negative) to verify code logic, masking, and metrics. DO NOT cite these numbers "
            "as real-world satellite detection accuracy."
        ),
        "mine_baseline_synthetic_verification": evaluate_scene_collection(
            mine_results,
            data_origin="synthetic_demo",
            model_id="spectral-baseline-screen",
            model_version=str(cfg.get("version", "baseline-v1")),
        ),
        "forest_baseline_synthetic_verification": evaluate_scene_collection(
            forest_results,
            data_origin="synthetic_demo",
            model_id="spectral-forest-baseline",
            model_version="forest-baseline-v1",
        ),
        "india_holdout": not_evaluated_metrics(
            "No independent labeled Indian Sentinel-2 holdout dataset downloaded or annotated yet."
        ),
    }
    return report


def main() -> int:
    report = run_synthetic_verification()
    out_path = ROOT / "ml" / "evaluate" / "latest_synthetic_verification.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote synthetic verification report: {out_path}")
    print(
        json.dumps(
            {
                "evaluation_kind": report["evaluation_kind"],
                "real_world_accuracy_evaluated": report["real_world_accuracy_evaluated"],
                "mine_micro_f1_synthetic": report["mine_baseline_synthetic_verification"]["micro"]["f1"],
                "forest_micro_f1_synthetic": report["forest_baseline_synthetic_verification"]["micro"]["f1"],
                "india_holdout_evaluated": report["india_holdout"]["evaluated"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
