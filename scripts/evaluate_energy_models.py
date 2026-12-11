"""scripts/evaluate_energy_models.py — Print saved evaluation metrics & model status."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from energy.evaluate import evaluate_saved_models


def main() -> int:
    report = evaluate_saved_models()
    status = report["status"]
    metrics = report["metrics"]
    metadata = report["metadata"]

    print("=== LatentLap Energy ML Model Status ===")
    for key, info in status.items():
        print(f"  {info['label']:<15} status={info['status']}  version={info.get('version') or '—'}")

    if not metrics:
        print("\nNo evaluation metrics saved yet. Run scripts/train_energy_models.py first.")
        return 0

    print(f"\nTrained at: {metadata.get('trained_at', '—')}")
    print(f"Validation: {metrics.get('validation_approach', '—')}")
    print(f"Samples:    train={metrics.get('train_samples', 0)}, test={metrics.get('test_samples', 0)}")
    print("\nHeld-out test metrics:")
    for name, m in metrics.get("models", {}).items():
        print(
            f"  {name:<15} MAE={m['mae']:.4f} | MSE={m['mse']:.4f} | "
            f"RMSE={m['rmse']:.4f} | R2={m['r2']:.4f}"
        )
    for name, m in metrics.get("baselines", {}).items():
        print(
            f"  {name:<15} MAE={m['mae']:.4f} | MSE={m['mse']:.4f} | "
            f"RMSE={m['rmse']:.4f} | R2={m['r2']:.4f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
