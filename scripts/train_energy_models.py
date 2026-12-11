"""scripts/train_energy_models.py — Train Random Forest & XGBoost energy ML models."""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from energy.data_collector import load_processed_features, rebuild_processed_features
from energy.train import train_energy_models


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Train Random Forest and XGBoost energy estimation models for LatentLap."
    )
    parser.add_argument(
        "--rebuild-features",
        action="store_true",
        help="Rebuild processed lap_features.parquet from raw data before training.",
    )
    parser.add_argument(
        "--include-extracts",
        action="store_true",
        help="Include committed 2026 store/telemetry extracts if rebuilding features.",
    )
    parser.add_argument(
        "--group-col",
        default="event_id",
        choices=["event_id", "season"],
        help="Grouping column for leak-free train/test split (default: event_id).",
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.25,
        help="Fraction of groups held out for testing (default: 0.25).",
    )
    parser.add_argument(
        "--no-tune",
        action="store_true",
        help="Skip RandomizedSearchCV tuning for faster training.",
    )

    args = parser.parse_args()

    if args.rebuild_features:
        df = rebuild_processed_features(include_committed_extracts=args.include_extracts)
    else:
        df = load_processed_features()
        if df.empty and args.include_extracts:
            df = rebuild_processed_features(include_committed_extracts=True)

    if df.empty:
        print(
            "No processed dataset found in data/energy/processed/.\n"
            "Collect FastF1 data first using:\n"
            "  python scripts/collect_f1_data.py --seasons 2024 --sessions Q R\n"
            "Or include committed 2026 extracts with --rebuild-features --include-extracts."
        )
        return 1

    print(f"Training on {len(df)} laps (group_col={args.group_col}, tune={not args.no_tune})...")
    result = train_energy_models(
        dataset=df,
        group_col=args.group_col,
        test_size=args.test_size,
        tune=not args.no_tune,
    )

    metrics = result["metrics"]
    print(f"\nValidation: {metrics['validation_approach']}")
    print(f"Train samples: {metrics['train_samples']} | Test samples: {metrics['test_samples']}")
    print("\nModel Metrics:")
    for name, m in metrics["models"].items():
        print(f"  {name:<15} MAE={m['mae']:.4f} kJ | RMSE={m['rmse']:.4f} kJ | R2={m['r2']:.4f}")
    print("\nBaselines:")
    for name, m in metrics["baselines"].items():
        print(f"  {name:<15} MAE={m['mae']:.4f} kJ | RMSE={m['rmse']:.4f} kJ | R2={m['r2']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
