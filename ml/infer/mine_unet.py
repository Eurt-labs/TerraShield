"""Optional PyTorch compact 6-band U-Net & Siamese change-detection architectures.

Importing this module succeeds even when PyTorch is NOT installed (`TORCH_AVAILABLE=False`).
Checkpoints are verified by SHA-256 and loaded with `weights_only=True` exclusively.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ml.datasets.loader import (
    PREPROCESSING_CONTRACT,
    apply_channel_normalization,
    stack_bands_array,
)
from ml.infer.base import (
    MineSegmentation,
    PredictionOutput,
    load_verified_checkpoint_manifest,
)

try:
    import torch
    import torch.nn as nn

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]
    TORCH_AVAILABLE = False


def build_compact_unet_6band(in_channels: int = 6, base_channels: int = 16) -> Any:
    """Build a compact encoder-decoder U-Net for 6-band Sentinel-2 L2A segmentation."""
    if not TORCH_AVAILABLE:
        raise RuntimeError(
            "PyTorch is not installed in this environment. Install optional torch/torchgeo "
            "or use SpectralBaselineAdapter / NumpyLogisticMineAdapter."
        )

    class _ConvBlock(nn.Module):
        def __init__(self, c_in: int, c_out: int) -> None:
            super().__init__()
            self.block = nn.Sequential(
                nn.Conv2d(c_in, c_out, kernel_size=3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(inplace=True),
                nn.Conv2d(c_out, c_out, kernel_size=3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(inplace=True),
            )

        def forward(self, x: Any) -> Any:
            return self.block(x)

    class CompactUNet6Band(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            c = base_channels
            self.enc1 = _ConvBlock(in_channels, c)
            self.enc2 = _ConvBlock(c, c * 2)
            self.enc3 = _ConvBlock(c * 2, c * 4)
            self.pool = nn.MaxPool2d(2)
            self.bottleneck = _ConvBlock(c * 4, c * 8)
            self.up3 = nn.ConvTranspose2d(c * 8, c * 4, kernel_size=2, stride=2)
            self.dec3 = _ConvBlock(c * 8, c * 4)
            self.up2 = nn.ConvTranspose2d(c * 4, c * 2, kernel_size=2, stride=2)
            self.dec2 = _ConvBlock(c * 4, c * 2)
            self.up1 = nn.ConvTranspose2d(c * 2, c, kernel_size=2, stride=2)
            self.dec1 = _ConvBlock(c * 2, c)
            self.head = nn.Conv2d(c, 1, kernel_size=1)

        def forward(self, x: Any) -> Any:
            e1 = self.enc1(x)
            e2 = self.enc2(self.pool(e1))
            e3 = self.enc3(self.pool(e2))
            b = self.bottleneck(self.pool(e3))
            d3 = self.dec3(torch.cat([self.up3(b), e3], dim=1))
            d2 = self.dec2(torch.cat([self.up2(d3), e2], dim=1))
            d1 = self.dec1(torch.cat([self.up1(d2), e1], dim=1))
            return self.head(d1)

    return CompactUNet6Band()


def build_siamese_change_unet(in_channels: int = 6, base_channels: int = 16) -> Any:
    """Build P1 Siamese U-Net with shared encoder and absolute-difference + concat fusion."""
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is not installed in this environment.")

    class _Block(nn.Module):
        def __init__(self, c_in: int, c_out: int) -> None:
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(c_in, c_out, 3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(inplace=True),
                nn.Conv2d(c_out, c_out, 3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(inplace=True),
            )

        def forward(self, x: Any) -> Any:
            return self.net(x)

    class SiameseChangeUNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            c = base_channels
            self.enc1 = _Block(in_channels, c)
            self.enc2 = _Block(c, c * 2)
            self.pool = nn.MaxPool2d(2)
            self.bottleneck = _Block(c * 2 * 3, c * 4)  # concat [f_a, f_b, |f_a - f_b|]
            self.up1 = nn.ConvTranspose2d(c * 4, c * 2, 2, stride=2)
            self.dec1 = _Block(c * 2 + c * 3, c)
            self.head = nn.Conv2d(c, 1, 1)

        def forward(self, before: Any, after: Any) -> Any:
            b1 = self.enc1(before)
            a1 = self.enc1(after)
            b2 = self.enc2(self.pool(b1))
            a2 = self.enc2(self.pool(a1))
            fused2 = torch.cat([b2, a2, torch.abs(a2 - b2)], dim=1)
            fused1 = torch.cat([b1, a1, torch.abs(a1 - b1)], dim=1)
            d = self.dec1(torch.cat([self.up1(self.bottleneck(fused2)), fused1], dim=1))
            return self.head(d)

    return SiameseChangeUNet()


def sliding_window_blend_2d(
    stack: np.ndarray,
    predict_patch_fn: Any,
    *,
    chip_size: int = 256,
    overlap: int = 32,
) -> np.ndarray:
    """Run overlapping tiled inference with smooth weight blending, preserving HxW shape."""
    _, h, w = stack.shape
    if chip_size <= overlap:
        raise ValueError("chip_size must exceed overlap.")
    stride = chip_size - overlap
    acc = np.zeros((h, w), dtype=np.float64)
    w_acc = np.zeros((h, w), dtype=np.float64)

    # Cosine/Hann window prevents seam artifacts along tile edges
    win_1d = np.hanning(chip_size)
    win_1d = np.maximum(win_1d, 0.05)
    weight_patch = np.outer(win_1d, win_1d)

    ys = list(range(0, max(1, h - chip_size + 1), stride))
    xs = list(range(0, max(1, w - chip_size + 1), stride))
    if ys[-1] + chip_size < h:
        ys.append(max(0, h - chip_size))
    if xs[-1] + chip_size < w:
        xs.append(max(0, w - chip_size))

    for y0 in ys:
        for x0 in xs:
            y1 = min(h, y0 + chip_size)
            x1 = min(w, x0 + chip_size)
            patch = stack[:, y0:y1, x0:x1]
            ph, pw = y1 - y0, x1 - x0
            if ph < chip_size or pw < chip_size:
                padded = np.zeros((stack.shape[0], chip_size, chip_size), dtype=np.float32)
                padded[:, :ph, :pw] = patch
                pred = predict_patch_fn(padded)[:ph, :pw]
                wt = weight_patch[:ph, :pw]
            else:
                pred = predict_patch_fn(patch)
                wt = weight_patch
            acc[y0:y1, x0:x1] += pred * wt
            w_acc[y0:y1, x0:x1] += wt

    return (acc / np.maximum(w_acc, 1e-6)).astype(np.float32)


class UNetMineSegmentationAdapter(MineSegmentation):
    """Adapter loading a SHA-256 verified PyTorch compact 6-band U-Net safely."""

    def __init__(
        self,
        manifest_path: Path,
        checkpoint_path: Path,
        *,
        device: str = "cpu",
    ) -> None:
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is required to instantiate UNetMineSegmentationAdapter.")
        self.manifest = load_verified_checkpoint_manifest(manifest_path, checkpoint_path)
        self.norm_stats = self.manifest.get("normalization")
        if not self.norm_stats:
            raise ValueError("U-Net manifest must supply train-split normalization stats.")
        self.threshold = float(self.manifest.get("threshold", 0.5))
        self.chip_size = int(self.manifest.get("chip_size", 256))
        self.overlap = int(self.manifest.get("overlap", 32))
        self.device = device
        base_ch = int(self.manifest.get("base_channels", 16))
        self.model = build_compact_unet_6band(in_channels=6, base_channels=base_ch)
        state = torch.load(checkpoint_path, map_location=device, weights_only=True)
        self.model.load_state_dict(state)
        self.model.to(device)
        self.model.eval()

    def _predict_epoch(
        self, bands: dict[str, np.ndarray], valid_mask: np.ndarray
    ) -> np.ndarray:
        raw = stack_bands_array(bands)
        norm = apply_channel_normalization(raw, self.norm_stats)
        norm = np.where(np.isfinite(norm), norm, 0.0).astype(np.float32)

        def _patch_fn(patch: np.ndarray) -> np.ndarray:
            with torch.no_grad():
                t = torch.from_numpy(patch).unsqueeze(0).to(self.device)
                logits = self.model(t)
                probs = torch.sigmoid(logits).squeeze(0).squeeze(0).cpu().numpy()
                return probs

        prob = sliding_window_blend_2d(
            norm, _patch_fn, chip_size=self.chip_size, overlap=self.overlap
        )
        return np.where(valid_mask, prob, np.nan).astype(np.float32)

    def predict(
        self,
        before_bands: dict[str, np.ndarray],
        before_valid: np.ndarray,
        after_bands: dict[str, np.ndarray],
        after_valid: np.ndarray,
        metadata: dict[str, Any] | None = None,
    ) -> PredictionOutput:
        both_valid = np.asarray(before_valid, dtype=bool) & np.asarray(after_valid, dtype=bool)
        p_b = self._predict_epoch(before_bands, both_valid)
        p_a = self._predict_epoch(after_bands, both_valid)
        b_mask = both_valid & (p_b >= self.threshold)
        a_mask = both_valid & (p_a >= self.threshold)
        new_mask = a_mask & ~b_mask & both_valid
        contract_mask = b_mask & ~a_mask & both_valid
        return PredictionOutput(
            mask=new_mask,
            probability=p_a,
            valid_mask=both_valid,
            model_id=str(self.manifest["model_id"]),
            model_version=str(self.manifest["version"]),
            is_trained_model=True,
            calibrated=bool(self.manifest.get("calibrated", False)),
            preprocessing_contract=PREPROCESSING_CONTRACT,
            checkpoint_sha256=str(self.manifest["checkpoint_sha256"]),
            threshold_used=self.threshold,
            before_mask=b_mask,
            after_mask=a_mask,
            contraction_mask=contract_mask,
            uncertainty_note=(
                "Trained 6-band U-Net mine-footprint class probability; NOT probability of crime "
                "or regulatory violation. Contraction tracked separately without implying reclamation."
            ),
        )
