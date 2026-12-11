# LatentLap Energy ML Model Report

## 1. Architecture Overview

The Energy ML pipeline (`energy/`) trains and evaluates two independent regression models to predict `estimated_recoverable_energy_kj`:

1. **Random Forest Regressor** (`sklearn.ensemble.RandomForestRegressor`)
2. **XGBoost Regressor** (`xgboost.XGBRegressor`)

Each model is wrapped in a scikit-learn `Pipeline` with a `ColumnTransformer` preprocessing step:
- Numeric features: median imputation (`SimpleImputer`) + standardization (`StandardScaler`)
- Categorical features (`session_type`, `circuit`, `team`): most-frequent imputation + `OneHotEncoder(handle_unknown="ignore")`

Fault isolation ensures that if one model fails to train or load, the other remains fully operational.

---

## 2. Scientific Interpretation

- **What the target is:** `estimated_recoverable_energy_kj` is a physics-derived proxy calculated from observable braking deceleration under explicit vehicle mass and recovery-efficiency assumptions.
- **What the models learn:** They learn the mapping from lap-level driving dynamics, track characteristics, drivetrain usage, and weather context to the physics-derived recoverable energy proxy.
- **What the models do NOT learn:** They do **not** learn proprietary Formula 1 team battery strategies, true battery SoC, or hidden MGU-K electrical recovery measurements, because those signals are absent from public FastF1 telemetry.

---

## 3. Model Artifacts & Metrics

When trained via `python scripts/train_energy_models.py` or the **Energy Estimation** dashboard tab, artifacts are saved under `models/energy/`:

- `random_forest_model.joblib`
- `xgboost_model.joblib`
- `preprocessor.joblib`
- `feature_list.json`
- `metrics.json` (MAE, MSE, RMSE, R², train/test sample counts, baselines)
- `model_metadata.json` (model version, UTC training timestamp, seasons/circuits covered)
- `evaluation_predictions.parquet` (held-out test predictions & residuals)

If no models have been trained yet, LatentLap displays both models as `Untrained` and never fabricates accuracy metrics or predictions.

---

## 4. Reproducible CLI Workflow

```powershell
# 1. Discover compatible seasons and events (no download)
python scripts/collect_f1_data.py --discover-only --seasons 2024 2025

# 2. Collect historical FastF1 telemetry incrementally
python scripts/collect_f1_data.py --seasons 2024 2025 --sessions Q R --max-laps 1

# 3. Train Random Forest and XGBoost models
python scripts/train_energy_models.py --rebuild-features

# 4. Inspect saved evaluation metrics
python scripts/evaluate_energy_models.py
```
