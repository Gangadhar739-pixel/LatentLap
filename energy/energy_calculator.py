"""energy/energy_calculator.py — Physics-based F1 lap kinetic energy & recovery proxy.

IMPORTANT SCIENTIFIC BOUNDARY:
FastF1 public telemetry does NOT expose actual battery state-of-charge (SoC),
exact MGU-K electrical deployment, or true recovered electrical energy.
All energy values computed here are transparent physics-based estimates derived
from observable telemetry under explicit vehicle mass and recovery-efficiency
assumptions. They must never be labelled as measured team battery telemetry.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from config import REGS

KPH_TO_MS = 1.0 / 3.6
J_TO_KJ = 1.0e-3


@dataclass(frozen=True)
class EnergyAssumptions:
    """Configurable physical and regulatory assumptions for energy estimation."""

    car_mass_kg: float = float(REGS.get("car_mass_kg", 805.0))
    recovery_efficiency: float = 0.65
    mguk_max_harvest_kw: float = float(REGS.get("mgu_k_max_harvest_kw", 350.0))
    brake_threshold: float = 0.25
    min_braking_samples: int = 2
    min_braking_duration_s: float = 0.15
    min_speed_drop_kph: float = 10.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_ASSUMPTIONS = EnergyAssumptions()


@dataclass
class BrakingEvent:
    """Single detected braking event along a lap."""

    event_index: int
    start_idx: int
    end_idx: int
    d_start_m: float
    d_end_m: float
    braking_distance_m: float
    braking_duration_s: float
    v_before_kph: float
    v_after_kph: float
    speed_drop_kph: float
    decel_mean_ms2: float
    decel_max_ms2: float
    braking_ke_loss_kj: float
    mguk_power_cap_kj: float
    estimated_recoverable_energy_kj: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def kinetic_energy_j(speed_kph: float | np.ndarray, mass_kg: float) -> float | np.ndarray:
    """Compute kinetic energy KE = 0.5 * m * v^2 in Joules from speed in km/h."""
    v_ms = np.asarray(speed_kph, dtype=float) * KPH_TO_MS
    ke = 0.5 * float(mass_kg) * (v_ms ** 2)
    return float(ke) if np.ndim(speed_kph) == 0 else ke


def kinetic_energy_kj(speed_kph: float | np.ndarray, mass_kg: float) -> float | np.ndarray:
    """Compute kinetic energy in kilojoules (kJ) from speed in km/h."""
    return kinetic_energy_j(speed_kph, mass_kg) * J_TO_KJ


def braking_delta_ke_kj(
    v_before_kph: float,
    v_after_kph: float,
    mass_kg: float,
) -> float:
    """Compute braking kinetic energy difference Delta KE = 0.5 * m * (v_before^2 - v_after^2) in kJ."""
    if v_before_kph <= v_after_kph:
        return 0.0
    v_before_ms = float(v_before_kph) * KPH_TO_MS
    v_after_ms = float(v_after_kph) * KPH_TO_MS
    delta_j = 0.5 * float(mass_kg) * (v_before_ms ** 2 - v_after_ms ** 2)
    return max(0.0, delta_j * J_TO_KJ)


def _derive_dt_seconds(df: pd.DataFrame) -> np.ndarray:
    """Derive per-sample delta time (seconds) cleanly from available telemetry columns."""
    n = len(df)
    if n == 0:
        return np.array([], dtype=float)

    if "DeltaTime" in df.columns:
        dt = pd.to_numeric(df["DeltaTime"], errors="coerce").to_numpy(dtype=float)
        if np.any(np.isfinite(dt) & (dt > 0)):
            median_pos = float(np.nanmedian(dt[dt > 0])) if np.any(dt > 0) else 0.05
            dt = np.where(np.isfinite(dt) & (dt >= 0), dt, median_pos)
            dt[0] = dt[0] if dt[0] > 0 else median_pos
            return np.clip(dt, 1e-4, 5.0)

    if "Time" in df.columns:
        t_col = df["Time"]
        if pd.api.types.is_timedelta64_dtype(t_col):
            t_sec = t_col.dt.total_seconds().to_numpy(dtype=float)
        else:
            t_sec = pd.to_numeric(t_col, errors="coerce").to_numpy(dtype=float)
        if np.sum(np.isfinite(t_sec)) >= 2:
            dt = np.diff(t_sec, prepend=t_sec[0])
            pos = dt[np.isfinite(dt) & (dt > 0)]
            fallback = float(np.median(pos)) if len(pos) > 0 else 0.05
            dt = np.where(np.isfinite(dt) & (dt > 0), dt, fallback)
            return np.clip(dt, 1e-4, 5.0)

    if "Distance" in df.columns and "Speed" in df.columns:
        dist = pd.to_numeric(df["Distance"], errors="coerce").to_numpy(dtype=float)
        spd_ms = np.maximum(
            pd.to_numeric(df["Speed"], errors="coerce").to_numpy(dtype=float) * KPH_TO_MS,
            1.0,
        )
        dd = np.maximum(0.0, np.diff(dist, prepend=dist[0]))
        dt = dd / spd_ms
        pos = dt[np.isfinite(dt) & (dt > 0)]
        fallback = float(np.median(pos)) if len(pos) > 0 else 0.05
        dt = np.where(np.isfinite(dt) & (dt > 0), dt, fallback)
        return np.clip(dt, 1e-4, 5.0)

    return np.full(n, 0.05, dtype=float)


def compute_sample_kinematics(
    df: pd.DataFrame,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> pd.DataFrame:
    """Attach sample-level kinematics (dt, v_ms, accel_ms2, decel_ms2, ke_kj) to telemetry."""
    if df is None or df.empty:
        return pd.DataFrame()

    work = df.copy().reset_index(drop=True)
    for col in ("Speed", "Distance", "Throttle", "Brake"):
        if col in work.columns:
            work[col] = pd.to_numeric(work[col], errors="coerce")

    if "Distance" not in work.columns or work["Distance"].isna().all():
        work["Distance"] = np.arange(len(work), dtype=float) * 5.0
    else:
        work["Distance"] = work["Distance"].ffill().bfill().fillna(0.0)

    if "Speed" not in work.columns:
        work["Speed"] = 0.0
    work["Speed"] = work["Speed"].interpolate(limit_direction="both").fillna(0.0).clip(lower=0.0)

    if "Brake" not in work.columns:
        work["Brake"] = 0.0
    work["Brake"] = work["Brake"].fillna(0.0).astype(float)

    if "Throttle" not in work.columns:
        work["Throttle"] = 0.0
    work["Throttle"] = work["Throttle"].interpolate(limit_direction="both").fillna(0.0).clip(0.0, 100.0)

    dt = _derive_dt_seconds(work)
    v_ms = work["Speed"].to_numpy(dtype=float) * KPH_TO_MS

    dv = np.gradient(v_ms)
    accel_ms2 = np.where(dt > 0, dv / dt, 0.0)
    accel_ms2 = np.clip(accel_ms2, -70.0, 40.0)  # physical upper/lower bounds for F1 (~6-7G)

    work["DeltaTime_s"] = dt
    work["Speed_ms"] = v_ms
    work["Accel_ms2"] = accel_ms2
    work["Decel_ms2"] = np.maximum(0.0, -accel_ms2)
    work["KineticEnergy_kJ"] = kinetic_energy_kj(work["Speed"].to_numpy(dtype=float), assumptions.car_mass_kg)
    work["IsBraking"] = (work["Brake"] >= assumptions.brake_threshold).astype(int)
    return work


def detect_braking_events(
    kin_df: pd.DataFrame,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> list[BrakingEvent]:
    """Identify discrete braking events and calculate physics-based KE loss and recovery proxy."""
    if kin_df is None or kin_df.empty:
        return []

    brake_active = kin_df["Brake"].to_numpy(dtype=float) >= assumptions.brake_threshold
    # Also handle rare telemetry where Brake is missing/zero but strong sustained decel occurs?
    # Keep primary detection anchored to Brake channel when present, falling back only if Brake is all zero.
    if not np.any(brake_active) and np.any(kin_df["Decel_ms2"].to_numpy(dtype=float) > 8.0):
        brake_active = (
            (kin_df["Decel_ms2"].to_numpy(dtype=float) > 8.0)
            & (kin_df["Throttle"].to_numpy(dtype=float) < 15.0)
        )

    events: list[BrakingEvent] = []
    n = len(kin_df)
    i = 0
    event_idx = 0

    speeds = kin_df["Speed"].to_numpy(dtype=float)
    dists = kin_df["Distance"].to_numpy(dtype=float)
    dts = kin_df["DeltaTime_s"].to_numpy(dtype=float)
    decels = kin_df["Decel_ms2"].to_numpy(dtype=float)

    while i < n:
        if not brake_active[i]:
            i += 1
            continue
        start = i
        while i < n and brake_active[i]:
            i += 1
        end = i - 1

        if (end - start + 1) < assumptions.min_braking_samples:
            continue

        # Look 1 sample before braking entry if available for true pre-brake speed
        pre_idx = max(0, start - 1)
        post_idx = min(n - 1, end + 1)

        v_before = float(np.max(speeds[pre_idx : min(end + 1, pre_idx + 3)]))
        v_after = float(np.min(speeds[start : post_idx + 1]))
        speed_drop = max(0.0, v_before - v_after)

        duration_s = float(np.sum(dts[start : end + 1]))
        d_start = float(dists[start])
        d_end = float(dists[end])
        braking_dist = max(0.0, d_end - d_start)

        if duration_s < assumptions.min_braking_duration_s or speed_drop < assumptions.min_speed_drop_kph:
            continue

        ke_loss_kj = braking_delta_ke_kj(v_before, v_after, assumptions.car_mass_kg)
        mguk_cap_kj = assumptions.mguk_max_harvest_kw * duration_s
        recoverable_kj = min(ke_loss_kj * assumptions.recovery_efficiency, mguk_cap_kj)

        event_decel = decels[start : end + 1]
        events.append(
            BrakingEvent(
                event_index=event_idx,
                start_idx=start,
                end_idx=end,
                d_start_m=round(d_start, 2),
                d_end_m=round(d_end, 2),
                braking_distance_m=round(braking_dist, 2),
                braking_duration_s=round(duration_s, 3),
                v_before_kph=round(v_before, 2),
                v_after_kph=round(v_after, 2),
                speed_drop_kph=round(speed_drop, 2),
                decel_mean_ms2=round(float(np.mean(event_decel)), 3),
                decel_max_ms2=round(float(np.max(event_decel)), 3),
                braking_ke_loss_kj=round(ke_loss_kj, 3),
                mguk_power_cap_kj=round(mguk_cap_kj, 3),
                estimated_recoverable_energy_kj=round(recoverable_kj, 3),
            )
        )
        event_idx += 1

    return events


def macro_physics_baseline_kj(
    speed_p90_kph: float,
    speed_p10_kph: float,
    braking_event_count: float,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> float:
    """Simplified macro physics baseline (without event-segmented integration).

    Used strictly as a transparent, non-leaky physics baseline against which
    Random Forest and XGBoost are compared. Uses a single representative speed
    swing (p90 -> p10) scaled by empirical event count and 0.35 shape factor.
    """
    single_swing_kj = braking_delta_ke_kj(speed_p90_kph, speed_p10_kph, assumptions.car_mass_kg)
    return float(max(0.0, single_swing_kj * max(0.0, braking_event_count) * assumptions.recovery_efficiency * 0.35))


def compute_segment_energy_breakdown(
    kin_df: pd.DataFrame,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> pd.DataFrame:
    """Compute segment-level energy loss and recoverable proxy using models/track.py."""
    from models.track import segment_lap

    if kin_df is None or kin_df.empty:
        return pd.DataFrame()

    seg_input = kin_df.copy()
    if "DeltaTime" not in seg_input.columns:
        seg_input["DeltaTime"] = kin_df["DeltaTime_s"]

    segments = segment_lap(seg_input)
    rows = []
    for seg in segments:
        ke_drop_kj = 0.0
        recoverable_kj = 0.0
        if seg.seg_type in ("braking", "lift_coast"):
            ke_drop_kj = braking_delta_ke_kj(seg.speed_entry, seg.speed_min, assumptions.car_mass_kg)
            cap_kj = assumptions.mguk_max_harvest_kw * max(seg.time_s, 0.0)
            recoverable_kj = min(ke_drop_kj * assumptions.recovery_efficiency, cap_kj)
        elif seg.seg_type == "corner" and seg.throttle_mean < 55.0:
            ke_drop_kj = braking_delta_ke_kj(seg.speed_entry, seg.speed_min, assumptions.car_mass_kg)
            cap_kj = assumptions.mguk_max_harvest_kw * max(seg.time_s, 0.0) * 0.15
            recoverable_kj = min(ke_drop_kj * assumptions.recovery_efficiency * 0.3, cap_kj)

        rows.append(
            {
                "segment_index": seg.index,
                "segment_type": seg.seg_type,
                "speed_class": seg.speed_class,
                "d_start_m": round(seg.d_start, 1),
                "d_end_m": round(seg.d_end, 1),
                "length_m": round(seg.length, 1),
                "time_s": round(seg.time_s, 3),
                "speed_entry_kph": round(seg.speed_entry, 1),
                "speed_min_kph": round(seg.speed_min, 1),
                "speed_exit_kph": round(seg.speed_exit, 1),
                "throttle_mean_pct": round(seg.throttle_mean, 1),
                "brake_mean": round(seg.brake_mean, 3),
                "braking_ke_loss_kj": round(ke_drop_kj, 2),
                "estimated_recoverable_energy_kj": round(recoverable_kj, 2),
            }
        )
    return pd.DataFrame(rows)


def compute_lap_energy_profile(
    df: pd.DataFrame,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> dict[str, Any]:
    """Compute full physics-derived lap energy metrics, braking events, and kinematics."""
    kin = compute_sample_kinematics(df, assumptions=assumptions)
    if kin.empty:
        return {
            "kinematics": kin,
            "events": [],
            "segments": pd.DataFrame(),
            "summary": {},
        }

    events = detect_braking_events(kin, assumptions=assumptions)
    segments_df = compute_segment_energy_breakdown(kin, assumptions=assumptions)

    total_ke_loss_kj = float(sum(e.braking_ke_loss_kj for e in events))
    total_recoverable_kj = float(sum(e.estimated_recoverable_energy_kj for e in events))
    total_brake_dur_s = float(sum(e.braking_duration_s for e in events))
    total_brake_dist_m = float(sum(e.braking_distance_m for e in events))

    lap_dist_m = float(max(0.0, kin["Distance"].iloc[-1] - kin["Distance"].iloc[0]))
    lap_time_s = float(np.sum(kin["DeltaTime_s"].to_numpy(dtype=float)))
    recovery_potential_pct = (
        (total_recoverable_kj / total_ke_loss_kj * 100.0) if total_ke_loss_kj > 0 else 0.0
    )

    speeds = kin["Speed"].to_numpy(dtype=float)
    p90 = float(np.percentile(speeds, 90))
    p10 = float(np.percentile(speeds, 10))
    baseline_kj = macro_physics_baseline_kj(p90, p10, len(events), assumptions=assumptions)

    summary = {
        "braking_event_count": len(events),
        "total_braking_ke_loss_kj": round(total_ke_loss_kj, 3),
        "estimated_recoverable_energy_kj": round(total_recoverable_kj, 3),
        "energy_recovery_potential_pct": round(recovery_potential_pct, 2),
        "recoverable_energy_per_km_kj": round(
            total_recoverable_kj / max(lap_dist_m / 1000.0, 0.1), 3
        ),
        "braking_duration_total_s": round(total_brake_dur_s, 3),
        "braking_distance_total_m": round(total_brake_dist_m, 2),
        "mean_v_before_kph": round(float(np.mean([e.v_before_kph for e in events])), 2) if events else 0.0,
        "mean_v_after_kph": round(float(np.mean([e.v_after_kph for e in events])), 2) if events else 0.0,
        "physics_baseline_macro_kj": round(baseline_kj, 3),
        "lap_distance_m": round(lap_dist_m, 1),
        "lap_time_s": round(lap_time_s, 3),
        "assumptions": assumptions.to_dict(),
    }

    return {
        "kinematics": kin,
        "events": events,
        "segments": segments_df,
        "summary": summary,
    }


@dataclass(frozen=True)
class WorkAssumptions:
    """Level-road model in SI units. Independent of electrical recovery."""

    mass_kg: float
    density: float
    drag_area: float
    rolling: float
    gravity: float

    def __post_init__(self) -> None:
        values = np.array(list(asdict(self).values()))
        if not np.isfinite(values).all() or min(values) < 0 or self.mass_kg == 0:
            raise ValueError("Expected finite nonnegative parameters and positive mass")


def positive_work_mj(distance_m: np.ndarray, speed_kph: np.ndarray,
                     vehicle: WorkAssumptions) -> np.ndarray:
    """Return one positive work contribution per interval. Sum for lap MJ."""
    x, v = np.asarray(distance_m, float), np.asarray(speed_kph, float) * KPH_TO_MS
    if x.ndim != 1 or x.size < 2 or x.shape != v.shape:
        raise ValueError("Provide equally sized distance and speed vectors")
    ds = np.diff(x)
    if not np.isfinite([x, v]).all() or (ds <= 0).any() or (v < 0).any():
        raise ValueError("Invalid speed or distance trace")
    kinetic = 0.5 * vehicle.mass_kg * np.diff(v**2)
    drag = 0.5 * vehicle.density * vehicle.drag_area * v[:-1]**2 * ds
    rolling = vehicle.rolling * vehicle.mass_kg * vehicle.gravity * ds
    return np.maximum(0, kinetic + drag + rolling) / 1e6


def efficiency_score(work_mj: float, lap_s: float, best_s: float,
                     time_weight: float = 1.0) -> float:
    """Experimental cost, lower is better. Freeze best_s before evaluation."""
    if (not np.isfinite([work_mj, lap_s, best_s, time_weight]).all()
            or min(lap_s, best_s) <= 0 or min(work_mj, time_weight) < 0):
        raise ValueError("Invalid work, time or weight")
    return work_mj * (lap_s / best_s)**time_weight
