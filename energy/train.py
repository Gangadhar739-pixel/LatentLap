"""energy/train.py — Training Random Forest & XGBoost energy estimation models.

CRITICAL SCIENTIFIC NOTE:
The models learn to predict ``estimated_recoverable_energy_kj``, a physics-derived
proxy computed in ``energy/energy_calculator.py`` from observable braking telemetry
under explicit vehicle mass and recovery-efficiency assumptions.
FastF1 does not publish true battery state-of-charge or exact MGU-K electrical
recovery, so these models do NOT learn private F1 team battery strategies.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold, RandomizedSearchCV
from sklearn.pipeline import Pipeline

from energy.data_collector import load_processed_features
from energy.evaluate import compute_regression_metrics, extract_feature_importances
from energy.feature_engineering import TARGET_COLUMN
from energy.model_utils import (
    ENERGY_MODELS_DIR,
    ensure_models_dir,
    save_json,
    save_model_artifact,
)
from energy.preprocessing import (
    build_preprocessor,
    clean_feature_dataset,
    grouped_train_test_split,
    prepare_feature_matrix,
    select_usable_features,
)

MODEL_VERSION = "1.0.0"


def _build_rf_estimator(random_state: int = 42) -> RandomForestRegressor:
    return RandomForestRegressor(
        n_estimators=250,
        max_depth=14,
        min_samples_leaf=2,
        random_state=random_state,
        n_jobs=-1,
    )


def _build_xgb_estimator(random_state: int = 42):
    from xgboost import XGBRegressor

    return XGBRegressor(
        n_estimators=250,
        max_depth=5,
        learning_rate=0.06,
        subsample=0.85,
        colsample_bytree=0.85,
        objective="reg:squarederror",
        random_state=random_state,
        n_jobs=-1,
    )


def _fit_with_optional_tuning(
    model_key: str,
    preprocessor,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    groups_train: pd.Series,
    tune: bool = True,
    random_state: int = 42,
) -> tuple[Pipeline, dict[str, Any]]:
    base_est = (
        _build_rf_estimator(random_state=random_state)
        if model_key == "random_forest"
        else _build_xgb_estimator(random_state=random_state)
    )
    pipe = Pipeline([("preprocessor", preprocessor), ("model", base_est)])

    n_groups = int(groups_train.nunique())
    if not tune or len(X_train) < 25 or n_groups < 3:
        pipe.fit(X_train, y_train)
        return pipe, {"tuned": False, "best_params": base_est.get_params()}

    n_splits = min(3, n_groups)
    cv = GroupKFold(n_splits=n_splits)

    if model_key == "random_forest":
        param_dist = {
            "model__n_estimators": [150, 250, 350],
            "model__max_depth": [8, 12, 16, None],
            "model__min_samples_leaf": [1, 2, 4],
            "model__max_features": ["sqrt", 0.7, 1.0],
        }
    else:
        param_dist = {
            "model__n_estimators": [150, 250, 350],
            "model__max_depth": [3, 5, 7],
            "model__learning_rate": [0.03, 0.06, 0.1],
            "model__subsample": [0.8, 0.9, 1.0],
            "model__colsample_bytree": [0.75, 0.9, 1.0],
        }

    search = RandomizedSearchCV(
        estimator=pipe,
        param_distributions=param_dist,
        n_iter=6,
        scoring="neg_mean_absolute_error",
        cv=cv,
        random_state=random_state,
        n_jobs=-1,
    )
    search.fit(X_train, y_train, groups=groups_train)
    return search.best_estimator_, {"tuned": True, "best_params": search.best_params_}


def train_energy_models(
    dataset: pd.DataFrame | None = None,
    models_dir: str | None = None,
    group_col: str = "event_id",
    test_size: float = 0.25,
    tune: bool = True,
    random_state: int = 42,
    simulate_failure: str | None = None,
) -> dict[str, Any]:
    """Train Random Forest and XGBoost models, evaluate against physics baseline, and persist artifacts."""
    out_dir = ensure_models_dir(models_dir or ENERGY_MODELS_DIR)

    raw_df = dataset if dataset is not None else load_processed_features()
    if raw_df is None or raw_df.empty:
        raise ValueError(
            "No processed lap feature dataset available for training. "
            "Collect telemetry or build features first."
        )

    clean_df = clean_feature_dataset(raw_df)
    if len(clean_df) < 6:
        raise ValueError(
            f"Insufficient cleaned lap samples ({len(clean_df)}) for training; need at least 6."
        )

    usable_num, usable_cat = select_usable_features(clean_df)
    feature_columns = usable_num + usable_cat

    train_df, test_df, split_strategy = grouped_train_test_split(
        clean_df, group_col=group_col, test_size=test_size, random_state=random_state
    )

    X_train = prepare_feature_matrix(train_df, feature_columns)
    y_train = train_df[TARGET_COLUMN].to_numpy(dtype=float)
    X_test = prepare_feature_matrix(test_df, feature_columns)
    y_test = test_df[TARGET_COLUMN].to_numpy(dtype=float)

    groups_train = train_df[group_col] if group_col in train_df.columns else train_df["event_id"]

    # Fit and save standalone preprocessor artifact
    standalone_preprocessor = build_preprocessor(usable_num, usable_cat)
    standalone_preprocessor.fit(X_train)
    joblib.dump(standalone_preprocessor, os.path.join(out_dir, "preprocessor.joblib"))

    # Save feature schema
    feature_payload = {
        "target": TARGET_COLUMN,
        "numeric_features": usable_num,
        "categorical_features": usable_cat,
        "all_features": feature_columns,
    }
    save_json(feature_payload, os.path.join(out_dir, "feature_list.json"))

    # Baselines on test split
    baselines: dict[str, Any] = {}
    mean_pred = np.full_like(y_test, float(np.mean(y_train)))
    baselines["mean_baseline"] = compute_regression_metrics(y_test, mean_pred)

    if "physics_baseline_macro_kj" in test_df.columns and test_df["physics_baseline_macro_kj"].notna().all():
        phys_pred = test_df["physics_baseline_macro_kj"].to_numpy(dtype=float)
        baselines["physics_baseline"] = compute_regression_metrics(y_test, phys_pred)
    else:
        phys_pred = mean_pred
        baselines["physics_baseline"] = baselines["mean_baseline"]

    eval_cols = [c for c in ("lap_id", "event_id", "season", "circuit", "session_type", "driver", "team", "lap_number") if c in test_df.columns]
    eval_preds_df = test_df[eval_cols].copy()
    eval_preds_df["actual_estimated_recoverable_energy_kj"] = y_test
    eval_preds_df["physics_baseline_pred_kj"] = phys_pred

    model_metrics: dict[str, Any] = {}
    model_meta: dict[str, Any] = {}
    feature_importances: dict[str, Any] = {}

    for model_key in ("random_forest", "xgboost"):
        try:
            if simulate_failure == model_key:
                raise RuntimeError(f"Simulated failure for {model_key}")
            pre = build_preprocessor(usable_num, usable_cat)
            fitted_pipe, fit_info = _fit_with_optional_tuning(
                model_key=model_key,
                preprocessor=pre,
                X_train=X_train,
                y_train=y_train,
                groups_train=groups_train,
                tune=tune,
                random_state=random_state,
            )
            preds = fitted_pipe.predict(X_test)
            save_model_artifact(fitted_pipe, model_key, models_dir=out_dir)

            metrics = compute_regression_metrics(y_test, preds)
            model_metrics[model_key] = metrics
            model_meta[model_key] = {
                "status": "trained",
                "tuned": fit_info["tuned"],
                "best_params": {k: str(v) for k, v in fit_info["best_params"].items()},
            }
            eval_preds_df[f"{model_key}_pred_kj"] = preds
            eval_preds_df[f"{model_key}_error_kj"] = preds - y_test
            feature_importances[model_key] = extract_feature_importances(fitted_pipe, top_n=20).to_dict(orient="records")
        except Exception as exc:
            model_meta[model_key] = {
                "status": "failed",
                "error": f"{type(exc).__name__}: {exc}",
            }

    if not model_metrics:
        raise RuntimeError("Both Random Forest and XGBoost failed to train.")

    eval_preds_df.to_parquet(os.path.join(out_dir, "evaluation_predictions.parquet"), index=False)

    trained_at = datetime.now(timezone.utc).isoformat()
    metrics_payload = {
        "target": TARGET_COLUMN,
        "validation_approach": split_strategy,
        "train_samples": int(len(train_df)),
        "test_samples": int(len(test_df)),
        "models": model_metrics,
        "baselines": baselines,
        "feature_importances": feature_importances,
    }
    save_json(metrics_payload, os.path.join(out_dir, "metrics.json"))

    metadata_payload = {
        "model_version": MODEL_VERSION,
        "trained_at": trained_at,
        "target": TARGET_COLUMN,
        "target_note": "Physics-derived proxy from observable braking telemetry; not measured F1 battery recovery.",
        "validation_approach": split_strategy,
        "train_samples": int(len(train_df)),
        "test_samples": int(len(test_df)),
        "seasons_in_dataset": sorted(clean_df["season"].dropna().astype(int).unique().tolist()),
        "circuits_in_dataset": sorted(clean_df["circuit"].dropna().astype(str).unique().tolist()),
        "models": model_meta,
    }
    save_json(metadata_payload, os.path.join(out_dir, "model_metadata.json"))

    return {
        "metrics": metrics_payload,
        "metadata": metadata_payload,
        "predictions_df": eval_preds_df,
    }
