"""Rebuild matched-distance laps from cached public OpenF1 records."""

import json
import time
from pathlib import Path

import fastf1
import numpy as np
import pandas as pd
import requests
import yaml

from energy.energy_calculator import WorkAssumptions, efficiency_score, positive_work_mj

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache/monza"
OUT = ROOT / "data/lap_work"
CONFIG = ROOT / "config.yaml"
FEATURES = ["brake_m", "minimum_kph", "throttle_change", "full_share"]
KEY = ["year", "driver", "lap"]


def records(session: int, kind: str, driver: int | None = None) -> list[dict]:
    """Cache only complete JSON responses, never silently use other sessions."""
    CACHE.mkdir(parents=True, exist_ok=True)
    params = {"session_key": session}
    if driver is not None:
        params["driver_number"] = driver
    path = CACHE / ("-".join(map(str, params.values())) + f"-{kind}.json")
    if path.exists():
        data = json.loads(path.read_bytes())
    else:
        time.sleep(1)
        response = requests.get(
            f"https://api.openf1.org/v1/{kind}", params=params, timeout=90
        )
        response.raise_for_status()
        data = response.json()
        if data:
            path.write_bytes(response.content)
    if not data or any(r[k] != v for r in data for k, v in params.items()):
        raise ValueError(f"Missing or mismatched records in {path}")
    return data


def align(raw: pd.DataFrame, duration: float, cfg: dict) -> pd.DataFrame:
    """Check edge coverage and internal gaps before any interpolation."""
    t = raw.seconds.to_numpy()
    if len(t) < 2 or raw.isna().any().any() or not np.isfinite(raw.to_numpy()).all():
        raise ValueError("missing reading")
    if np.diff(t).min() <= 0 or np.diff(np.r_[0, t, duration]).max() > cfg["max_gap_s"]:
        raise ValueError("time gap or duplicate")
    raw = raw.reset_index(drop=True)
    if t[0] > 0 or t[-1] < duration:
        raise ValueError("missing boundary coverage")
    tel = fastf1.core.Telemetry(
        {"Speed": raw.speed.to_numpy(), "Time": pd.to_timedelta(t, unit="s")}
    )
    d = tel.integrate_distance().to_numpy()
    length = cfg["length_m"]
    if (np.diff(d) <= 0).any() or abs(d[-1] / length - 1) > cfg["distance_tolerance"]:
        raise ValueError("distance coverage")
    d = d * length / d[-1]
    grid = np.r_[np.arange(0, length, cfg["step_m"]), length]
    idx = np.searchsorted(d, grid, side="right") - 1
    frame = pd.DataFrame(
        {
            "distance_m": grid,
            "seconds": np.interp(grid, d, t),
            "speed": np.interp(grid, d, raw.speed),
            "throttle": np.interp(grid, d, raw.throttle.clip(0, 100)),
            "brake": raw.brake.to_numpy()[idx] > 0,
            "gear": raw.n_gear.to_numpy()[idx],
        }
    )
    frame.attrs["brake_m"] = d[raw.brake.to_numpy() > 0]
    return frame


def summarize(trace: pd.DataFrame, cfg: dict) -> tuple[dict, list[dict]]:
    """Compute work and driving summaries independently on the same grid."""
    x = trace.distance_m.to_numpy()
    ds = np.diff(x)
    work = positive_work_mj(
        x, trace.speed.to_numpy(), WorkAssumptions(**cfg["physics"])
    )
    trace["cumulative_mj"] = np.r_[0, work.cumsum()]
    windows = []
    for name, (a, b) in cfg["sections"].items():
        if a not in x or b not in x or a >= b:
            raise ValueError("Section boundaries must fall on grid points")
        section = trace[trace.distance_m.between(a, b)]
        windows.append(
            {
                "section": name,
                "seconds": section.seconds.iloc[-1] - section.seconds.iloc[0],
                "work_mj": work[(x[:-1] >= a) & (x[:-1] < b)].sum(),
                "minimum_kph": section.speed.min(),
            }
        )
    a, b = cfg["brake_window_m"]
    points = trace.attrs.pop("brake_m")
    braking = points[(points >= a) & (points <= b)]
    throttle = trace.throttle.to_numpy()
    return {
        "work_mj": work.sum(),
        "brake_m": braking[0] if braking.size else np.nan,
        "minimum_kph": windows[0]["minimum_kph"],
        "throttle_change": np.abs(np.diff(throttle)).mean(),
        "full_share": ds[throttle[:-1] >= cfg["full_throttle_pct"]].sum() / x[-1],
        "brake_s": np.diff(trace.seconds)[trace.brake.to_numpy()[:-1]].sum(),
        "shifts": np.count_nonzero(np.diff(trace.gear)),
    }, windows


def build(cfg: dict) -> None:
    """Collect race laps, retaining an exclusion log and lap identifiers."""
    rows, sections, frames, rejected = [], [], [], []
    for year, session in cfg["sessions"].items():
        controls = records(session, "race_control")
        neutral = set()
        start = None
        for c in sorted(controls, key=lambda r: r["date"]):
            msg = c["message"].upper()
            number = c.get("lap_number")
            if number is None:
                continue
            if (
                "SAFETY CAR DEPLOYED" in msg
                or "VSC DEPLOYED" in msg
                or c.get("flag") == "RED"
            ):
                start = number
            if start is not None and ("GREEN" in msg or "VSC ENDING" in msg):
                neutral.update(range(start, number + 2))
                start = None
        if start is not None:
            neutral.update(range(start, 1000))
        for driver in cfg["drivers"]:
            laps, stints, car = [
                records(session, k, driver) for k in ("laps", "stints", "car_data")
            ]
            car = pd.DataFrame(car).set_index("date")[
                ["speed", "throttle", "brake", "n_gear"]
            ]
            car.index = pd.to_datetime(car.index, utc=True, format="mixed")
            car = car.sort_index().astype(float)
            pit = {
                n
                for s in stints
                if s["lap_start"] > 1
                for n in (s["lap_start"] - 1, s["lap_start"])
            }
            for lap in sorted(laps, key=lambda l: l["lap_number"]):
                n = lap["lap_number"]
                key = {"year": year, "driver": driver, "lap": n, "session": session}
                sec = lap["lap_duration"]
                stint = next(
                    (s for s in stints if s["lap_start"] <= n <= s["lap_end"]), None
                )
                sectors = [lap[f"duration_sector_{i}"] for i in range(1, 4)]
                if n == 1 or n in pit or lap["is_pit_out_lap"] or n in neutral:
                    rejected.append(dict(**key, reason="start, pit or neutralised"))
                    continue
                if (
                    not sec
                    or not stint
                    or not lap["date_start"]
                    or (
                        all(sectors)
                        and abs(sum(sectors) - sec) > cfg["sector_tolerance_s"]
                    )
                ):
                    rejected.append(dict(**key, reason="timing or stint"))
                    continue
                begin = pd.Timestamp(lap["date_start"])
                end = begin + pd.Timedelta(seconds=sec)
                raw = car.loc[begin:end].copy()
                count = len(raw)
                for edge in (begin, end):
                    if edge in car.index:
                        continue
                    i = car.index.searchsorted(edge)
                    if 0 < i < len(car):
                        before, after = car.index[i - 1 : i + 1]
                        if (after - before).total_seconds() <= cfg["max_gap_s"]:
                            frac = (edge - before) / (after - before)
                            row = car.iloc[i - 1].astype(float)
                            for col in ("speed", "throttle"):
                                row[col] += frac * (car.iloc[i][col] - row[col])
                            raw.loc[edge] = row
                raw = raw.sort_index()
                raw["seconds"] = (raw.index - begin).total_seconds()
                try:
                    trace = align(raw, sec, cfg)
                except ValueError as exc:
                    rejected.append(dict(**key, reason=str(exc)))
                    continue
                fields, windows = summarize(trace, cfg)
                for sign, label in [(-1, "low_drag_mj"), (1, "high_drag_mj")]:
                    params = cfg["physics"].copy()
                    params["drag_area"] *= 1 + sign * cfg["drag_variation"]
                    fields[label] = positive_work_mj(
                        trace.distance_m.to_numpy(),
                        trace.speed.to_numpy(),
                        WorkAssumptions(**params),
                    ).sum()
                rows.append(
                    dict(
                        **key,
                        lap_s=sec,
                        compound=stint["compound"],
                        stint=stint["stint_number"],
                        samples=count,
                        **fields,
                    )
                )
                frames.append(trace.assign(**key))
                sections.extend(dict(**key, **w) for w in windows)
    if not rows:
        raise ValueError(f"No valid laps: {rejected[:3]}")
    df = pd.DataFrame(rows).sort_values(KEY)
    best = df.groupby(KEY[:2]).lap_s.transform("min")
    df["score"] = [
        efficiency_score(w, t, b, cfg["time_weight"])
        for w, t, b in zip(df.work_mj, df.lap_s, best)
    ]
    OUT.mkdir(exist_ok=True, parents=True)
    df[
        KEY
        + [
            "session",
            "lap_s",
            "compound",
            "stint",
            "samples",
            "work_mj",
            "score",
            "low_drag_mj",
            "high_drag_mj",
        ]
    ].to_csv(OUT / "laps_energy.csv", index=False)
    df[KEY + FEATURES + ["brake_s", "shifts"]].to_csv(OUT / "features.csv", index=False)
    pd.DataFrame(sections).to_csv(OUT / "sections.csv", index=False)
    pd.DataFrame(rejected).to_csv(OUT / "excluded.csv", index=False)
    pd.concat(frames, ignore_index=True).to_parquet(
        OUT / "telemetry_clean.parquet", index=False
    )
    (OUT / "settings.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    print(
        df.groupby(KEY[:2]).agg({"lap": "count", "samples": "sum", "work_mj": "mean"})
    )


if __name__ == "__main__":
    build(yaml.safe_load(CONFIG.read_text()))
