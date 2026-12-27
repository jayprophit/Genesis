#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.jepa_v3 import run_hybrid_demonstration

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default="docs/evidence/stage93-jepa-v3-hybrid.json"); a = ap.parse_args()
    rep = run_hybrid_demonstration(a.seed, Path(a.out))
    print(json.dumps({"selected": rep["selection"]["selected"], "test_metrics": rep["test_metrics"],
                      "validation_summary": [{k: c[k] for k in ("name", "validation")} for c in rep["selection"]["validation_candidates"]]}, indent=1)); return 0
if __name__ == "__main__": raise SystemExit(main())
