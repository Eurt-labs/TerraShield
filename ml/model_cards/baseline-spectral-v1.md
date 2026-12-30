# Model Card: `spectral-baseline-screen` (`baseline-v1`)

- **Model type:** Deterministic physics-based spectral threshold screening (NOT a trained neural network).
- **Is trained model:** `false`
- **Probability calibrated:** `false`
- **Purpose:** Transparent P0 baseline candidate screening for exposed-surface expansion (`mine_candidate`) and vegetation decline (`forest_disturbance`) from matched-season Sentinel-2 L2A reflectance composites.
- **Inputs:** 6 aligned surface reflectance bands (`B02`, `B03`, `B04`, `B08`, `B11`, `B12`) scaled via STAC `raster:bands` metadata (`scale`, `offset`, `nodata`) + `SCL` validity mask.
- **Effective grid resolution:** 20 m common projected grid (SWIR bands native 20 m; RGB/NIR native 10 m resampled bilinear).
- **Thresholds:** Versioned illustrative defaults in `configs/thresholds.yaml` (`baseline-v1`).
- **Evaluation status:** **NOT evaluated on independent real-world Indian holdout labels.** Synthetic unit tests verify math and masking logic only; do NOT cite precision/recall/F1 as real-world accuracy.
- **Known failure modes / confounders:** Agricultural harvest, seasonal fallow, drought, fire, construction, bare rock, quarries, river sandbars, residual cloud/shadow haze, mixed 20 m pixels.
- **Intended use:** Human-reviewed environmental change screening and triage.
- **Prohibited / non-intended use:** Automated crime accusations, legal adjudication, enforcement notices, or engineering design.
- **Future upgrade path:** Compact 6-band multispectral U-Net (`ml/infer/base.py:MineSegmentation` interface) trained only on licensed datasets with spatial-block splits and independent Indian holdout.
