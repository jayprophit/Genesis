#!/usr/bin/env python3
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.jepa_v2 import run_unseen_v2_benchmark

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", default="2026-2035"); ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--latent-dim", type=int, default=8); ap.add_argument("--out", default="docs/evidence/stage92-jepa-v2-unseen-benchmark.json")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-")); t0 = time.time()
    rep = run_unseen_v2_benchmark(list(range(lo, hi + 1)), epochs=a.epochs, latent_dim=a.latent_dim, out_path=Path(a.out))
    print(json.dumps({"summary": rep["summary"], "duration_seconds": round(time.time()-t0, 2)}, indent=1)); return 0
if __name__ == "__main__": raise SystemExit(main())
