"""tests/test_feature_engineering.py — Unit tests for non-leaky feature engineering."""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from energy.feature_engineering import (
    ALL_ML_FEATURES,
    TARGET_COLUMN,
    build_feature_table,
    extract_lap_features,
)
from energy.preprocessing import clean_feature_dataset, grouped_train_test_split
from fetcher import generate_synthetic_telemetry


def test_no_target_leakage_in_ml_feature_list():
    forbidden = {
        TARGET_COLUMN,
        "total_braking_ke_loss_kj",
        "energy_recovery_potential_pct",
        "physics_baseline_macro_kj",
    }
    assert forbidden.isdisjoint(set(ALL_ML_FEATURES))


def test_extract_lap_features_and_build_table():
    frames = []
    for circuit, season in [("Australia", 2024), ("China", 2025)]:
        for drv, lap in [("VER", 1), ("VER", 2), ("NOR", 1)]:
            df = generate_synthetic_telemetry(circuit)
            df["season"] = season
            df["round_number"] = 1 if circuit == "Australia" else 2
            df["event_name"] = f"{circuit} Grand Prix"
            df["circuit"] = circuit
            df["session_type"] = "Q"
            df["driver"] = drv
            df["team"] = "Red Bull" if drv == "VER" else "McLaren"
            df["lap_number"] = lap
            df["data_source"] = "SyntheticTestFixture"
            frames.append(df)

    raw = pd.concat(frames, ignore_index=True)
    feat_df = build_feature_table(raw)
    assert len(feat_df) == 6
    assert TARGET_COLUMN in feat_df.columns
    for col in ALL_ML_FEATURES:
        assert col in feat_df.columns


def test_preprocessing_and_grouped_split_prevent_event_overlap():
    rows = []
    for circuit, season in [("Australia", 2024), ("China", 2024), ("Japan", 2025), ("Italy", 2025)]:
        df = generate_synthetic_telemetry(circuit)
        for drv in ["VER", "NOR", "LEC"]:
            rec = extract_lap_features(
                df,
                meta={
                    "season": season,
                    "circuit": circuit,
                    "event_name": f"{circuit} GP",
                    "session_type": "Q",
                    "driver": drv,
                    "team": "TeamA",
                    "lap_number": 1,
                },
            )
            rows.append(rec)

    df_feats = pd.DataFrame(rows)
    # Inject a duplicate and an invalid NaN target row
    dup = df_feats.iloc[[0]].copy()
    bad = df_feats.iloc[[1]].copy()
    bad[TARGET_COLUMN] = np.nan
    dirty = pd.concat([df_feats, dup, bad], ignore_index=True)

    cleaned = clean_feature_dataset(dirty)
    assert len(cleaned) == len(rows)

    train_df, test_df, strategy = grouped_train_test_split(cleaned, group_col="event_id", test_size=0.25)
    assert "grouped_holdout" in strategy
    assert set(train_df["event_id"]).isdisjoint(set(test_df["event_id"]))
