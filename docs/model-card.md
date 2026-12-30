# Model Card — TerraShield 2.0 Index

Detailed per-model cards live under [`ml/model_cards/`](../ml/model_cards/):
- [`baseline-spectral-v1.md`](../ml/model_cards/baseline-spectral-v1.md) — **Active P0 mine-candidate screening baseline** (`is_trained_model: false`, `calibrated: false`)
- [`forest-baseline-v1.md`](../ml/model_cards/forest-baseline-v1.md) — **Active P0 forest-disturbance baseline** with optional `prior_forest_mask` + multi-epoch persistence (`is_trained_model: false`, `calibrated: false`)
- [`unet-6band-planned.md`](../ml/model_cards/unet-6band-planned.md) — **Optional P1 PyTorch U-Net & Siamese change detector** (code ready; **no checkpoint trained or bundled**)

Also implemented for CPU experimentation without extra dependencies:
- **`ml/infer/linear_baseline.py` (`NumpyLogisticMineAdapter`)** & **`ml/train/train_linear_baseline.py`** — safe `.npz` + SHA-256 manifest L2-logistic 11-feature classifier (zero pickle, train-only normalization, val-only threshold calibration). **No trained weights are committed in git.**

## Real-World Holdout Evaluation Status
**Not evaluated.** No independent labeled Indian holdout dataset has been downloaded or annotated yet.
See [`docs/evaluation.md`](evaluation.md) and [`ml/evaluate/latest_synthetic_verification.json`](../ml/evaluate/latest_synthetic_verification.json)
(explicitly tagged `synthetic_code_verification_only`).
