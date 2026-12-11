"""energy/evaluate.py — Evaluation metrics, baseline comparison, and feature importance."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from energy.model_utils import load_evaluation_artifacts, load_model_artifact


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute MAE, MSE, RMSE, and R² cleanly."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(y_t, y_p))
    mse = float(mean_squared_error(y_t, y_p))
    rmse = float(np.sqrt(mse))
    r2 = float(r2_score(y_t, y_p)) if len(y_t) >= 2 and np.std(y_t) > 0 else 0.0
    return {
        "mae": round(mae, 4),
        "mse": round(mse, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
        "n_samples": int(len(y_t)),
    }


def extract_feature_importances(
    pipeline: Any,
    top_n: int = 20,
) -> pd.DataFrame:
    """Extract feature importances from a fitted sklearn Pipeline(preprocessor, regressor)."""
    if pipeline is None:
        return pd.DataFrame(columns=["feature", "importance"])

    try:
        preprocessor = pipeline.named_steps.get("preprocessor")
        model = pipeline.named_steps.get("model")
        if model is None or not hasattr(model, "feature_importances_"):
            return pd.DataFrame(columns=["feature", "importance"])

        importances = np.asarray(model.feature_importances_, dtype=float)
        if preprocessor is not None and hasattr(preprocessor, "get_feature_names_out"):
            names = list(preprocessor.get_feature_names_out())
        else:
            names = [f"feature_{i}" for i in range(len(importances))]

        clean_names = [n.replace("num__", "").replace("cat__", "") for n in names]
        df = pd.DataFrame({"feature": clean_names[: len(importances)], "importance": importances})
        df = df.sort_values("importance", ascending=False).head(top_n).reset_index(drop=True)
        return df
    except Exception:
        return pd.DataFrame(columns=["feature", "importance"])


def evaluate_saved_models(models_dir: str | None = None) -> dict[str, Any]:
    """Load saved evaluation artifacts and summarize model + baseline comparison."""
    artifacts = load_evaluation_artifacts(models_dir=models_dir)
    metrics = artifacts.get("metrics", {})
    metadata = artifacts.get("metadata", {})
    preds_df = artifacts.get("predictions_df", pd.DataFrame())
    status = artifacts.get("status", {})

    importances: dict[str, list[dict[str, Any]]] = {}
    for model_key in ("random_forest", "xgboost"):
        pipe = load_model_artifact(model_key, models_dir=models_dir)
        if pipe is not None:
            imp_df = extract_feature_importances(pipe, top_n=15)
            importances[model_key] = imp_df.to_dict(orient="records")
        else:
            importances[model_key] = []

    return {
        "status": status,
        "metrics": metrics,
        "metadata": metadata,
        "predictions_df": preds_df,
        "feature_importances": importances,
    }
