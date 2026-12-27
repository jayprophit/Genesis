#!/usr/bin/env python3
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.jepa_v3 import run_hybrid_benchmark

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", default="2026-2045")
    ap.add_argument("--out", default="docs/evidence/stage94-v3-hybrid-benchmark.json"); a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-")); t0 = time.time()
    rep = run_hybrid_benchmark(list(range(lo, hi + 1)), out_path=Path(a.out))
    print(json.dumps({"summary": rep["summary"], "duration_seconds": round(time.time()-t0, 2)}, indent=1)); return 0
if __name__ == "__main__": raise SystemExit(main())
