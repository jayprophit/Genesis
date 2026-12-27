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
def _env_int(name, default, low, high):
    v = int(os.environ.get(name, str(default)))
    if not (low <= v <= high):
        raise SystemExit(f"{name} must be {low}..{high}")
    return v
d_model = _env_int("QUALIFY_DIM", 64, 16, 384)
n_layers = _env_int("QUALIFY_LAYERS", 2, 1, 8)
n_heads = _env_int("QUALIFY_HEADS", 4, 1, 12)
n_kv_heads = _env_int("QUALIFY_KV_HEADS", 2, 1, n_heads)
d_ff = _env_int("QUALIFY_FF", 172, 32, 1536)
seq_len = _env_int("QUALIFY_SEQ_LEN", 32, 8, 128)
max_seq_len = _env_int("QUALIFY_MAX_SEQ_LEN", 64, seq_len, 256)
lr = float(os.environ.get("QUALIFY_LR", "1.5e-3"))
corpus_mode = os.environ.get("QUALIFY_CORPUS", "seed")
corpus_chars = _env_int("QUALIFY_CORPUS_CHARS", 200000, 1000, 2000000)
corpus_parts = []
corpus_files = []
if corpus_mode == "repo_docs":
    # Repo-owned documentation corpus with provenance hashes; no third-party data.
    candidates = [ROOT / "data/corpus/genesis_seed.txt", ROOT / "README.md", ROOT / "ARCHITECTURE.md"]
    candidates += sorted((ROOT / "docs").glob("*.md"))
    total = 0
    for p in candidates:
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        take = min(len(text), max(0, corpus_chars - total))
        if take <= 0:
            break
        corpus_parts.append(text[:take])
        corpus_files.append({"path": str(p.relative_to(ROOT)), "chars": take,
                             "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()})
        total += take
else:
    corpus_parts = [seed, readme, arch]
    corpus_files = [{"path": "data/corpus/genesis_seed.txt", "chars": len(seed)},
                    {"path": "README.md", "chars": len(readme)}, {"path": "ARCHITECTURE.md", "chars": len(arch)}]
corpus_text = "\n".join(corpus_parts) + "\n"
corpus_path = out_dir / "qualification-corpus.txt"
corpus_path.write_text(corpus_text * 4, encoding="utf-8")
cfg = TrainConfig(
    steps=steps, batch_size=2, seq_len=seq_len, lr=lr, warmup_steps=5, log_every=10,
    out_dir=str(out_dir / "tiny-genesis"), device="cpu", seed=7,
    sft_weight=0.0, vision_weight=0.0,
    model=ModelConfig(vocab_size=512, d_model=d_model, n_layers=n_layers, n_heads=n_heads,
                      n_kv_heads=n_kv_heads, d_ff=d_ff, max_seq_len=max_seq_len, vision=None),
    notes="Qualification checkpoint; small original model, not production Genesis Model",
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
    "experiment_config": {"d_model": d_model, "n_layers": n_layers, "n_heads": n_heads,
                          "n_kv_heads": n_kv_heads, "d_ff": d_ff, "seq_len": seq_len,
                          "max_seq_len": max_seq_len, "lr": lr, "corpus_mode": corpus_mode,
                          "corpus_chars": corpus_chars, "corpus_files": corpus_files},
    "elapsed_seconds": round(elapsed, 3), "checkpoint": str(ckpt.relative_to(ROOT)),
    "checkpoint_sha256": sha, "checkpoint_size_bytes": ckpt.stat().st_size,
    "inspect": info, "training_history": manifest.get("history") or manifest.get("training_history"),
    "max_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    "manifest": manifest,
}
(out_dir / "train-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
print(json.dumps({k: report[k] for k in ("schema","torch","numpy","steps","tokens_seen","elapsed_seconds","checkpoint_sha256","checkpoint_size_bytes")}, sort_keys=True))
