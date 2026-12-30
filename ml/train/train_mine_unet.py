"""Reproducible PyTorch compact 6-band U-Net training CLI (optional GPU/PyTorch dependency).

Requires an explicit licensed chip manifest (refuses to fabricate training data).
Splits strictly by spatial block before normalization, verifies zero leakage, uses Dice +
weighted BCE loss, saves weights safely (`state_dict`), and emits SHA-256 manifest JSON.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from ml.datasets.loader import (
    CANONICAL_BAND_ORDER,
    PREPROCESSING_CONTRACT,
    apply_channel_normalization,
    chips_to_site_records,
    fit_channel_normalization,
    load_chip_manifest,
)
from ml.infer.mine_unet import TORCH_AVAILABLE, build_compact_unet_6band
from ml.splits.spatial import assign_spatial_splits, verify_no_spatial_leakage
from ml.train.losses import build_torch_dice_bce_loss


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train compact 6-band Sentinel-2 U-Net.")
    parser.add_argument("manifest_json", type=Path, help="Path to licensed chip dataset manifest.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--base-channels", type=int, default=16)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--pos-weight", type=float, default=2.0)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    if not TORCH_AVAILABLE:
        print(
            "PyTorch is not installed in this environment. Install PyTorch (CPU or CUDA) "
            "before running train_mine_unet.py. Use SpectralBaselineAdapter for P0 offline demo.",
            file=sys.stderr,
        )
        return 2

    import torch

    torch.manual_seed(args.seed)
    samples, meta = load_chip_manifest(args.manifest_json)
    splits = assign_spatial_splits(
        chips_to_site_records(samples),
        holdout_countries={"India"},
        seed=f"unet-{args.seed}",
    )
    verify_no_spatial_leakage(splits)
    site_to_split = {
        (r.site_id, r.block_key): name for name, recs in splits.items() for r in recs
    }
    by_key: dict[str, list] = {k: [] for k in splits}
    for s in samples:
        by_key[site_to_split[(s.site_id, s.block_key)]].append(s)

    if not by_key["train"]:
        print("Training split is empty after spatial block splitting.", file=sys.stderr)
        return 1

    norm_stats = fit_channel_normalization(by_key["train"])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = build_compact_unet_6band(in_channels=6, base_channels=args.base_channels).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    criterion = build_torch_dice_bce_loss(pos_weight=args.pos_weight, dice_weight=0.5)

    for _epoch in range(args.epochs):
        model.train()
        for sample in by_key["train"]:
            x_np = apply_channel_normalization(sample.stack, norm_stats)
            x_np = x_np.copy()
            x_np[~torch.isfinite(torch.from_numpy(x_np)).numpy()] = 0.0
            x = torch.from_numpy(x_np).unsqueeze(0).to(device)
            y = torch.from_numpy(sample.label_mask.astype("float32")).unsqueeze(0).unsqueeze(0).to(device)
            vm = torch.from_numpy(sample.valid_mask.astype("float32")).unsqueeze(0).unsqueeze(0).to(device)
            optimizer.zero_grad()
            loss = criterion(model(x), y, vm)
            loss.backward()
            optimizer.step()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = args.output_dir / "compact_unet_6band.pt"
    torch.save(model.state_dict(), ckpt_path)
    sha = hashlib.sha256(ckpt_path.read_bytes()).hexdigest()

    out_manifest = {
        "model_id": "compact-unet-6band",
        "version": f"unet-seed{args.seed}",
        "status": "trained_unvalidated",
        "architecture": "compact-unet-6band",
        "base_channels": args.base_channels,
        "input_bands": list(CANONICAL_BAND_ORDER),
        "preprocessing_contract": PREPROCESSING_CONTRACT,
        "normalization": norm_stats,
        "threshold": 0.5,
        "calibrated": False,
        "training_dataset_id": meta.get("dataset_id"),
        "training_data_origin": meta.get("data_origin"),
        "license": meta.get("license"),
        "seed": args.seed,
        "split_counts": {k: len(v) for k, v in by_key.items()},
        "india_holdout_evaluated": False,
        "checkpoint_sha256": sha,
    }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(out_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(out_manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
