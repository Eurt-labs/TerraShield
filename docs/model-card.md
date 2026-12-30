# Model Card — TerraShield 2.0

See detailed baseline card at [`ml/model_cards/baseline-spectral-v1.md`](../ml/model_cards/baseline-spectral-v1.md).

## Summary
- **Active P0 detector:** `spectral-baseline-screen` (`baseline-v1`) — deterministic spectral index threshold heuristic (`NDVI`, `NBR`, `BSI`, `MNDWI`).
- **Trained ML model bundled?** **NO** (`is_trained_model: false`, `calibrated: false`).
- **Neural interface ready:** `ml/infer/base.py:MineSegmentation`.
- **Evaluation status:** Unit-tested on synthetic fixtures only. **Real-world Indian holdout accuracy is NOT evaluated yet.**
- **Forest screening:** Prior vegetation NDVI proxy + NDVI/NBR decline (`spectral-forest-baseline-v1`). Persistence requires multi-epoch acquisitions beyond a single before/after pair.
