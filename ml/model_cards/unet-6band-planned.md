# Model Card: `compact-unet-6band` & `siamese-change-unet` (Planned P1 — Not Trained)

- **Status:** Architecture & training CLI implemented (`ml/infer/mine_unet.py`, `ml/train/train_mine_unet.py`); **NO checkpoint trained or bundled**.
- **Dependencies:** Requires optional PyTorch (`TORCH_AVAILABLE=False` in current offline CPU environment).
- **Proposed training dataset:** Jasansky et al. (2024), Zenodo `14195737` (not yet downloaded; verify CC BY-SA 4.0 and match scene dates to annotation period).
- **Input contract:** `sentinel2-l2a-6band-scaled-reflectance-20m` (`["B02","B03","B04","B08","B11","B12"]`).
- **Splits:** Spatial-block splitting via `ml/splits/spatial.py` + `verify_no_spatial_leakage()` before chipping; isolated Indian holdout.
- **Loss & safety:** Masked Dice + weighted BCE loss; `torch.load(..., weights_only=True)` after mandatory SHA-256 verification.
- **Evaluation status:** **Not trained / Not evaluated** (`precision: null`, `recall: null`, `f1: null`, `iou: null`).
