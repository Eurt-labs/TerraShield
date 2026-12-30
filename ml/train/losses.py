"""Masked Dice + weighted BCE and Focal loss helpers (NumPy + optional PyTorch)."""

from __future__ import annotations

from typing import Any

import numpy as np


def numpy_masked_bce_loss(
    probs: np.ndarray,
    targets: np.ndarray,
    valid_mask: np.ndarray,
    *,
    pos_weight: float = 1.0,
    eps: float = 1e-6,
) -> float:
    """Compute weighted binary cross-entropy strictly over valid pixels."""
    vm = np.asarray(valid_mask, dtype=bool)
    if not np.any(vm):
        return 0.0
    p = np.clip(np.asarray(probs, dtype=np.float64)[vm], eps, 1.0 - eps)
    y = np.asarray(targets, dtype=np.float64)[vm]
    loss = -(pos_weight * y * np.log(p) + (1.0 - y) * np.log(1.0 - p))
    return float(np.mean(loss))


def numpy_masked_dice_loss(
    probs: np.ndarray,
    targets: np.ndarray,
    valid_mask: np.ndarray,
    *,
    smooth: float = 1.0,
) -> float:
    """Compute soft Dice loss strictly over valid pixels."""
    vm = np.asarray(valid_mask, dtype=bool)
    if not np.any(vm):
        return 0.0
    p = np.asarray(probs, dtype=np.float64)[vm]
    y = np.asarray(targets, dtype=np.float64)[vm]
    inter = float(np.sum(p * y))
    denom = float(np.sum(p) + np.sum(y))
    return float(1.0 - ((2.0 * inter + smooth) / (denom + smooth)))


def build_torch_dice_bce_loss(pos_weight: float = 2.0, dice_weight: float = 0.5) -> Any:
    """Return a PyTorch masked Dice + weighted BCE loss callable."""
    import torch
    import torch.nn.functional as F

    def _loss(logits: Any, targets: Any, valid_mask: Any) -> Any:
        vm = valid_mask.float()
        denom = vm.sum().clamp_min(1.0)
        pw = torch.tensor(pos_weight, device=logits.device, dtype=logits.dtype)
        bce_map = F.binary_cross_entropy_with_logits(
            logits, targets.float(), pos_weight=pw, reduction="none"
        )
        bce = (bce_map * vm).sum() / denom
        probs = torch.sigmoid(logits) * vm
        tgt = targets.float() * vm
        inter = (probs * tgt).sum()
        dice = 1.0 - ((2.0 * inter + 1.0) / (probs.sum() + tgt.sum() + 1.0))
        return (1.0 - dice_weight) * bce + dice_weight * dice

    return _loss
