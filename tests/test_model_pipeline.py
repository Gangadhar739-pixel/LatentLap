"""tests/test_model_pipeline.py — End-to-end tests for RF & XGBoost training, loading, prediction, evaluation."""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from energy.evaluate import evaluate_saved_models
from energy.feature_engineering import extract_lap_features
from energy.model_utils import get_model_status
from energy.predict import predict_lap_energy
from energy.train import train_energy_models
from fetcher import generate_synthetic_telemetry


def _make_synthetic_training_dataset() -> pd.DataFrame:
    """Create a multi-circuit synthetic software-test dataset (never presented as real F1 data)."""
    circuits = ["Australia", "China", "Japan", "Italy", "Monaco", "Spain"]
    drivers = [("VER", "Red Bull"), ("NOR", "McLaren"), ("LEC", "Ferrari"), ("RUS", "Mercedes")]
    rng = np.random.default_rng(7)
    rows = []

    for season in (2023, 2024):
        for circuit in circuits:
            base = generate_synthetic_telemetry(circuit)
            for drv, team in drivers:
                for lap in (1, 2):
                    df = base.copy()
                    # Small deterministic/random perturbation per driver & lap
                    scale = float(rng.uniform(0.94, 1.04))
                    df["Speed"] = df["Speed"] * scale
                    rec = extract_lap_features(
                        df,
                        meta={
                            "season": season,
                            "circuit": circuit,
                            "event_name": f"{circuit} GP",
                            "session_type": "Q" if lap == 1 else "R",
                            "driver": drv,
                            "team": team,
                            "lap_number": lap,
                            "data_source": "SyntheticTestFixture",
                        },
                    )
                    rows.append(rec)
    return pd.DataFrame(rows)


def test_train_load_predict_evaluate_both_models(tmp_path):
    dataset = _make_synthetic_training_dataset()
    models_dir = str(tmp_path / "energy_models")

    out = train_energy_models(
        dataset=dataset,
        models_dir=models_dir,
        group_col="event_id",
        test_size=0.25,
        tune=False,
    )

    metrics = out["metrics"]
    assert "random_forest" in metrics["models"]
    assert "xgboost" in metrics["models"]
    assert "physics_baseline" in metrics["baselines"]
    assert metrics["train_samples"] > 0
    assert metrics["test_samples"] > 0

    for model_key in ("random_forest", "xgboost"):
        m = metrics["models"][model_key]
        assert set(["mae", "mse", "rmse", "r2"]).issubset(m.keys())
        assert m["mae"] >= 0
        assert m["rmse"] >= 0

    # Status & evaluation loading
    status = get_model_status(models_dir=models_dir)
    assert status["random_forest"]["status"] == "trained"
    assert status["xgboost"]["status"] == "trained"

    report = evaluate_saved_models(models_dir=models_dir)
    assert not report["predictions_df"].empty
    assert len(report["feature_importances"]["random_forest"]) > 0
    assert len(report["feature_importances"]["xgboost"]) > 0

    # Inference on unseen sample rows
    pred_out = predict_lap_energy(dataset.head(3), models_dir=models_dir)
    assert pred_out["errors"] == {}
    assert len(pred_out["predictions"]["random_forest"]) == 3
    assert len(pred_out["predictions"]["xgboost"]) == 3
    assert np.all(pred_out["predictions"]["random_forest"] >= 0)
    assert np.all(pred_out["predictions"]["xgboost"] >= 0)


def test_fault_isolation_when_one_model_fails(tmp_path):
    dataset = _make_synthetic_training_dataset()
    models_dir = str(tmp_path / "energy_models_fault")

    out = train_energy_models(
        dataset=dataset,
        models_dir=models_dir,
        group_col="event_id",
        test_size=0.25,
        tune=False,
        simulate_failure="xgboost",
    )

    assert "random_forest" in out["metrics"]["models"]
    assert "xgboost" not in out["metrics"]["models"]

    status = get_model_status(models_dir=models_dir)
    assert status["random_forest"]["status"] == "trained"
    assert status["xgboost"]["status"] == "unavailable"

    pred_out = predict_lap_energy(dataset.head(2), models_dir=models_dir)
    assert pred_out["predictions"]["random_forest"] is not None
    assert pred_out["predictions"]["xgboost"] is None
    assert "xgboost" in pred_out["errors"]


def test_untrained_model_returns_explicit_error(tmp_path):
    dataset = _make_synthetic_training_dataset().head(2)
    empty_dir = str(tmp_path / "empty_models")
    os.makedirs(empty_dir, exist_ok=True)

    status = get_model_status(models_dir=empty_dir)
    assert status["random_forest"]["status"] == "untrained"
    assert status["xgboost"]["status"] == "untrained"

    pred_out = predict_lap_energy(dataset, models_dir=empty_dir)
    assert pred_out["predictions"]["random_forest"] is None
    assert pred_out["predictions"]["xgboost"] is None
    assert "random_forest" in pred_out["errors"]
    assert "xgboost" in pred_out["errors"]
