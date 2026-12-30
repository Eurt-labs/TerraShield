"""Truthful evaluation metrics, calibration checks, threshold tuning, and collection summaries."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.ndimage import label as cc_label


def compute_binary_segmentation_metrics(
    pred_mask: np.ndarray,
    ref_mask: np.ndarray,
    valid_mask: np.ndarray,
    pixel_area_m2: float,
) -> dict[str, Any]:
    """Compute Precision, Recall, F1, IoU, Dice, Area Error, and FP/km2 on valid pixels only."""
    vm = np.asarray(valid_mask, dtype=bool)
    p = np.asarray(pred_mask, dtype=bool) & vm
    r = np.asarray(ref_mask, dtype=bool) & vm

    tp = int(np.sum(p & r))
    fp = int(np.sum(p & ~r))
    fn = int(np.sum(~p & r))
    tn = int(np.sum(~p & ~r & vm))
    valid_px = int(np.sum(vm))
    total_px = int(vm.size)

    precision = float(tp / (tp + fp)) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = float(tp / (tp + fn)) if (tp + fn) > 0 else (1.0 if fp == 0 else 0.0)
    f1 = (
        float(2.0 * precision * recall / (precision + recall))
        if (precision + recall) > 0
        else 0.0
    )
    union = tp + fp + fn
    iou = float(tp / union) if union > 0 else 1.0
    denom_dice = 2 * tp + fp + fn
    dice = float((2 * tp) / denom_dice) if denom_dice > 0 else 1.0

    pred_area_ha = float(np.sum(p) * pixel_area_m2 / 10_000.0)
    ref_area_ha = float(np.sum(r) * pixel_area_m2 / 10_000.0)
    area_error_ha = pred_area_ha - ref_area_ha
    area_rel_error = (
        float(abs(area_error_ha) / ref_area_ha) if ref_area_ha > 0 else None
    )

    valid_area_km2 = float(valid_px * pixel_area_m2 / 1_000_000.0)
    fp_mask = p & ~r
    if fp_mask.ndim == 0 or not np.any(fp_mask):
        fp_events = 0
    else:
        struct = np.ones((3,) * fp_mask.ndim, dtype=int)
        _, fp_events = cc_label(fp_mask, structure=struct)
    fp_per_km2 = float(fp_events / valid_area_km2) if valid_area_km2 > 0 else None
    coverage = float(valid_px / total_px) if total_px > 0 else 0.0

    return {
        "evaluated": True,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "iou": round(iou, 4),
        "dice": round(dice, 4),
        "pred_area_ha": round(pred_area_ha, 4),
        "ref_area_ha": round(ref_area_ha, 4),
        "area_error_ha": round(area_error_ha, 4),
        "area_relative_error": round(area_rel_error, 4) if area_rel_error is not None else None,
        "fp_events": int(fp_events),
        "fp_events_per_km2": round(fp_per_km2, 4) if fp_per_km2 is not None else None,
        "valid_coverage_fraction": round(coverage, 4),
        "valid_area_km2": round(valid_area_km2, 4),
        "note": "Empty-union IoU/Dice convention returns 1.0 when both pred and ref are empty.",
    }


def compute_expected_calibration_error(
    probs: np.ndarray,
    ref_mask: np.ndarray,
    valid_mask: np.ndarray,
    *,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute Expected Calibration Error (ECE) and reliability bins on valid pixels."""
    vm = np.asarray(valid_mask, dtype=bool)
    p = np.asarray(probs, dtype=np.float64)
    y = np.asarray(ref_mask, dtype=np.float64)
    ok = vm & np.isfinite(p)
    if not np.any(ok):
        return {"evaluated": False, "ece": None, "brier_score": None, "bins": []}

    pv = np.clip(p[ok], 0.0, 1.0)
    yv = y[ok]
    n_total = float(pv.size)
    brier = float(np.mean((pv - yv) ** 2))
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins_out: list[dict[str, float | int | None]] = []

    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        in_bin = (pv >= lo) & (pv < hi if i < n_bins - 1 else pv <= hi)
        cnt = int(np.sum(in_bin))
        if cnt == 0:
            bins_out.append({"bin_low": round(lo, 2), "bin_high": round(hi, 2), "count": 0, "mean_prob": None, "frac_pos": None})
            continue
        mp = float(np.mean(pv[in_bin]))
        fp = float(np.mean(yv[in_bin]))
        ece += (cnt / n_total) * abs(mp - fp)
        bins_out.append(
            {
                "bin_low": round(lo, 2),
                "bin_high": round(hi, 2),
                "count": cnt,
                "mean_prob": round(mp, 4),
                "frac_pos": round(fp, 4),
            }
        )

    return {
        "evaluated": True,
        "sample_pixels": int(n_total),
        "ece": round(ece, 4),
        "brier_score": round(brier, 4),
        "bins": bins_out,
    }


def calibrate_threshold_on_val(
    probs: np.ndarray,
    ref_mask: np.ndarray,
    valid_mask: np.ndarray,
    *,
    metric: str = "f1",
    thresholds: np.ndarray | None = None,
) -> dict[str, Any]:
    """Select decision threshold strictly on validation-split probabilities."""
    grid = thresholds if thresholds is not None else np.linspace(0.10, 0.90, 17)
    best_th = 0.5
    best_score = -1.0
    best_metrics: dict[str, Any] = {}
    for th in grid:
        pred = np.asarray(probs, dtype=np.float32) >= float(th)
        m = compute_binary_segmentation_metrics(pred, ref_mask, valid_mask, pixel_area_m2=400.0)
        score = float(m[metric])
        if score > best_score:
            best_score = score
            best_th = float(th)
            best_metrics = m
    return {
        "threshold": round(best_th, 4),
        "optimized_metric": metric,
        "validation_score": round(best_score, 4),
        "validation_metrics": best_metrics,
    }


def evaluate_scene_collection(
    per_scene_results: list[dict[str, Any]],
    *,
    data_origin: str,
    model_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Aggregate micro & macro metrics across scenes while preserving provenance."""
    if not per_scene_results:
        return not_evaluated_metrics("Empty scene collection provided.")

    tp = sum(int(r["metrics"]["tp"]) for r in per_scene_results)
    fp = sum(int(r["metrics"]["fp"]) for r in per_scene_results)
    fn = sum(int(r["metrics"]["fn"]) for r in per_scene_results)
    tn = sum(int(r["metrics"]["tn"]) for r in per_scene_results)
    total_fp_events = sum(int(r["metrics"]["fp_events"]) for r in per_scene_results)
    total_valid_km2 = sum(float(r["metrics"]["valid_area_km2"]) for r in per_scene_results)
    total_pred_ha = sum(float(r["metrics"]["pred_area_ha"]) for r in per_scene_results)
    total_ref_ha = sum(float(r["metrics"]["ref_area_ha"]) for r in per_scene_results)

    micro_p = float(tp / (tp + fp)) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    micro_r = float(tp / (tp + fn)) if (tp + fn) > 0 else (1.0 if fp == 0 else 0.0)
    micro_f1 = (2.0 * micro_p * micro_r / (micro_p + micro_r)) if (micro_p + micro_r) > 0 else 0.0
    micro_iou = float(tp / (tp + fp + fn)) if (tp + fp + fn) > 0 else 1.0
    micro_dice = float((2 * tp) / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else 1.0

    macro_f1 = float(np.mean([r["metrics"]["f1"] for r in per_scene_results]))
    macro_iou = float(np.mean([r["metrics"]["iou"] for r in per_scene_results]))
    mean_cov = float(np.mean([r["metrics"]["valid_coverage_fraction"] for r in per_scene_results]))
    mean_ms = float(np.mean([r.get("runtime_ms", 0.0) for r in per_scene_results]))

    return {
        "evaluated": True,
        "data_origin": data_origin,
        "real_world_accuracy": data_origin in {"observed_public", "observed_authorized"},
        "model_id": model_id,
        "model_version": model_version,
        "scene_count": len(per_scene_results),
        "micro": {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": round(micro_p, 4),
            "recall": round(micro_r, 4),
            "f1": round(micro_f1, 4),
            "iou": round(micro_iou, 4),
            "dice": round(micro_dice, 4),
            "pred_area_ha": round(total_pred_ha, 4),
            "ref_area_ha": round(total_ref_ha, 4),
            "area_error_ha": round(total_pred_ha - total_ref_ha, 4),
            "fp_events": total_fp_events,
            "fp_events_per_km2": round(total_fp_events / total_valid_km2, 4) if total_valid_km2 > 0 else None,
            "valid_area_km2": round(total_valid_km2, 4),
        },
        "macro": {
            "f1": round(macro_f1, 4),
            "iou": round(macro_iou, 4),
            "mean_valid_coverage_fraction": round(mean_cov, 4),
            "mean_runtime_ms": round(mean_ms, 2),
        },
        "per_scene": per_scene_results,
    }


def not_evaluated_metrics(reason: str) -> dict[str, Any]:
    """Explicit placeholder when independent labeled holdout data is unavailable."""
    return {
        "evaluated": False,
        "precision": None,
        "recall": None,
        "f1": None,
        "iou": None,
        "dice": None,
        "area_error_ha": None,
        "fp_events_per_km2": None,
        "reason": reason,
    }
