"""energy — Physics-based F1 lap energy estimation and ML pipeline for LatentLap.

This package is additive to the core LatentLap analytics and preserves all
existing modules, telemetry pipelines, and models.

Evidence boundaries:
- Observed telemetry: FastF1 public channels (Speed, Throttle, Brake, Gear, RPM,
  Distance, Time, Weather).
- Physics-derived estimates: kinetic energy loss and recoverable energy proxy
  computed under explicit mass, efficiency, and MGU-K assumptions.
- ML-predicted values: Random Forest and XGBoost predictions trained to estimate
  the physics-derived proxy ``estimated_recoverable_energy_kj``.
"""

from energy.energy_calculator import (
    DEFAULT_ASSUMPTIONS,
    EnergyAssumptions,
    BrakingEvent,
    compute_lap_energy_profile,
    compute_sample_kinematics,
    detect_braking_events,
    kinetic_energy_kj,
    macro_physics_baseline_kj,
)

__all__ = [
    "DEFAULT_ASSUMPTIONS",
    "EnergyAssumptions",
    "BrakingEvent",
    "compute_lap_energy_profile",
    "compute_sample_kinematics",
    "detect_braking_events",
    "kinetic_energy_kj",
    "macro_physics_baseline_kj",
]
