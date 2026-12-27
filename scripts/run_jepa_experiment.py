#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model.jepa import run_experiment

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--lr", type=float, default=0.08)
    ap.add_argument("--latent-dim", type=int, default=4)
    ap.add_argument("--checkpoint", default="experiments/checkpoints/jepa_proto_seed2026.json")
    ap.add_argument("--out", default="docs/evidence/stage91-jepa-prototype.json")
    a = ap.parse_args()
    rep = run_experiment(seed=a.seed, epochs=a.epochs, lr=a.lr, latent_dim=a.latent_dim,
                         checkpoint_path=Path(a.checkpoint), out_path=Path(a.out))
    print(json.dumps({"experiment_id": rep["experiment_id"], "status": rep["status"],
                      "jepa_latent_mse": rep["metrics"]["test_latent_mse_jepa"],
                      "persistence_mse": rep["metrics"]["test_latent_mse_persistence_baseline"],
                      "linear_mse": rep["metrics"]["test_latent_mse_linear_observation_baseline"],
                      "effective_rank_test": rep["metrics"]["representation_test"]["effective_rank"],
                      "collapse_rejected": rep["metrics"]["collapse_rejected"],
                      "multi_step": rep["metrics"]["multi_step_latent_mse"]}, indent=1))
    return 0
if __name__ == "__main__": raise SystemExit(main())
