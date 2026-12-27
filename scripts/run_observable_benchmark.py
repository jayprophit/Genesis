#!/usr/bin/env python3
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.observable import run_observable_benchmark

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", default="2026-2045"); ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--out", default="docs/evidence/stage93-observable-benchmark.json"); a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-")); t0 = time.time()
    rep = run_observable_benchmark(list(range(lo, hi + 1)), epochs=a.epochs, out_path=Path(a.out))
    s = rep["summary"]
    print(json.dumps({"heldout_predictions": rep["heldout_predictions"],
                      "persistence": s["persistence"], "linear_observation": s["linear_observation"],
                      "jepa_v1": {k: s["jepa_v1"][k] for k in ("correct", "accuracy", "mean_manhattan_error", "mean_confidence")},
                      "jepa_v2": {k: s["jepa_v2"][k] for k in ("correct", "accuracy", "mean_manhattan_error", "mean_confidence")},
                      "movement_baseline": s["movement_baseline"], "paired_v1_minus_v2": s["paired_per_seed_v1_minus_v2_accuracy"],
                      "duration_seconds": round(time.time()-t0, 2)}, indent=1)); return 0
if __name__ == "__main__": raise SystemExit(main())
