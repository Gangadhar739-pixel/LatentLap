"""energy/data_collector.py — Controlled FastF1 historical telemetry discovery & collection.

Supports all compatible FastF1 telemetry seasons (2018 through current year).
Important distinction:
- FastF1 full car telemetry (Speed, RPM, Gear, Throttle, Brake, Distance)
  generally begins in 2018. Historical schedules/results exist earlier, but
  this collector explicitly targets telemetry-compatible seasons (2018+) and
  detects unavailable sessions rather than assuming data exists.
- Never runs automatically at app startup. Collection is strictly user-controlled
  via CLI (scripts/collect_f1_data.py) or the Energy Estimation UI.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Callable

import numpy as np
import pandas as pd

from energy.energy_calculator import DEFAULT_ASSUMPTIONS, EnergyAssumptions
from energy.feature_engineering import build_feature_table

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FASTF1_CACHE_DIR = os.path.join(ROOT_DIR, "cache")
ENERGY_DATA_DIR = os.path.join(ROOT_DIR, "data", "energy")
RAW_DIR = os.path.join(ENERGY_DATA_DIR, "raw")
PROCESSED_DIR = os.path.join(ENERGY_DATA_DIR, "processed")
LOGS_DIR = os.path.join(ENERGY_DATA_DIR, "logs")

MANIFEST_PATH = os.path.join(RAW_DIR, "manifest.json")
PROCESSED_FEATURES_PARQUET = os.path.join(PROCESSED_DIR, "lap_features.parquet")
PROCESSED_FEATURES_CSV = os.path.join(PROCESSED_DIR, "lap_features.csv")

MIN_TELEMETRY_SEASON = 2018

SESSION_NAME_TO_CODE = {
    "Practice 1": "FP1",
    "Practice 2": "FP2",
    "Practice 3": "FP3",
    "Qualifying": "Q",
    "Sprint Qualifying": "SQ",
    "Sprint Shootout": "SQ",
    "Sprint": "S",
    "Race": "R",
    "FP1": "FP1",
    "FP2": "FP2",
    "FP3": "FP3",
    "Q": "Q",
    "SQ": "SQ",
    "S": "S",
    "R": "R",
}


def _get_logger() -> logging.Logger:
    os.makedirs(LOGS_DIR, exist_ok=True)
    logger = logging.getLogger("latentlap.energy.collector")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fh = logging.FileHandler(os.path.join(LOGS_DIR, "collection.log"), encoding="utf-8")
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    return logger


def _slugify(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(value).strip()).strip("_") or "Unknown"


def _enable_fastf1_cache():
    import fastf1

    os.makedirs(FASTF1_CACHE_DIR, exist_ok=True)
    fastf1.Cache.enable_cache(FASTF1_CACHE_DIR)
    return fastf1


def discover_compatible_seasons(max_season: int | None = None) -> list[int]:
    """Return telemetry-compatible F1 seasons (2018 through current year)."""
    upper = int(max_season or datetime.now().year)
    if upper < MIN_TELEMETRY_SEASON:
        return []
    return list(range(MIN_TELEMETRY_SEASON, upper + 1))


def load_manifest() -> dict[str, Any]:
    if not os.path.exists(MANIFEST_PATH):
        return {"sessions": {}, "updated_at": None}
    try:
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "sessions" in data:
            return data
    except Exception:
        pass
    return {"sessions": {}, "updated_at": None}


def save_manifest(manifest: dict[str, Any]) -> None:
    os.makedirs(RAW_DIR, exist_ok=True)
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)


def discover_events(season: int) -> list[dict[str, Any]]:
    """Discover F1 events for a given season from FastF1 schedule."""
    if int(season) < MIN_TELEMETRY_SEASON:
        return []
    logger = _get_logger()
    try:
        fastf1 = _enable_fastf1_cache()
        schedule = fastf1.get_event_schedule(int(season), include_testing=False)
        if schedule is None or schedule.empty:
            return []

        events: list[dict[str, Any]] = []
        now_utc = pd.Timestamp.now(tz="UTC")

        for _, row in schedule.iterrows():
            rnd = int(row.get("RoundNumber", 0) or 0)
            if rnd <= 0:
                continue
            event_name = str(row.get("EventName", f"Round {rnd}"))
            country = str(row.get("Country", ""))
            location = str(row.get("Location", ""))
            event_date = row.get("EventDate")

            sessions_found: list[str] = []
            for idx in range(1, 6):
                s_name = row.get(f"Session{idx}")
                if pd.notna(s_name) and str(s_name).strip():
                    code = SESSION_NAME_TO_CODE.get(str(s_name).strip(), str(s_name).strip())
                    s_date = row.get(f"Session{idx}DateUtc")
                    # Detect future unrun sessions
                    if pd.notna(s_date):
                        try:
                            ts = pd.Timestamp(s_date)
                            if ts.tzinfo is None:
                                ts = ts.tz_localize("UTC")
                            if ts > now_utc:
                                continue
                        except Exception:
                            pass
                    if code not in sessions_found:
                        sessions_found.append(code)

            is_past = True
            if pd.notna(event_date):
                try:
                    ev_ts = pd.Timestamp(event_date)
                    if ev_ts.tzinfo is None:
                        ev_ts = ev_ts.tz_localize("UTC")
                    # Allow same-day events if sessions started
                    if ev_ts > now_utc + pd.Timedelta(days=1) and not sessions_found:
                        is_past = False
                except Exception:
                    pass

            if not is_past:
                continue

            events.append(
                {
                    "season": int(season),
                    "round_number": rnd,
                    "event_name": event_name,
                    "circuit": location or country or event_name,
                    "country": country,
                    "location": location,
                    "event_date": str(event_date)[:10] if pd.notna(event_date) else "",
                    "sessions": sessions_found,
                }
            )
        return events
    except Exception as exc:
        logger.warning("Event discovery failed for season %s: %s", season, exc)
        return []


def discover_sessions(season: int, event_name_or_round: str | int) -> list[str]:
    """Return available session codes for a specific season and event."""
    events = discover_events(season)
    target = str(event_name_or_round).strip().casefold()
    for ev in events:
        if (
            str(ev["round_number"]) == target
            or ev["event_name"].casefold() == target
            or ev["circuit"].casefold() == target
        ):
            return ev["sessions"]
    return []


def _session_key(season: int, round_number: int, session_type: str) -> str:
    return f"{int(season)}_R{int(round_number):02d}_{session_type}"


def _raw_session_path(season: int, round_number: int, circuit: str, session_type: str) -> str:
    season_dir = os.path.join(RAW_DIR, f"season={int(season)}")
    os.makedirs(season_dir, exist_ok=True)
    return os.path.join(
        season_dir,
        f"{int(season)}_R{int(round_number):02d}_{_slugify(circuit)}_{session_type}.parquet",
    )


def _extract_weather_snapshot(ff_session, lap_time_ref: Any = None) -> dict[str, float]:
    defaults = {
        "air_temp_c": np.nan,
        "track_temp_c": np.nan,
        "humidity_pct": np.nan,
        "pressure_hpa": np.nan,
        "wind_speed_ms": np.nan,
        "rainfall": np.nan,
    }
    try:
        weather = getattr(ff_session, "weather_data", None)
        if weather is None or weather.empty:
            return defaults
        row = weather.iloc[len(weather) // 2]
        if lap_time_ref is not None and "Time" in weather.columns:
            diffs = (weather["Time"] - lap_time_ref).abs()
            row = weather.loc[diffs.idxmin()]
        return {
            "air_temp_c": float(row["AirTemp"]) if pd.notna(row.get("AirTemp")) else np.nan,
            "track_temp_c": float(row["TrackTemp"]) if pd.notna(row.get("TrackTemp")) else np.nan,
            "humidity_pct": float(row["Humidity"]) if pd.notna(row.get("Humidity")) else np.nan,
            "pressure_hpa": float(row["Pressure"]) if pd.notna(row.get("Pressure")) else np.nan,
            "wind_speed_ms": float(row["WindSpeed"]) if pd.notna(row.get("WindSpeed")) else np.nan,
            "rainfall": float(bool(row["Rainfall"])) if pd.notna(row.get("Rainfall")) else np.nan,
        }
    except Exception:
        return defaults


def collect_session_telemetry(
    season: int,
    event: dict[str, Any] | str | int,
    session_type: str = "Q",
    drivers: list[str] | None = None,
    max_laps_per_driver: int = 2,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Download and persist raw FastF1 telemetry for one session, preventing duplicates.

    Returns a status dict: ``{status, key, path, n_laps, n_rows, message}``.
    """
    logger = _get_logger()
    if int(season) < MIN_TELEMETRY_SEASON:
        return {
            "status": "unsupported",
            "key": "",
            "path": "",
            "n_laps": 0,
            "n_rows": 0,
            "message": f"Season {season} is before {MIN_TELEMETRY_SEASON}; full FastF1 car telemetry is unavailable.",
        }

    if isinstance(event, dict):
        ev_meta = event
    else:
        events = discover_events(season)
        target = str(event).strip().casefold()
        ev_meta = next(
            (
                e
                for e in events
                if str(e["round_number"]) == target
                or e["event_name"].casefold() == target
                or e["circuit"].casefold() == target
            ),
            {
                "season": int(season),
                "round_number": int(event) if str(event).isdigit() else 0,
                "event_name": str(event),
                "circuit": str(event),
            },
        )

    rnd = int(ev_meta.get("round_number", 0) or 0)
    circuit = str(ev_meta.get("circuit") or ev_meta.get("event_name") or "Unknown")
    event_name = str(ev_meta.get("event_name") or circuit)
    key = _session_key(season, rnd, session_type)
    out_path = _raw_session_path(season, rnd, circuit, session_type)

    manifest = load_manifest()
    if not force_refresh and key in manifest["sessions"] and os.path.exists(out_path):
        existing = manifest["sessions"][key]
        return {
            "status": "skipped_existing",
            "key": key,
            "path": out_path,
            "n_laps": int(existing.get("n_laps", 0)),
            "n_rows": int(existing.get("n_rows", 0)),
            "message": f"Already collected {key}; skipping duplicate download.",
        }

    try:
        fastf1 = _enable_fastf1_cache()
        identifier = rnd if rnd > 0 else event_name
        ff_session = fastf1.get_session(int(season), identifier, session_type)
        try:
            ff_session.load(telemetry=True, weather=True, messages=False)
        except Exception:
            ff_session.load(telemetry=True, weather=False, messages=False)

        laps = getattr(ff_session, "laps", None)
        if laps is None or laps.empty:
            msg = f"No laps published for {key}."
            logger.info(msg)
            return {"status": "unavailable", "key": key, "path": "", "n_laps": 0, "n_rows": 0, "message": msg}

        # Filter to clean timed laps where possible
        valid_laps = laps[laps["LapTime"].notna()].copy()
        if "IsAccurate" in valid_laps.columns:
            acc = valid_laps[valid_laps["IsAccurate"] == True]  # noqa: E712
            if not acc.empty:
                valid_laps = acc
        if "PitOutTime" in valid_laps.columns:
            no_pit_out = valid_laps[valid_laps["PitOutTime"].isna()]
            if not no_pit_out.empty:
                valid_laps = no_pit_out
        if "PitInTime" in valid_laps.columns:
            no_pit_in = valid_laps[valid_laps["PitInTime"].isna()]
            if not no_pit_in.empty:
                valid_laps = no_pit_in

        if valid_laps.empty:
            valid_laps = laps[laps["LapTime"].notna()].copy()
        if valid_laps.empty:
            msg = f"No timed laps available for {key}."
            logger.info(msg)
            return {"status": "unavailable", "key": key, "path": "", "n_laps": 0, "n_rows": 0, "message": msg}

        avail_drivers = sorted(valid_laps["Driver"].dropna().astype(str).unique().tolist())
        selected_drivers = (
            [d for d in drivers if d in avail_drivers]
            if drivers
            else avail_drivers
        )

        frames: list[pd.DataFrame] = []
        laps_collected = 0
        seen_lap_keys: set[tuple[str, int]] = set()

        for drv in selected_drivers:
            drv_laps = valid_laps[valid_laps["Driver"].astype(str) == drv].sort_values("LapTime")
            if drv_laps.empty:
                continue
            picked = drv_laps.head(max(1, int(max_laps_per_driver)))
            for _, lap_row in picked.iterrows():
                lap_num = int(lap_row.get("LapNumber", 0) or 0)
                if (drv, lap_num) in seen_lap_keys:
                    continue
                try:
                    tel = lap_row.get_telemetry().copy()
                except Exception:
                    try:
                        tel = lap_row.get_car_data().add_distance().copy()
                    except Exception:
                        continue
                if tel is None or tel.empty or "Speed" not in tel.columns:
                    continue

                if "Distance" not in tel.columns:
                    continue
                tel["Distance"] = pd.to_numeric(tel["Distance"], errors="coerce")
                tel = tel.dropna(subset=["Distance", "Speed"]).reset_index(drop=True)
                if len(tel) < 10:
                    continue

                d0 = float(tel["Distance"].iloc[0])
                dist = tel["Distance"].to_numpy(dtype=float) - d0
                max_d = max(float(dist[-1]), 1.0)
                rel_dist = (
                    pd.to_numeric(tel["RelativeDistance"], errors="coerce").to_numpy(dtype=float)
                    if "RelativeDistance" in tel.columns
                    else dist / max_d
                )

                if "Time" in tel.columns and pd.api.types.is_timedelta64_dtype(tel["Time"]):
                    time_s = tel["Time"].dt.total_seconds().to_numpy(dtype=float)
                    time_s = time_s - time_s[0]
                    dt_s = np.diff(time_s, prepend=0.0)
                else:
                    time_s = np.cumsum(np.diff(dist, prepend=0.0) / np.maximum(tel["Speed"].to_numpy(dtype=float) / 3.6, 1.0))
                    dt_s = np.diff(time_s, prepend=0.0)

                lap_time_td = lap_row.get("LapTime")
                lap_time_s = float(lap_time_td.total_seconds()) if pd.notna(lap_time_td) else float(time_s[-1])
                team = str(lap_row.get("Team", "Unknown") or "Unknown")
                weather = _extract_weather_snapshot(ff_session, lap_row.get("Time"))

                lap_df = pd.DataFrame(
                    {
                        "season": int(season),
                        "round_number": rnd,
                        "event_name": event_name,
                        "circuit": circuit,
                        "session_type": session_type,
                        "driver": drv,
                        "team": team,
                        "lap_number": lap_num,
                        "lap_time_s": lap_time_s,
                        "data_source": "FastF1",
                        "Distance": dist,
                        "RelativeDistance": rel_dist,
                        "Time": time_s,
                        "DeltaTime": dt_s,
                        "Speed": pd.to_numeric(tel["Speed"], errors="coerce").to_numpy(dtype=float),
                        "RPM": pd.to_numeric(tel["RPM"], errors="coerce").to_numpy(dtype=float)
                        if "RPM" in tel.columns
                        else np.nan,
                        "Gear": pd.to_numeric(tel["nGear"], errors="coerce").to_numpy(dtype=float)
                        if "nGear" in tel.columns
                        else np.nan,
                        "Throttle": pd.to_numeric(tel["Throttle"], errors="coerce").to_numpy(dtype=float)
                        if "Throttle" in tel.columns
                        else np.nan,
                        "Brake": pd.to_numeric(tel["Brake"], errors="coerce").fillna(0).astype(float).to_numpy()
                        if "Brake" in tel.columns
                        else 0.0,
                        **weather,
                    }
                )
                frames.append(lap_df)
                seen_lap_keys.add((drv, lap_num))
                laps_collected += 1

        if not frames:
            msg = f"Telemetry channels unavailable for {key}."
            logger.info(msg)
            return {"status": "unavailable", "key": key, "path": "", "n_laps": 0, "n_rows": 0, "message": msg}

        session_raw_df = pd.concat(frames, ignore_index=True)
        session_raw_df.to_parquet(out_path, index=False)

        manifest["sessions"][key] = {
            "season": int(season),
            "round_number": rnd,
            "event_name": event_name,
            "circuit": circuit,
            "session_type": session_type,
            "path": os.path.relpath(out_path, ROOT_DIR),
            "n_laps": laps_collected,
            "n_rows": int(len(session_raw_df)),
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        save_manifest(manifest)
        logger.info("Collected %s: %d laps (%d rows)", key, laps_collected, len(session_raw_df))

        return {
            "status": "collected",
            "key": key,
            "path": out_path,
            "n_laps": laps_collected,
            "n_rows": int(len(session_raw_df)),
            "message": f"Collected {laps_collected} laps for {key}.",
        }
    except Exception as exc:
        msg = f"Failed to collect {key}: {type(exc).__name__}: {exc}"
        logger.error(msg)
        return {"status": "error", "key": key, "path": "", "n_laps": 0, "n_rows": 0, "message": msg}


def collect_historical_seasons(
    seasons: list[int],
    session_types: list[str] | None = None,
    max_events_per_season: int | None = None,
    max_laps_per_driver: int = 1,
    drivers: list[str] | None = None,
    force_refresh: bool = False,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> list[dict[str, Any]]:
    """Incrementally collect FastF1 telemetry across selected seasons/sessions."""
    session_types = session_types or ["Q", "R"]
    results: list[dict[str, Any]] = []

    jobs: list[tuple[int, dict[str, Any], str]] = []
    for yr in seasons:
        if int(yr) < MIN_TELEMETRY_SEASON:
            continue
        events = discover_events(int(yr))
        if max_events_per_season is not None:
            events = events[: int(max_events_per_season)]
        for ev in events:
            for s in session_types:
                if not ev["sessions"] or s in ev["sessions"]:
                    jobs.append((int(yr), ev, s))

    total = max(len(jobs), 1)
    for idx, (yr, ev, s) in enumerate(jobs, start=1):
        label = f"{yr} R{ev['round_number']:02d} {ev['circuit']} [{s}]"
        if progress_callback:
            progress_callback(idx - 1, total, f"Checking {label}...")
        res = collect_session_telemetry(
            season=yr,
            event=ev,
            session_type=s,
            drivers=drivers,
            max_laps_per_driver=max_laps_per_driver,
            force_refresh=force_refresh,
        )
        results.append(res)
        if progress_callback:
            progress_callback(idx, total, f"{label}: {res['status']}")

    return results


def load_all_raw_telemetry() -> pd.DataFrame:
    """Load all collected raw telemetry parquet files from data/energy/raw."""
    if not os.path.isdir(RAW_DIR):
        return pd.DataFrame()
    frames: list[pd.DataFrame] = []
    for root, _, files in os.walk(RAW_DIR):
        for fn in sorted(files):
            if fn.endswith(".parquet"):
                try:
                    frames.append(pd.read_parquet(os.path.join(root, fn)))
                except Exception:
                    continue
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def rebuild_processed_features(
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
    include_committed_extracts: bool = False,
    export_csv: bool = True,
) -> pd.DataFrame:
    """Build and save the processed lap-level feature dataset from raw telemetry."""
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    raw_df = load_all_raw_telemetry()

    if raw_df.empty and not include_committed_extracts:
        return pd.DataFrame()

    frames: list[pd.DataFrame] = []
    if not raw_df.empty:
        frames.append(build_feature_table(raw_df, assumptions=assumptions))

    if include_committed_extracts:
        ext_df = load_committed_extracts_features(assumptions=assumptions)
        if not ext_df.empty:
            frames.append(ext_df)

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["lap_id"]).reset_index(drop=True)
    combined.to_parquet(PROCESSED_FEATURES_PARQUET, index=False)
    if export_csv:
        combined.to_csv(PROCESSED_FEATURES_CSV, index=False)
    return combined


def load_processed_features() -> pd.DataFrame:
    """Load processed lap-level feature table if it exists."""
    if os.path.exists(PROCESSED_FEATURES_PARQUET):
        try:
            return pd.read_parquet(PROCESSED_FEATURES_PARQUET)
        except Exception:
            pass
    if os.path.exists(PROCESSED_FEATURES_CSV):
        try:
            return pd.read_csv(PROCESSED_FEATURES_CSV)
        except Exception:
            pass
    return pd.DataFrame()


def load_committed_extracts_features(
    assumptions: EnergyAssumptions = DEFAULT_ASSUMPTIONS,
) -> pd.DataFrame:
    """Convert existing committed 2026 store/telemetry/*.json extracts into lap feature rows."""
    from config import CARS, CIRCUITS
    from energy.feature_engineering import extract_lap_features
    from fetcher import EXTRACT_DIR, list_telemetry_extracts, load_telemetry_extract

    if not os.path.isdir(EXTRACT_DIR):
        return pd.DataFrame()

    extracts = list_telemetry_extracts(year=2026)
    rows: list[dict[str, Any]] = []
    for circuit, sessions in extracts.items():
        cfg = CIRCUITS.get(circuit, {})
        for sess in sessions:
            df = load_telemetry_extract(circuit, sess, year=2026)
            if df is None or df.empty:
                continue
            drv = str(df["Driver"].iloc[0]) if "Driver" in df.columns else "UNK"
            team = CARS.get(drv, {}).get("team", "Unknown")
            meta = {
                "season": 2026,
                "round_number": int(cfg.get("round", 0) or 0),
                "event_name": cfg.get("fastf1_name", f"{circuit} Grand Prix"),
                "circuit": circuit,
                "session_type": sess,
                "driver": drv,
                "team": team,
                "lap_number": 1,
                "lap_time_s": float(df["LapTime"].iloc[0]) if "LapTime" in df.columns else np.nan,
                "data_source": "CommittedExtract",
                "air_temp_c": cfg.get("avg_temp_c", np.nan),
            }
            try:
                rows.append(extract_lap_features(df, meta=meta, assumptions=assumptions))
            except Exception:
                continue

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["lap_id"]).reset_index(drop=True)
