# ML Training Boundary (P1 Optional)

Future compact 6-band multispectral U-Net / Siamese change-detection training scripts.
Mandatory requirements:
- Spatial-block splits via `ml/splits/spatial.py` before chipping (zero site leakage).
- Separate geographically independent Indian holdout untouched during training/tuning.
- Loss: Dice + weighted BCE or focal loss; hard negatives included.
- Emit checksummed manifests matching `ml/checkpoints/manifest.example.json`.
- Never execute untrusted serialized checkpoint code.
