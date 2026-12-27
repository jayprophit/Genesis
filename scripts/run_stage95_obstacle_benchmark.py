#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.stage95_env import run_obstacle_benchmark

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", default="2026-2030"); ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--out", default="docs/evidence/stage95-obstacle-unseen-benchmark.json"); a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-")); rep = run_obstacle_benchmark(list(range(lo, hi + 1)), epochs=a.epochs, out_path=Path(a.out))
    print(json.dumps({"summary": rep["summary"], "duration_seconds": rep["duration_seconds"]}, indent=1)); return 0
if __name__ == "__main__": raise SystemExit(main())
