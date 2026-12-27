#!/usr/bin/env python3
"""Stage 70 qualification: train a small original Genesis checkpoint from repo-owned seed text."""
from __future__ import annotations
import hashlib, json, os, resource, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np, torch
from genesis_model.checkpoint import inspect_checkpoint
from genesis_model.config import ModelConfig, VisionConfig
from genesis_model.train import TrainConfig, train

out_dir = ROOT / "qualification-artifacts"
out_dir.mkdir(parents=True, exist_ok=True)
seed = (ROOT / "data/corpus/genesis_seed.txt").read_text(encoding="utf-8")
readme = (ROOT / "README.md").read_text(encoding="utf-8")[:4000]
arch = (ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")[:4000]
steps = int(os.environ.get("QUALIFY_STEPS", "300"))
if not (1 <= steps <= 2000):
    raise SystemExit("QUALIFY_STEPS must be 1..2000")
corpus_path = out_dir / "qualification-corpus.txt"
corpus_path.write_text((seed + "\n" + readme + "\n" + arch + "\n") * 4, encoding="utf-8")
cfg = TrainConfig(
    steps=steps, batch_size=2, seq_len=32, lr=1.5e-3, warmup_steps=5, log_every=10,
    out_dir=str(out_dir / "tiny-genesis"), device="cpu", seed=7,
    sft_weight=0.0, vision_weight=0.0,
    model=ModelConfig(vocab_size=512, d_model=64, n_layers=2, n_heads=4, n_kv_heads=2,
                      d_ff=172, max_seq_len=64, vision=None),
    notes="Stage 70 qualification checkpoint; small original model, not production Genesis Model",
)
started = time.time()
manifest = train(cfg, corpus_paths=[corpus_path])
elapsed = time.time() - started
ckpt = Path(manifest["checkpoint"])
sha = hashlib.sha256(ckpt.read_bytes()).hexdigest()
info = inspect_checkpoint(ckpt)
report = {
    "schema": "genesis.model-qualification-train/v1",
    "scope": "small qualification checkpoint trained from repo-owned seed corpus; not production weights",
    "torch": torch.__version__, "numpy": np.__version__, "device": "cpu",
    "seed": 7, "steps": manifest.get("steps"), "tokens_seen": manifest.get("tokens_seen"), "requested_steps": steps,
    "elapsed_seconds": round(elapsed, 3), "checkpoint": str(ckpt.relative_to(ROOT)),
    "checkpoint_sha256": sha, "checkpoint_size_bytes": ckpt.stat().st_size,
    "inspect": info, "training_history": manifest.get("history") or manifest.get("training_history"),
    "max_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    "manifest": manifest,
}
(out_dir / "train-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
print(json.dumps({k: report[k] for k in ("schema","torch","numpy","steps","tokens_seen","elapsed_seconds","checkpoint_sha256","checkpoint_size_bytes")}, sort_keys=True))
