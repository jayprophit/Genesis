#!/usr/bin/env python3
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.jepa import run_unseen_benchmark

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="2026-2035")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--out", default="docs/evidence/stage92-unseen-transition-benchmark.json")
    a = ap.parse_args()
    if "-" in a.seeds:
        lo, hi = map(int, a.seeds.split("-")); seeds = list(range(lo, hi + 1))
    else:
        seeds = [int(x) for x in a.seeds.split(",") if x]
    t0 = time.time(); rep = run_unseen_benchmark(seeds, epochs=a.epochs, out_path=Path(a.out))
    print(json.dumps({"summary": rep["summary"], "duration_seconds": round(time.time()-t0, 2)}, indent=1))
    return 0
if __name__ == "__main__": raise SystemExit(main())
