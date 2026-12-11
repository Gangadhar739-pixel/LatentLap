"""energy/predict.py — Inference wrapper for trained Random Forest & XGBoost energy models."""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from energy.model_utils import load_json, load_model_artifact, ENERGY_MODELS_DIR
from energy.preprocessing import prepare_feature_matrix


def predict_lap_energy(
    features_df: pd.DataFrame,
    model_names: list[str] | None = None,
    models_dir: str | None = None,
) -> dict[str, Any]:
    """Run prediction on one or more lap feature rows using trained ML models.

    Never fabricates predictions if a model is untrained or missing.
    Returns ``{predictions: {model_name: np.ndarray | None}, errors: {...}, feature_columns: [...]}``.
    """
    if features_df is None or features_df.empty:
        raise ValueError("Input features DataFrame is empty.")

    target_models = model_names or ["random_forest", "xgboost"]
    base_dir = models_dir or ENERGY_MODELS_DIR
    feat_schema = load_json(os.path.join(base_dir, "feature_list.json"), default={}) or {}
    feature_cols = feat_schema.get("all_features")

    X = prepare_feature_matrix(features_df, feature_columns=feature_cols)

    predictions: dict[str, np.ndarray | None] = {}
    errors: dict[str, str] = {}

    for name in target_models:
        pipe = load_model_artifact(name, models_dir=models_dir)
        if pipe is None:
            predictions[name] = None
            errors[name] = (
                f"Model '{name}' is not trained yet. Run "
                "`python scripts/train_energy_models.py` or train from the Energy Estimation page."
            )
            continue
        try:
            preds = np.asarray(pipe.predict(X), dtype=float)
            predictions[name] = np.maximum(0.0, preds)
        except Exception as exc:
            predictions[name] = None
            errors[name] = f"{type(exc).__name__}: {exc}"

    return {
        "predictions": predictions,
        "errors": errors,
        "feature_columns": feature_cols or list(X.columns),
    }
