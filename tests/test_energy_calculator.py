"""tests/test_energy_calculator.py — Unit tests for physics-based energy calculations."""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from energy.energy_calculator import (
    EnergyAssumptions,
    braking_delta_ke_kj,
    compute_lap_energy_profile,
    compute_sample_kinematics,
    detect_braking_events,
    kinetic_energy_j,
    kinetic_energy_kj,
)
from fetcher import generate_synthetic_telemetry


def test_kinetic_energy_unit_conversion():
    # 108 km/h = 30 m/s -> 0.5 * 800 * 900 = 360,000 J = 360 kJ
    assert kinetic_energy_j(108.0, 800.0) == pytest.approx(360_000.0, rel=1e-6)
    assert kinetic_energy_kj(108.0, 800.0) == pytest.approx(360.0, rel=1e-6)


def test_braking_delta_ke_kj():
    # 360 km/h (100 m/s) -> 72 km/h (20 m/s), mass 800 kg:
    # 0.5 * 800 * (10000 - 400) = 3,840,000 J = 3840 kJ
    delta = braking_delta_ke_kj(360.0, 72.0, 800.0)
    assert delta == pytest.approx(3840.0, rel=1e-6)
    assert braking_delta_ke_kj(100.0, 150.0, 800.0) == 0.0


def test_braking_event_detection_and_mguk_cap():
    # Build a synthetic single braking zone: 300 kph -> 100 kph over 2.0 seconds
    n = 40
    dist = np.linspace(0.0, 400.0, n)
    dt = np.full(n, 0.1)
    speed = np.full(n, 300.0)
    brake = np.zeros(n)

    speed[10:30] = np.linspace(300.0, 100.0, 20)
    speed[30:] = 100.0
    brake[10:30] = 1.0
    throttle = np.where(brake > 0.5, 0.0, 100.0)

    df = pd.DataFrame(
        {
            "Distance": dist,
            "DeltaTime": dt,
            "Speed": speed,
            "Throttle": throttle,
            "Brake": brake,
        }
    )

    assumptions = EnergyAssumptions(
        car_mass_kg=800.0,
        recovery_efficiency=0.70,
        mguk_max_harvest_kw=350.0,
    )
    kin = compute_sample_kinematics(df, assumptions=assumptions)
    events = detect_braking_events(kin, assumptions=assumptions)

    assert len(events) == 1
    ev = events[0]
    assert ev.v_before_kph == pytest.approx(300.0, abs=1.0)
    assert ev.v_after_kph == pytest.approx(100.0, abs=1.0)
    expected_ke = braking_delta_ke_kj(300.0, 100.0, 800.0)
    assert ev.braking_ke_loss_kj == pytest.approx(expected_ke, rel=1e-2)
    # Duration is 2.0s * 350 kW = 700 kJ MGU-K cap
    assert ev.mguk_power_cap_kj == pytest.approx(700.0, rel=1e-2)
    assert ev.estimated_recoverable_energy_kj == pytest.approx(min(expected_ke * 0.70, 700.0), rel=1e-2)


def test_lap_energy_profile_on_synthetic_circuit():
    df = generate_synthetic_telemetry("Australia")
    profile = compute_lap_energy_profile(df)
    summary = profile["summary"]

    assert summary["braking_event_count"] >= 2
    assert summary["total_braking_ke_loss_kj"] > 0
    assert 0 < summary["estimated_recoverable_energy_kj"] <= summary["total_braking_ke_loss_kj"]
    assert 0 < summary["energy_recovery_potential_pct"] <= 100.0
    assert not profile["segments"].empty
