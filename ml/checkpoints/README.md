# Model Checkpoints (Manifest Only)

No trained neural network checkpoint (e.g., multispectral U-Net or Siamese change detector)
is bundled in this repository. Large binary weights are excluded via `.gitignore`.

For the P0 offline MVP, TerraShield runs the transparent, deterministic spectral-index
screening baseline (`spectral-baseline-screen`, version `baseline-v1`), explicitly labeled
`is_trained_model: false` and `calibrated: false`.

See `manifest.example.json` for the expected metadata schema before registering any future
externally trained and verified checkpoint. Never load untrusted serialized checkpoint files.
