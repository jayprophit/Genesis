"""Phase 04C helper: run ONE training path in a fresh process.

Used by the deterministic regression matrix workflow; with the step-addressed
streams candidate on this branch a resumed path must reproduce the
uninterrupted path bitwise for the same configuration.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from genesis_model.config import PRESETS, ModelConfig  # noqa: E402
from genesis_model.train import TrainConfig, train  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--horizon", type=int, default=44)
    ap.add_argument("--interrupt", type=int, required=True)
    ap.add_argument("--grad-accum", type=int, default=1)
    ap.add_argument("--out", required=True)
    ap.add_argument("--resume", default="")
    a = ap.parse_args()

    data = Path("runs/p4b_data")
    sft = ROOT / "data" / "sft" / "tool_use.jsonl"
    sft_paths = [sft] if sft.exists() else None
    preset = PRESETS["local_1m"]
    model = ModelConfig.from_dict({**preset.to_dict(), "max_seq_len": max(256, preset.max_seq_len)})
    cfg = TrainConfig(
        steps=a.horizon, batch_size=2, seq_len=256, lr=3e-3,
        warmup_steps=max(1, min(200, a.horizon // 100)), grad_accum=a.grad_accum,
        log_every=1, save_every=(a.interrupt if not a.resume else 50), max_seconds=0.0,
        out_dir=a.out, device="cpu",
        sft_weight=0.05 if sft_paths else 0.0, vision_weight=0.0,
        shard_path=str(data / "corpus.bin"), tokenizer_path=str(data / "tokenizer.json"),
        model=model, notes="phase04c matrix", seed=a.seed,
    )
    m = train(cfg, sft_paths=sft_paths, resume_from=(a.resume or None))
    print(json.dumps({"steps": m.get("steps"), "steps_this_run": m.get("steps_this_run"), "start_step": m.get("start_step")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
