# Model Card: `spectral-forest-baseline` (`forest-baseline-v1`)

- **Model type:** Deterministic vegetation-index decline baseline with optional prior forest mask and multi-epoch persistence check (NOT a trained Siamese neural network).
- **Is trained model:** `false`
- **Probability calibrated:** `false`
- **Inputs:** 6 aligned Sentinel-2 L2A surface reflectance bands (`B02`, `B03`, `B04`, `B08`, `B11`, `B12`) scaled from metadata + `SCL` validity mask + optional nearest-neighbor `prior_forest_mask` + optional follow-up matched-season epochs.
- **Effective grid resolution:** 20 m common projected grid (RGB/NIR native 10 m; SWIR native 20 m).
- **Persistence logic:** Distinguishes `single_pair_unavailable`, `insufficient_coverage`, `persistent_disturbance`, and `transient_or_recovered` via `geospatial/indices/temporal.py`.
- **Evaluation status:** Verified on bundled `synthetic_demo` fixture (`synth-forest-persistence-demo`) only. **Real-world Indian forest holdout accuracy is NOT evaluated (`null`).**
- **Known confounders:** Agricultural harvest, plantation cycles, drought, fire, phenology/seasonality mismatch, cloud shadow, and static/outdated forest masks.
- **Intended use:** Human-reviewed vegetation disturbance screening and monitoring triage.
- **Prohibited use:** Automated accusations of illegal deforestation or unverified recovery closure.
