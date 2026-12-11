"""energy/model_utils.py — Artifact persistence, loading, and status checks for energy ML models."""

from __future__ import annotations

import json
import os
from typing import Any

import joblib
import pandas as pd

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENERGY_MODELS_DIR = os.path.join(ROOT_DIR, "models", "energy")

RF_MODEL_PATH = os.path.join(ENERGY_MODELS_DIR, "random_forest_model.joblib")
XGB_MODEL_PATH = os.path.join(ENERGY_MODELS_DIR, "xgboost_model.joblib")
PREPROCESSOR_PATH = os.path.join(ENERGY_MODELS_DIR, "preprocessor.joblib")
FEATURES_PATH = os.path.join(ENERGY_MODELS_DIR, "feature_list.json")
METRICS_PATH = os.path.join(ENERGY_MODELS_DIR, "metrics.json")
METADATA_PATH = os.path.join(ENERGY_MODELS_DIR, "model_metadata.json")
EVAL_PREDS_PATH = os.path.join(ENERGY_MODELS_DIR, "evaluation_predictions.parquet")

MODEL_PATHS = {
    "random_forest": RF_MODEL_PATH,
    "xgboost": XGB_MODEL_PATH,
}


def ensure_models_dir(models_dir: str | None = None) -> str:
    target = models_dir or ENERGY_MODELS_DIR
    os.makedirs(target, exist_ok=True)
    return target


def _path_in(models_dir: str | None, filename: str) -> str:
    base = models_dir or ENERGY_MODELS_DIR
    return os.path.join(base, filename)


def save_json(data: dict[str, Any] | list[Any], path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_json(path: str, default: Any = None) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_model_artifact(model: Any, model_name: str, models_dir: str | None = None) -> str:
    ensure_models_dir(models_dir)
    filename = "random_forest_model.joblib" if model_name == "random_forest" else "xgboost_model.joblib"
    path = _path_in(models_dir, filename)
    joblib.dump(model, path)
    return path


def load_model_artifact(model_name: str, models_dir: str | None = None) -> Any | None:
    filename = "random_forest_model.joblib" if model_name == "random_forest" else "xgboost_model.joblib"
    path = _path_in(models_dir, filename)
    if not os.path.exists(path):
        return None
    try:
        return joblib.load(path)
    except Exception:
        return None


def get_model_status(models_dir: str | None = None) -> dict[str, dict[str, Any]]:
    """Return operational availability status for Random Forest and XGBoost."""
    meta = load_json(_path_in(models_dir, "model_metadata.json"), default={}) or {}
    metrics = load_json(_path_in(models_dir, "metrics.json"), default={}) or {}

    statuses: dict[str, dict[str, Any]] = {}
    for key, label in (("random_forest", "Random Forest"), ("xgboost", "XGBoost")):
        filename = "random_forest_model.joblib" if key == "random_forest" else "xgboost_model.joblib"
        path = _path_in(models_dir, filename)
        m_meta = meta.get("models", {}).get(key, {})
        exists = os.path.exists(path)

        if exists and load_model_artifact(key, models_dir=models_dir) is not None:
            state = "trained"
        elif m_meta.get("status") == "failed":
            state = "unavailable"
        else:
            state = "untrained"

        statuses[key] = {
            "label": label,
            "status": state,
            "artifact_exists": exists,
            "path": path,
            "metrics": metrics.get("models", {}).get(key),
            "error": m_meta.get("error"),
            "version": meta.get("model_version"),
            "trained_at": meta.get("trained_at"),
        }
    return statuses


def load_evaluation_artifacts(models_dir: str | None = None) -> dict[str, Any]:
    """Load saved metrics, metadata, feature list, and held-out predictions."""
    eval_path = _path_in(models_dir, "evaluation_predictions.parquet")
    eval_df = pd.DataFrame()
    if os.path.exists(eval_path):
        try:
            eval_df = pd.read_parquet(eval_path)
        except Exception:
            eval_df = pd.DataFrame()

    return {
        "metrics": load_json(_path_in(models_dir, "metrics.json"), default={}) or {},
        "metadata": load_json(_path_in(models_dir, "model_metadata.json"), default={}) or {},
        "features": load_json(_path_in(models_dir, "feature_list.json"), default={}) or {},
        "predictions_df": eval_df,
        "status": get_model_status(models_dir=models_dir),
    }
