"""Chronological evaluation. Only four driving measurements enter the regressors."""

import joblib
import numpy as np
import pandas as pd
import shap
import yaml
from sklearn.base import clone
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from energy.energy_calculator import efficiency_score
from energy.lap_work import FEATURES, KEY, OUT


def train() -> None:
    """Fit pilot models and explain validation winners on unseen laps."""
    cfg = yaml.safe_load((OUT / "settings.yaml").read_text())
    data = pd.read_csv(OUT / "laps_energy.csv").merge(
        pd.read_csv(OUT / "features.csv"), on=KEY, validate="1:1"
    )
    year, driver = cfg["pilot"]
    data = (
        data[(data.year == year) & (data.driver == driver)]
        .sort_values("lap")
        .reset_index(drop=True)
    )
    split = len(data) - cfg["test_laps"]
    if (
        split <= cfg["fold_size"] * cfg["validation_folds"]
        or data[FEATURES].isna().any().any()
    ):
        raise ValueError(
            "Pilot requires complete features and sufficient laps for chronological validation"
        )
    seed = cfg["seed"]
    models = {
        "Training mean": DummyRegressor(),
        "Ridge": make_pipeline(StandardScaler(), Ridge(alpha=1)),
        "Random Forest": RandomForestRegressor(
            n_estimators=200, min_samples_leaf=2, random_state=seed
        ),
        "Gradient Boosting": GradientBoostingRegressor(
            n_estimators=100, max_depth=2, learning_rate=0.05, random_state=seed
        ),
    }
    x = data[FEATURES].to_numpy()
    folds = TimeSeriesSplit(
        n_splits=cfg["validation_folds"], test_size=cfg["fold_size"]
    )
    # Additional earlier-stint to later-stint check entirely within development data.
    dev = data.iloc[:split]
    early = dev.stint == dev.stint.iloc[0]
    if (~early).any():
        check = []
        for name, model in models.items():
            fit = clone(model).fit(x[:split][early], dev.work_mj[early])
            err = mean_absolute_error(
                dev.work_mj[~early], fit.predict(x[:split][~early])
            )
            check.append(
                {
                    "model": name,
                    "train_laps": int(early.sum()),
                    "validation_laps": int((~early).sum()),
                    "stint_mae_mj": err,
                }
            )
        pd.DataFrame(check).to_csv(OUT / "stint_check.csv", index=False)
    results, predictions, explanations = [], [], []
    for target in ("work_mj", "lap_s", "score"):

        def labels(train_idx: np.ndarray, target: str = target) -> np.ndarray:
            if target != "score":
                return data[target].to_numpy()
            best = data.lap_s.iloc[train_idx].min()
            return np.array(
                [
                    efficiency_score(w, t, best, cfg["time_weight"])
                    for w, t in zip(data.work_mj, data.lap_s)
                ]
            )

        y = labels(np.arange(split))
        fitted, errors = {}, {}
        for name, model in models.items():
            losses = []
            for tr, va in folds.split(x[:split]):
                fold_y = labels(tr)
                estimate = clone(model).fit(x[tr], fold_y[tr]).predict(x[va])
                losses.append(mean_absolute_error(fold_y[va], estimate))
            fitted[name] = clone(model).fit(x[:split], y[:split])
            pred = fitted[name].predict(x[split:])
            truth = y[split:]
            errors[name] = np.mean(losses)
            results.append(
                {
                    "target": target,
                    "model": name,
                    "cv_mae": errors[name],
                    "test_mae": mean_absolute_error(truth, pred),
                    "rmse": np.sqrt(mean_squared_error(truth, pred)),
                    "r2": r2_score(truth, pred),
                }
            )
            for lap, obs, p in zip(data.lap.iloc[split:], truth, pred):
                predictions.append(
                    {
                        "target": target,
                        "model": name,
                        "lap": lap,
                        "actual": obs,
                        "prediction": p,
                        "error": p - obs,
                    }
                )
        best = min(list(models)[1:], key=errors.get)
        winner = fitted[best]
        joblib.dump(winner, OUT / f"{target}.joblib")
        explanation = shap.Explainer(winner.predict, x[:split], algorithm="exact")(
            x[split:]
        )
        np.testing.assert_allclose(
            explanation.base_values + explanation.values.sum(axis=1),
            winner.predict(x[split:]),
            atol=1e-8,
        )
        for lap, base, values in zip(
            data.lap.iloc[split:], explanation.base_values, explanation.values
        ):
            explanations.append(
                dict(
                    target=target,
                    model=best,
                    lap=lap,
                    base=base,
                    **dict(zip(FEATURES, values)),
                )
            )
    for name, rows in [
        ("metrics", results),
        ("predictions", predictions),
        ("shap", explanations),
    ]:
        pd.DataFrame(rows).to_csv(OUT / f"{name}.csv", index=False)


if __name__ == "__main__":
    train()
