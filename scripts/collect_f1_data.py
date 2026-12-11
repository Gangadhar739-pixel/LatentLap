"""scripts/collect_f1_data.py — Controlled CLI for FastF1 historical telemetry collection."""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from energy.data_collector import (
    collect_historical_seasons,
    discover_compatible_seasons,
    discover_events,
    rebuild_processed_features,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect historical F1 telemetry via FastF1 for LatentLap Energy ML."
    )
    parser.add_argument(
        "--seasons",
        nargs="+",
        type=int,
        help="Seasons to collect (e.g., 2024 2025). Compatible seasons: 2018+.",
    )
    parser.add_argument(
        "--all-compatible",
        action="store_true",
        help="Collect across all telemetry-compatible seasons (2018 through current year).",
    )
    parser.add_argument(
        "--sessions",
        nargs="+",
        default=["Q", "R"],
        help="Session codes to collect (e.g., Q R SQ S FP1). Default: Q R.",
    )
    parser.add_argument(
        "--max-events",
        type=int,
        default=None,
        help="Optional cap on number of events per season.",
    )
    parser.add_argument(
        "--max-laps",
        type=int,
        default=1,
        help="Max valid laps per driver per session (default: 1).",
    )
    parser.add_argument(
        "--drivers",
        nargs="+",
        default=None,
        help="Optional driver codes to restrict collection (e.g., VER NOR LEC).",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Re-download sessions already present in manifest.",
    )
    parser.add_argument(
        "--discover-only",
        action="store_true",
        help="List compatible seasons and discovered events without downloading telemetry.",
    )
    parser.add_argument(
        "--include-extracts",
        action="store_true",
        help="Also include committed 2026 store/telemetry extracts when building features.",
    )

    args = parser.parse_args()
    compatible = discover_compatible_seasons()

    if args.all_compatible:
        seasons = compatible
    elif args.seasons:
        seasons = [s for s in args.seasons if s >= 2018]
        skipped = [s for s in args.seasons if s < 2018]
        if skipped:
            print(f"Skipping pre-2018 seasons (no full FastF1 car telemetry): {skipped}")
    else:
        seasons = [compatible[-1]] if compatible else []

    if args.discover_only:
        print(f"Telemetry-compatible seasons (2018+): {compatible}")
        for yr in seasons:
            events = discover_events(yr)
            print(f"\nSeason {yr}: {len(events)} past/available events")
            for ev in events:
                print(f"  R{ev['round_number']:02d} {ev['event_name']} ({ev['circuit']}) -> sessions: {ev['sessions']}")
        return 0

    if not seasons:
        print("No compatible seasons selected.")
        return 1

    print(f"Collecting seasons={seasons}, sessions={args.sessions}, max_laps={args.max_laps}...")

    def _progress(done: int, total: int, msg: str) -> None:
        print(f"[{done}/{total}] {msg}")

    results = collect_historical_seasons(
        seasons=seasons,
        session_types=args.sessions,
        max_events_per_season=args.max_events,
        max_laps_per_driver=args.max_laps,
        drivers=args.drivers,
        force_refresh=args.force_refresh,
        progress_callback=_progress,
    )

    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"\nCollection summary: {counts}")

    feat_df = rebuild_processed_features(include_committed_extracts=args.include_extracts)
    if not feat_df.empty:
        print(f"Processed feature dataset updated: {len(feat_df)} laps.")
    else:
        print("Processed feature dataset is currently empty.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
