"""Physics invariants and checks of the included Monza results."""

import numpy as np
import pandas as pd
import pytest

from energy.energy_calculator import WorkAssumptions, efficiency_score, positive_work_mj
from energy.lap_work import FEATURES, OUT, align

CAR = WorkAssumptions(800, 1.2, 1, 0.015, 9.81)


def test_cruise_and_hard_braking():
    work = positive_work_mj([0, 10, 20], [72, 72, 0], CAR)
    np.testing.assert_allclose(work, [(0.6 * 400 + 0.015 * 800 * 9.81) * 10 / 1e6, 0])


def test_positive_intervals_do_not_cancel():
    ideal = WorkAssumptions(800, 0, 0, 0, 9.81)
    assert positive_work_mj([0, 10, 20], [0, 36, 0], ideal).sum() == pytest.approx(0.04)


@pytest.mark.parametrize(
    "distance,speed", [([0, 0], [10, 20]), ([0, 1], [np.nan, 0]), ([1, 2], [-1, 0])]
)
def test_bad_traces(distance, speed):
    with pytest.raises(ValueError):
        positive_work_mj(distance, speed, CAR)


def test_score():
    assert efficiency_score(30, 90, 80) == pytest.approx(33.75)
    assert efficiency_score(30, 90, 80, 0) == 30
    with pytest.raises(ValueError):
        efficiency_score(30, 90, 0)


def test_gap_before_interpolation():
    with pytest.raises(ValueError, match="gap"):
        align(pd.DataFrame({"seconds": [0.0, 2.0]}), 2.0, {"max_gap_s": 1.5})


def test_pilot():
    df = (
        pd.read_csv(OUT / "laps_energy.csv")
        .query("year==2024 and driver==16")
        .set_index("lap")
    )
    assert set(df.index) == set(range(2, 54)) - {15, 16}
    assert df.samples.sum() == 15748
    assert df.work_mj.mean() == pytest.approx(31.042, abs=0.0005)
    assert df.work_mj[50] - df.work_mj[49] == pytest.approx(0.111, abs=0.0005)
    assert (df.low_drag_mj < df.work_mj).all() and (df.work_mj < df.high_drag_mj).all()
    s = (
        pd.read_csv(OUT / "sections.csv")
        .query("year==2024 and driver==16 and section=='First chicane'")
        .set_index("lap")
    )
    assert s.work_mj[50] - s.work_mj[49] == pytest.approx(-0.030, abs=0.0005)


def test_held_out_explanations():
    p = pd.read_csv(OUT / "predictions.csv")
    e = pd.read_csv(OUT / "shap.csv").merge(
        p, on=["target", "model", "lap"], validate="1:1"
    )
    assert len(e) == 30 and set(e.lap) == set(range(44, 54))
    np.testing.assert_allclose(e.base + e[FEATURES].sum(axis=1), e.prediction)
    np.testing.assert_allclose(e.prediction - e.actual, e.error)
