"""Truthful evaluation metrics for binary change masks and area comparisons."""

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
    _, fp_events = cc_label(fp_mask, structure=np.ones((3, 3), dtype=int))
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
