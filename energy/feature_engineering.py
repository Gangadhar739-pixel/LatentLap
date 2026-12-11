"""energy/feature_engineering.py — Non-leaky lap-level feature engineering for ML models.

IMPORTANT ANTI-LEAKAGE DESIGN:
- The regression target ``estimated_recoverable_energy_kj`` is derived from per-event
  braking physics (Delta KE = 0.5 * m * (v_before^2 - v_after^2) * efficiency, capped
  by MGU-K harvest power).
- To prevent target leakage, ML input features (``ML_NUMERIC_FEATURES`` and
  ``ML_CATEGORICAL_FEATURES``) MUST NOT contain per-event Delta KE sums,
  ``total_braking_ke_loss_kj``, or ``v_before^2 - v_after^2`` terms.
- Instead, the ML models learn to predict ``estimated_recoverable_energy_kj`` from
  observable driving telemetry statistics, kinematics, drivetrain usage, track
  segment proportions, and weather/session context.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from energy.energy_calculator import (
    DEFAULT_ASSUMPTIONS,
    EnergyAssumptions,
    compute_lap_energy_profile,
)

TARGET_COLUMN = "estimated_recoverable_energy_kj"

ML_NUMERIC_FEATURES: list[str] = [
    "speed_mean_kph",
    "speed_max_kph",
    "speed_min_kph",
    "speed_std_kph",
    "speed_p90_kph",
    "speed_p10_kph",
    "speed_range_kph",
    "throttle_mean_pct",
    "throttle_std_pct",
    "throttle_full_frac",
    "throttle_zero_frac",
    "brake_active_frac",
    "braking_event_count",
    "braking_duration_total_s",
    "braking_distance_total_m",
    "accel_mean_ms2",
    "accel_max_ms2",
    "decel_mean_ms2",
    "decel_p95_ms2",
    "gear_changes",
    "gear_mean",
    "rpm_mean",
    "rpm_max",
    "rpm_std",
    "lap_distance_m",
    "lap_time_s",
    "straight_frac",
    "corner_frac",
    "braking_seg_frac",
    "air_temp_c",
    "track_temp_c",
    "humidity_pct",
    "pressure_hpa",
    "wind_speed_ms",
    "rainfall",
    "season",
]

ML_CATEGORICAL_FEATURES: list[str] = [
    "session_type",
    "circuit",
    "team",
]

ALL_ML_FEATURES: list[str] = ML_NUMERIC_FEATURES + ML_CATEGORICAL_FEATURES

METADATA_COLUMNS: list[str] = [
    "lap_id",
    "event_id",
    "season",
    "round_number",
    "event_name",
    "circuit",
    "session_type",
    "driver",
    "team",
    "lap_number",
    "data_source",
    "total_braking_ke_loss_kj",
    "energy_recovery_potential_pct",
    "physics_baseline_macro_kj",
    TARGET_COLUMN,
]


def _safe_float(val: Any, default: float = np.nan) -> float:
    try:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def extract_lap_features(
    telemetry_df: pd.DataFrame,
    meta: dict[str, Any] | None = None,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> dict[str, Any]:
    """Extract one lap-level feature & target record from sample-level telemetry.

    Parameters
    ----------
    telemetry_df:
        DataFrame with Speed, Throttle, Brake, Distance and optional Gear/RPM/Time.
    meta:
        Optional metadata dict: season, round_number, event_name, circuit,
        session_type, driver, team, lap_number, air_temp_c, track_temp_c, etc.
    assumptions:
        Physics assumptions used to compute the target proxy.
    """
    meta = dict(meta or {})
    profile = compute_lap_energy_profile(telemetry_df, assumptions=assumptions)
    kin = profile["kinematics"]
    seg_df = profile["segments"]
    summary = profile["summary"]

    if kin.empty:
        raise ValueError("Cannot extract features from empty telemetry DataFrame.")

    speeds = kin["Speed"].to_numpy(dtype=float)
    throttle = kin["Throttle"].to_numpy(dtype=float)
    brake = kin["Brake"].to_numpy(dtype=float)
    accel = kin["Accel_ms2"].to_numpy(dtype=float)
    decel = kin["Decel_ms2"].to_numpy(dtype=float)

    # Drivetrain stats (Gear and RPM may be NaN in compact extracts)
    if "Gear" in kin.columns and pd.to_numeric(kin["Gear"], errors="coerce").notna().any():
        gears = pd.to_numeric(kin["Gear"], errors="coerce").ffill().bfill().to_numpy(dtype=float)
        gear_changes = int(np.sum(np.abs(np.diff(gears)) >= 0.5))
        gear_mean = float(np.mean(gears))
    else:
        gear_changes = np.nan
        gear_mean = np.nan

    if "RPM" in kin.columns and pd.to_numeric(kin["RPM"], errors="coerce").notna().any():
        rpms = pd.to_numeric(kin["RPM"], errors="coerce").dropna().to_numpy(dtype=float)
        rpm_mean = float(np.mean(rpms))
        rpm_max = float(np.max(rpms))
        rpm_std = float(np.std(rpms))
    else:
        rpm_mean = np.nan
        rpm_max = np.nan
        rpm_std = np.nan

    # Track segment proportions
    lap_dist_m = max(float(summary.get("lap_distance_m", 0.0)), 1.0)
    if not seg_df.empty:
        straight_len = float(
            seg_df.loc[seg_df["segment_type"].isin(["straight", "superclip"]), "length_m"].sum()
        )
        corner_len = float(seg_df.loc[seg_df["segment_type"] == "corner", "length_m"].sum())
        brake_seg_len = float(seg_df.loc[seg_df["segment_type"] == "braking", "length_m"].sum())
        straight_frac = np.clip(straight_len / lap_dist_m, 0.0, 1.0)
        corner_frac = np.clip(corner_len / lap_dist_m, 0.0, 1.0)
        braking_seg_frac = np.clip(brake_seg_len / lap_dist_m, 0.0, 1.0)
    else:
        straight_frac = 0.0
        corner_frac = 0.0
        braking_seg_frac = 0.0

    season = int(meta.get("season", 2026) or 2026)
    circuit = str(meta.get("circuit", "Unknown") or "Unknown")
    event_name = str(meta.get("event_name", circuit) or circuit)
    session_type = str(meta.get("session_type", "Q") or "Q")
    driver = str(meta.get("driver", telemetry_df.get("Driver", pd.Series(["UNK"])).iloc[0]) or "UNK")
    team = str(meta.get("team", "Unknown") or "Unknown")
    lap_number = int(meta.get("lap_number", 1) or 1)
    round_number = int(meta.get("round_number", 0) or 0)
    data_source = str(
        meta.get(
            "data_source",
            telemetry_df["Source"].iloc[0] if "Source" in telemetry_df.columns else "FastF1",
        )
    )

    event_id = f"{season}_{circuit.replace(' ', '_')}"
    lap_id = f"{event_id}_{session_type}_{driver}_L{lap_number}"

    pos_accel = accel[accel > 0]

    record: dict[str, Any] = {
        "lap_id": lap_id,
        "event_id": event_id,
        "season": season,
        "round_number": round_number,
        "event_name": event_name,
        "circuit": circuit,
        "session_type": session_type,
        "driver": driver,
        "team": team,
        "lap_number": lap_number,
        "data_source": data_source,
        # Non-leaky telemetry & driving features
        "speed_mean_kph": round(float(np.mean(speeds)), 3),
        "speed_max_kph": round(float(np.max(speeds)), 3),
        "speed_min_kph": round(float(np.min(speeds)), 3),
        "speed_std_kph": round(float(np.std(speeds)), 3),
        "speed_p90_kph": round(float(np.percentile(speeds, 90)), 3),
        "speed_p10_kph": round(float(np.percentile(speeds, 10)), 3),
        "speed_range_kph": round(float(np.max(speeds) - np.min(speeds)), 3),
        "throttle_mean_pct": round(float(np.mean(throttle)), 3),
        "throttle_std_pct": round(float(np.std(throttle)), 3),
        "throttle_full_frac": round(float(np.mean(throttle >= 95.0)), 4),
        "throttle_zero_frac": round(float(np.mean(throttle <= 5.0)), 4),
        "brake_active_frac": round(float(np.mean(brake >= assumptions.brake_threshold)), 4),
        "braking_event_count": int(summary["braking_event_count"]),
        "braking_duration_total_s": float(summary["braking_duration_total_s"]),
        "braking_distance_total_m": float(summary["braking_distance_total_m"]),
        "accel_mean_ms2": round(float(np.mean(pos_accel)) if len(pos_accel) > 0 else 0.0, 4),
        "accel_max_ms2": round(float(np.max(accel)), 4),
        "decel_mean_ms2": round(float(np.mean(decel[decel > 0])) if np.any(decel > 0) else 0.0, 4),
        "decel_p95_ms2": round(float(np.percentile(decel, 95)), 4),
        "gear_changes": gear_changes,
        "gear_mean": round(gear_mean, 3) if np.isfinite(gear_mean) else np.nan,
        "rpm_mean": round(rpm_mean, 2) if np.isfinite(rpm_mean) else np.nan,
        "rpm_max": round(rpm_max, 2) if np.isfinite(rpm_max) else np.nan,
        "rpm_std": round(rpm_std, 2) if np.isfinite(rpm_std) else np.nan,
        "lap_distance_m": float(summary["lap_distance_m"]),
        "lap_time_s": float(meta.get("lap_time_s") or summary["lap_time_s"]),
        "straight_frac": round(float(straight_frac), 4),
        "corner_frac": round(float(corner_frac), 4),
        "braking_seg_frac": round(float(braking_seg_frac), 4),
        # Weather (NaN when unavailable; imputed by preprocessing pipeline)
        "air_temp_c": _safe_float(meta.get("air_temp_c")),
        "track_temp_c": _safe_float(meta.get("track_temp_c")),
        "humidity_pct": _safe_float(meta.get("humidity_pct")),
        "pressure_hpa": _safe_float(meta.get("pressure_hpa")),
        "wind_speed_ms": _safe_float(meta.get("wind_speed_ms")),
        "rainfall": _safe_float(meta.get("rainfall")),
        # Physics baseline & target proxy
        "total_braking_ke_loss_kj": float(summary["total_braking_ke_loss_kj"]),
        "energy_recovery_potential_pct": float(summary["energy_recovery_potential_pct"]),
        "physics_baseline_macro_kj": float(summary["physics_baseline_macro_kj"]),
        TARGET_COLUMN: float(summary["estimated_recoverable_energy_kj"]),
    }
    return record


def build_feature_table(
    raw_laps_df: pd.DataFrame,
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> pd.DataFrame:
    """Build a lap-level feature & target DataFrame from multi-lap raw telemetry."""
    if raw_laps_df is None or raw_laps_df.empty:
        return pd.DataFrame()

    group_cols = [c for c in ("season", "circuit", "session_type", "driver", "lap_number") if c in raw_laps_df.columns]
    if not group_cols:
        rec = extract_lap_features(raw_laps_df, assumptions=assumptions)
        return pd.DataFrame([rec])

    rows: list[dict[str, Any]] = []
    for _, grp in raw_laps_df.groupby(group_cols, sort=False):
        first = grp.iloc[0]
        meta = {
            "season": first.get("season", 2026),
            "round_number": first.get("round_number", 0),
            "event_name": first.get("event_name", first.get("circuit", "Unknown")),
            "circuit": first.get("circuit", "Unknown"),
            "session_type": first.get("session_type", "Q"),
            "driver": first.get("driver", "UNK"),
            "team": first.get("team", "Unknown"),
            "lap_number": first.get("lap_number", 1),
            "lap_time_s": first.get("lap_time_s", np.nan),
            "data_source": first.get("data_source", "FastF1"),
            "air_temp_c": first.get("air_temp_c", np.nan),
            "track_temp_c": first.get("track_temp_c", np.nan),
            "humidity_pct": first.get("humidity_pct", np.nan),
            "pressure_hpa": first.get("pressure_hpa", np.nan),
            "wind_speed_ms": first.get("wind_speed_ms", np.nan),
            "rainfall": first.get("rainfall", np.nan),
        }
        try:
            rows.append(extract_lap_features(grp, meta=meta, assumptions=assumptions))
        except Exception:
            continue

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["lap_id"]).reset_index(drop=True)
