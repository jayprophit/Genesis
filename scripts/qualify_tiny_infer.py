#!/usr/bin/env python3
"""Stage 70 qualification: reload checkpoint in a fresh process and run genuine inference."""
from __future__ import annotations
import json, resource, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import torch
from genesis_model.checkpoint import load_checkpoint, inspect_checkpoint
from genesis_model.generate import generate_text
from genesis_model.eval import perplexity
from genesis_model.agent import GenesisAgent, Backend
from genesis_model.tools import default_registry
from genesis_model.runtime import demo
from genesis_model.qualification_evidence import validate_training, checkpoint_sha256

ckpt = ROOT / "qualification-artifacts/tiny-genesis/genesis.pt"
train_report = validate_training(ROOT)
info = inspect_checkpoint(ckpt)
model, tokenizer, meta = load_checkpoint(ckpt)
prompt = "Genesis learns"
started = time.time()
completion = generate_text(model, tokenizer, prompt, max_new_tokens=32, temperature=0.2, top_k=20, top_p=0.9)
gen_seconds = time.time() - started
started2 = time.time()
completion_greedy = generate_text(model, tokenizer, prompt, max_new_tokens=24, temperature=0.0, top_k=1, top_p=1.0)
gen2_seconds = time.time() - started2
seed = (ROOT / "data/corpus/genesis_seed.txt").read_text(encoding="utf-8")
training_probe = seed[len(seed) // 2:]
ppl = perplexity(model, tokenizer, training_probe, block_size=32, max_blocks=2)

class LocalModelBackend(Backend):
    def generate(self, messages, tools=None):
        last = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        return generate_text(model, tokenizer, last[:80] or "Genesis", max_new_tokens=8, temperature=0.0, top_k=1, top_p=1.0)

agent_started = time.time()
agent_result = GenesisAgent(LocalModelBackend(), default_registry(), workspace=ROOT, max_steps=1).run("Say hello in one short sentence.")
agent_seconds = time.time() - agent_started
import tempfile
with tempfile.TemporaryDirectory() as td:
    runtime_out = demo(td)

report = {
    "schema": "genesis.model-qualification-inference/v2",
    "scope": "fresh-process reloaded tiny qualification checkpoint; genuine neural inference, not production model",
    "torch": torch.__version__, "checkpoint_sha256_expected_from_train": train_report["checkpoint_sha256"],
    "checkpoint_sha256_observed": checkpoint_sha256(ROOT)[0],
    "parameters": info["parameters"], "format_version": info["format_version"],
    "meta_steps": getattr(meta, "steps", None), "meta_tokens_seen": getattr(meta, "tokens_seen", None),
    "prompt": prompt, "completion": completion, "max_new_tokens": 32,
    "generation_seconds": round(gen_seconds, 4),
    "completion_greedy": completion_greedy, "generation_greedy_seconds": round(gen2_seconds, 4),
    "evaluation_classification": "TRAINING_CORPUS_SMOKE_NOT_HELDOUT",
    "training_corpus_probe_perplexity": ppl,
    "agent_request_response": {"answer": agent_result.answer, "steps": agent_result.steps, "seconds": round(agent_seconds, 4)},
    "runtime_demo_verified": bool(runtime_out["snapshot"]["identity_verified"] and runtime_out["snapshot"]["ghost_verified"]),
    "max_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    "device": "cpu",
}
out = ROOT / "qualification-artifacts/infer-report.json"
out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
print(json.dumps({k: report[k] for k in ("schema","parameters","completion","completion_greedy","generation_seconds","runtime_demo_verified")}, sort_keys=True))
