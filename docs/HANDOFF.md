# TerraShield 2.0 — Engineering Handoff

**Date:** 30 December 2026  
**Role Completed:** AI/ML Engineer (`v0.3.0-ml`, following Geospatial `v0.2.0-geospatial` & Lead Architect `v0.1.0-foundation`)  
**Repository:** `https://github.com/Eurt-labs/TerraShield.git` (`main`)  
**Commit Chain:** `81024d5` → `8fa88e0` (`v0.1.0-foundation`) → `38a4193` (`v0.2.0-geospatial`) → `731618d` / `7f2bbdf` (`v0.3.0-ml`)  

> **Mandatory Truthfulness Rule:** No external labeled dataset is downloaded yet, **no trained
> neural or linear checkpoint is bundled**, `is_trained_model: false` / `calibrated: false` for
> active P0 baselines, and **no real-world Indian holdout accuracy metrics exist (`null`)**.
> Outputs in `ml/evaluate/latest_synthetic_verification.json` are strictly
> `synthetic_code_verification_only` on bundled `synthetic_demo` fixtures.

---

## 1. Completed Functionality

### AI/ML Phase (`v0.3.0-ml`)
1. **Researched dataset catalog & safe loaders (`ml/datasets/`):**
   - `catalog.py`: structured metadata for 8 researched public datasets (`JASANSKY-2024`, `MAUS-2022`,
     `TANG-2023`, `HANSEN-GFC-2025`, `DYNAMIC-WORLD-V1`, `ESA-WORLDCOVER-2021`, `UKRAINE-FOREST-CD`,
     `S2-L2A-EARTHSEARCH`); all marked `is_legal_boundary=False`, `downloaded=False`, and model-derived
     products (`DYNAMIC-WORLD-V1`) explicitly barred as independent ground truth.
   - `loader.py`: `ChipSample`, `BenchmarkPair`, `load_chip_manifest()` (`allow_pickle=False`, strict
     provenance & contract checks), `fit_channel_normalization()` (train-split valid pixels only),
     `apply_channel_normalization()`, and `load_synthetic_benchmark_pairs()` (with nearest-neighbor
     label alignment from source 20×20 grid to snapped `TargetGrid`).
2. **Spatial-block splitting & leakage guard (`ml/splits/spatial.py`):**
   - Added `verify_no_spatial_leakage()` checking shared `block_key`, shared `site_id`, and
     overlapping bounding boxes across `train`/`val`/`test`/`india_holdout`.
   - Added deterministic SHA-256 `save_split_manifest()`.
3. **Model interfaces, baselines, optional U-Net & unified pipeline (`ml/infer/`):**
   - `base.py`: preserved `MineSegmentation` & `SpectralBaselineAdapter`; added
     `ForestDisturbanceDetector`, `ForestBaselineAdapter` (optional `prior_forest_mask` + multi-epoch
     persistence), and `load_verified_checkpoint_manifest()` (verifies band order, preprocessing contract,
     and SHA-256 before loading).
   - `linear_baseline.py`: safe pure-NumPy 11-feature regularized logistic adapter
     (`NumpyLogisticMineAdapter`, zero extra deps, zero pickle, `contraction_mask` tracked separately).
   - `mine_unet.py`: optional PyTorch `build_compact_unet_6band()`, `build_siamese_change_unet()`,
     Hann-blended `sliding_window_blend_2d()`, and `UNetMineSegmentationAdapter` (graceful
     `TORCH_AVAILABLE=False` import guard; loads weights with `weights_only=True` only).
   - `pipeline.py`: unified `InferencePipeline` combining screening, `insufficient_coverage` gating
     (`< 50%`), UTM/geodesic polygonization, individual polygon parts, and full provenance envelopes.
4. **Training scripts & masked losses (`ml/train/`):**
   - `losses.py`: NumPy masked BCE/Dice losses + PyTorch Dice+weighted-BCE factory.
   - `train_linear_baseline.py`: reproducible CPU trainer (zero pickle, spatial split before norm,
     val-only threshold calibration, SHA-256 `.npz` + manifest writer).
   - `train_mine_unet.py`: reproducible PyTorch CLI trainer (requires licensed manifest, never fabricates
     data, exits politely with status 2 when PyTorch is absent).
5. **Evaluation metrics, calibration & synthetic benchmark (`ml/evaluate/`):**
   - `metrics.py`: rank-aware `compute_binary_segmentation_metrics()` (supports 1D val arrays and 2D
     rasters), `compute_expected_calibration_error()` (ECE + Brier + bins),
     `calibrate_threshold_on_val()`, and `evaluate_scene_collection()` (micro/macro + provenance).
   - `run_benchmark.py` → `latest_synthetic_verification.json` (`real_world_accuracy_evaluated: false`,
     `india_holdout.evaluated: false`).
6. **Model cards & tests:** Added `ml/model_cards/forest-baseline-v1.md`,
   `ml/model_cards/unet-6band-planned.md`, and `tests/test_ml_pipeline.py` (30 total pytest tests).

### Prior Completed Phases
- **`v0.2.0-geospatial` (`38a4193`):** STAC `fetch_window()` / `/vsicurl/` COG reads, retry/SSRF guards,
  `DatasetCacheManager`, `DatasetManager`, windowed compositing, L1C/L2A refusal, COG export,
  multi-epoch temporal persistence, geodesic area cross-check, receptor overlays, quality PNG + MapLibre
  bounds, 3 `synthetic_demo` fixtures (`55.2 KB`), and `scripts/fetch_singrauli_demo.py --download`.
- **`v0.1.0-foundation` (`8fa88e0`):** FastAPI modular monolith (`32 paths / 37 HTTP operations`),
  SQLite WAL schema + `001_initial_sqlite.sql` + target `002_postgis_target.sql`, `docs/openapi.json`,
  evidence bundler + duplicate/traversal guards + `verify_cli.py`, hash-chained audit log, deterministic
  restoration engine, React 19 + Vite shell (`apps/web/`), `uv.lock`, `package-lock.json`, CI, and docs.

---

## 2. Files Created & Modified in ML Phase (`38a4193..HEAD`)

### Created Files
- `ml/datasets/catalog.py`, `ml/datasets/loader.py`
- `ml/infer/linear_baseline.py`, `ml/infer/mine_unet.py`, `ml/infer/pipeline.py`
- `ml/train/losses.py`, `ml/train/train_linear_baseline.py`, `ml/train/train_mine_unet.py`
- `ml/evaluate/run_benchmark.py`, `ml/evaluate/latest_synthetic_verification.json`
- `ml/model_cards/forest-baseline-v1.md`, `ml/model_cards/unet-6band-planned.md`
- `tests/test_ml_pipeline.py`

### Modified Files
- `ml/splits/spatial.py` — `bbox` field, `verify_no_spatial_leakage()`, `save_split_manifest()`
- `ml/infer/base.py` — `ForestDisturbanceDetector`, `ForestBaselineAdapter`, `load_verified_checkpoint_manifest()`
- `ml/evaluate/metrics.py` — rank-aware `cc_label`, ECE, val threshold calibration, collection aggregation
- `ml/train/train_mine_unet.py` — replaced unnecessary round-trip `torch.isfinite(torch.from_numpy(...))` with `np.where(np.isfinite(...))` and verified CLI `--help` + exit code `2` when PyTorch is absent
- `README.md`, `CHANGELOG.md`, `docs/api-contract.md`, `docs/model-card.md`, `docs/evaluation.md`, `docs/HANDOFF.md`

---

## 3. Dependencies & Environment

- **No new packages were added in `v0.3.0-ml`.**
- Installed in `.venv` (Python `3.12.14`, `uv 0.12.7`): `numpy==2.6.0`, `scipy==1.18.1`,
  `rasterio==1.5.2`, `shapely==2.2.0`, `pyproj==3.8.0`, `fastapi==0.170.6`, `pytest==9.2.0`,
  `ruff==0.17.8`. Optional **`scikit-learn`**, **`torch`**, and **`torchgeo`** are **not installed**
  (handled gracefully behind runtime guards).
- Secrets/restricted data: zero `.env`, keys, DBs, checkpoints, or `data/{raw,processed,runtime,exports}/*`
  content files tracked.

---

## 4. Verification Results

See [`docs/evaluation.md`](evaluation.md):
- **Ruff:** `All checks passed!` (exit 0)
- **Pytest:** **30 passed, 3 warnings in 5.40s** (0 warnings inside `geospatial/` and `ml/`)
- **Synthetic benchmark (`ml/evaluate/run_benchmark.py`):**
  - `spectral-baseline-screen` (`synthetic_demo` raw pre-MMU): `toy-grid-demo` micro F1 = `0.80` (`TP=4, FP=2, FN=0`), `synth-hard-negative-demo` `FP=0`.
  - `spectral-forest-baseline` (`synthetic_demo`): `synth-forest-persistence-demo` F1 = `1.00` (`TP=13, FP=0, FN=0`, `persistent_disturbance`: `9` persistent / `4` transient).
  - **`real_world_accuracy_evaluated: false`**, **`india_holdout.evaluated: false`**.

---

## 5. Unresolved Issues & Known Limitations

1. **No real-world training or Indian holdout evaluation:** Active baselines are uncalibrated spectral
   heuristics (`is_trained_model: false`). PyTorch/GPU and real licensed labels (e.g., Jasansky et al.
   2024, Zenodo `14195737`) are not present in this offline sandbox.
2. **No real cached satellite imagery yet:** All bundled scenes under `data/demo/` are `synthetic_demo`;
   run `scripts/fetch_singrauli_demo.py --dry-run` / `--download` outside the offline sandbox.
3. **API pipeline integration pending:** `services/api/app/services/pipeline.py` still calls
   `SpectralBaselineAdapter` / `screen_forest_disturbance` directly and can be updated to adopt
   `InferencePipeline`, `evaluate_temporal_persistence()`, `evaluate_receptor_overlays()`,
   `render_quality_png()`, and `transform_geometry_crs()` (clearing the last Shapely warning at line 201).
4. **Frontend UI & dev-only npm advisories:** `apps/web/src/features/` screens (MapLibre swipe map,
   case detail/review drawer, evidence export/verify UI, MCDA comparison, recovery task board, Recharts
   monitoring timeline) and expanded `types.ts` remain for the frontend agent. Prod `npm audit --omit=dev`
   is 0 vulnerabilities; full `npm audit` has 5 dev-only advisories (`vitest`/`jsdom`) and `recharts@2.15.4`
   deprecation notice.
5. **Infra & licensing:** `docker-compose.yml` and `002_postgis_target.sql` untested locally;
   `LICENSE` pending team decision; external guidance sources are `metadata_only_pending_specialist_review`.

---

## 6. Instructions for the Next Coding Agents

1. **Read first:** [`AGENTS.md`](../AGENTS.md), [`docs/TerraShield_Master_Coding_Agent_Prompt.md`](TerraShield_Master_Coding_Agent_Prompt.md), [`docs/implementation-roadmap.md`](implementation-roadmap.md), and this file.
2. **Recommended next tasks:**
   - **API / Backend / Evidence agent:** Wire `ml/infer/pipeline.py:InferencePipeline`, `evaluate_temporal_persistence()`, `evaluate_receptor_overlays()`, `render_quality_png()`, and `compute_image_overlay_bounds_wgs84()` into `services/api/app/services/pipeline.py`, replace `shapely.ops.transform` at line 201 with `transform_geometry_crs()`, and confirm `docs/openapi.json` stays synced.
   - **Frontend agent:** Expand `apps/web/src/api/types.ts` and `client.ts` against `docs/openapi.json`, then implement MapLibre GL JS swipe/layers (`features/map/`), case detail & review panel (`features/cases/`), recommendations & MCDA table (`features/recommendations/`), and recovery/monitoring charts (`features/recovery/`).
   - **ML follow-up (with network + optional GPU):** Verify CC BY-SA 4.0 terms for Jasansky et al. (2024), pair labels with matched Sentinel-2 L2A scenes via `scripts/fetch_singrauli_demo.py` / `ml/datasets/loader.py`, run `ml/train/train_linear_baseline.py` or `ml/train/train_mine_unet.py`, and report measured holdout metrics (plus ECE) in `docs/evaluation.md` without overwriting `not_evaluated` until actually measured.
   - **Restoration / QA agent:** Expand specialist-review checklists, run offline end-to-end tests, and review dev-only npm advisory upgrades.
3. **Verification commands:**
   ```bash
   uv run ruff check services geospatial ml restoration evidence scripts tests
   uv run pytest -v
   uv run python ml/evaluate/run_benchmark.py
   uv run python scripts/export_openapi.py
   # Frontend (use npm.cmd on Windows PowerShell if npm.ps1 is blocked):
   cd apps/web && npm run typecheck && npm test && npm run build
   ```
