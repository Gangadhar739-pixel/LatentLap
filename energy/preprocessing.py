"""energy/preprocessing.py — Data cleaning, validation splitting, and sklearn preprocessors."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from energy.feature_engineering import (
    ALL_ML_FEATURES,
    ML_CATEGORICAL_FEATURES,
    ML_NUMERIC_FEATURES,
    TARGET_COLUMN,
)


def clean_feature_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """Clean lap feature table: remove invalid targets, infinities, and duplicate laps."""
    if df is None or df.empty:
        return pd.DataFrame()

    work = df.copy()
    if TARGET_COLUMN not in work.columns:
        raise ValueError(f"Dataset is missing target column '{TARGET_COLUMN}'.")

    work = work.replace([np.inf, -np.inf], np.nan)
    work[TARGET_COLUMN] = pd.to_numeric(work[TARGET_COLUMN], errors="coerce")
    work = work.dropna(subset=[TARGET_COLUMN])
    work = work[work[TARGET_COLUMN] >= 0.0]

    # Ensure every expected ML column exists even on minimal inputs
    for col in ML_NUMERIC_FEATURES:
        if col not in work.columns:
            work[col] = np.nan
        else:
            work[col] = pd.to_numeric(work[col], errors="coerce")

    for col in ML_CATEGORICAL_FEATURES:
        if col not in work.columns:
            work[col] = "Unknown"
        else:
            work[col] = work[col].fillna("Unknown").astype(str)

    if "lap_id" in work.columns:
        work = work.drop_duplicates(subset=["lap_id"])

    if "event_id" not in work.columns:
        season_s = work["season"].fillna(2026).astype(int).astype(str)
        circuit_s = work["circuit"].fillna("Unknown").astype(str).str.replace(" ", "_", regex=False)
        work["event_id"] = season_s + "_" + circuit_s

    return work.reset_index(drop=True)


def build_preprocessor(
    numeric_features: list[str] | None = None,
    categorical_features: list[str] | None = None,
) -> ColumnTransformer:
    """Create a scikit-learn ColumnTransformer with median imputation and scaling."""
    num_cols = list(numeric_features or ML_NUMERIC_FEATURES)
    cat_cols = list(categorical_features or ML_CATEGORICAL_FEATURES)

    numeric_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent", keep_empty_features=True)),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipe, num_cols),
            ("cat", categorical_pipe, cat_cols),
        ],
        remainder="drop",
    )


def select_usable_features(df: pd.DataFrame) -> tuple[list[str], list[str]]:
    """Drop numeric features that are 100% NaN across the training dataset."""
    usable_num = [c for c in ML_NUMERIC_FEATURES if c in df.columns and df[c].notna().any()]
    usable_cat = [c for c in ML_CATEGORICAL_FEATURES if c in df.columns]
    if not usable_num:
        usable_num = ["speed_mean_kph", "lap_distance_m"]
    return usable_num, usable_cat


def grouped_train_test_split(
    df: pd.DataFrame,
    group_col: str = "event_id",
    test_size: float = 0.25,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Split dataset into train and test without leaking correlated laps across groups.

    Prefers held-out season if >= 3 seasons exist and group_col='season', otherwise
    holds out entire race events (``event_id``). Falls back cleanly only if fewer than
    2 distinct groups exist.
    """
    if len(df) < 4:
        raise ValueError("Need at least 4 cleaned lap samples to split into train and test.")

    # Prefer season holdout if >= 3 distinct seasons exist and caller didn't force another col
    effective_col = group_col
    if group_col == "event_id" and "season" in df.columns and df["season"].nunique() >= 3:
        effective_col = "season"

    groups = df[effective_col].astype(str)
    n_groups = groups.nunique()

    if n_groups >= 2:
        splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=random_state)
        train_idx, test_idx = next(splitter.split(df, df[TARGET_COLUMN], groups=groups))
        strategy = f"grouped_holdout:{effective_col} (groups={n_groups})"
        return df.iloc[train_idx].reset_index(drop=True), df.iloc[test_idx].reset_index(drop=True), strategy

    # Fallback when only 1 event exists (e.g., minimal unit test fixture)
    split_at = max(1, int(len(df) * (1.0 - test_size)))
    split_at = min(split_at, len(df) - 1)
    return (
        df.iloc[:split_at].reset_index(drop=True),
        df.iloc[split_at:].reset_index(drop=True),
        "single_group_sequential_fallback (insufficient groups for grouped split)",
    )


def prepare_feature_matrix(
    df: pd.DataFrame,
    feature_columns: list[str] | None = None,
) -> pd.DataFrame:
    """Return DataFrame containing only the ordered ML input feature columns."""
    cols = list(feature_columns or ALL_ML_FEATURES)
    out = df.copy()
    for c in cols:
        if c not in out.columns:
            out[c] = np.nan
    return out[cols]
