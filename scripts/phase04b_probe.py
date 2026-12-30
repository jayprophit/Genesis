"""Phase 04B-1: same-horizon deterministic resume experiment (current checkpoint format)."""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from genesis_model.config import PRESETS, ModelConfig
from genesis_model.train import TrainConfig, train, _lr_at

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("runs/p4b_data")
H44 = Path("runs/p4b_h44")
RES = Path("runs/p4b_resume")
H44.mkdir(parents=True, exist_ok=True)
RES.mkdir(parents=True, exist_ok=True)
sft = ROOT / "data" / "sft" / "tool_use.jsonl"
sft_paths = [sft] if sft.exists() else None
preset = PRESETS["local_1m"]

def cfg(out, save_every):
    model = ModelConfig.from_dict({**preset.to_dict(), "max_seq_len": max(256, preset.max_seq_len)})
    return TrainConfig(
        steps=44, batch_size=2, seq_len=256, lr=3e-3,
        warmup_steps=max(1, min(200, 44 // 100)), grad_accum=1,
        log_every=2, save_every=save_every, max_seconds=0.0,
        out_dir=str(out), device="cpu",
        sft_weight=0.05 if sft_paths else 0.0, vision_weight=0.0,
        shard_path=str(DATA / "corpus.bin"), tokenizer_path=str(DATA / "tokenizer.json"),
        model=model, notes="phase04b same-horizon experiment",
    )

a_manifest = train(cfg(H44, 39), sft_paths=sft_paths, resume_from=None)
b_manifest = train(cfg(RES, 50), sft_paths=sft_paths, resume_from=str(H44 / "step_39.pt"))

pa = torch.load(H44 / "genesis.pt", map_location="cpu", weights_only=True)
pb = torch.load(RES / "genesis.pt", map_location="cpu", weights_only=True)
sa, sb = pa["state_dict"], pb["state_dict"]
keys = sorted(sa)
per = {k: float((sa[k].float() - sb[k].float()).abs().max()) for k in keys}
max_diff = max(per.values()) if per else 0.0
changed = [k for k, v in per.items() if v > 0.0]

def digest(sd):
    h = hashlib.sha256()
    for k in sorted(sd):
        t = sd[k].detach().cpu()
        h.update(k.encode()); h.update(str(tuple(t.shape)).encode()); h.update(str(t.dtype).encode())
        h.update(t.contiguous().reshape(-1).view(torch.uint8).numpy().tobytes())
    return h.hexdigest()

oa, ob = pa.get("optimizer"), pb.get("optimizer")
opt_diff = None
if isinstance(oa, dict) and isinstance(ob, dict):
    best = 0.0
    try:
        for (ka, va), (kb, vb) in zip(oa["state"].items(), ob["state"].items()):
            for name, ta in va.items():
                tb = vb[name]
                if torch.is_tensor(ta) and torch.is_tensor(tb):
                    best = max(best, float((ta.float() - tb.float()).abs().max()))
        opt_diff = best
    except Exception as exc:
        opt_diff = "ERR " + str(exc)[:120]
lrs = {str(s): _lr_at(s, cfg(H44, 39)) for s in range(38, 44)}
out = {
    "experiment": "phase04b-1 same-horizon deterministic resume (current checkpoint format)",
    "horizon_steps": 44, "interrupt_step": 39, "seed": 42,
    "A_steps_this_run": a_manifest.get("steps_this_run"), "A_steps": a_manifest.get("steps"),
    "B_steps_this_run": b_manifest.get("steps_this_run"), "B_start_step": b_manifest.get("start_step"),
    "tensors": len(keys), "tensors_differing": len(changed),
    "digest_A": digest(sa), "digest_B": digest(sb),
    "max_abs_param_diff": max_diff, "tolerance_declared": 1e-6,
    "within_tolerance": max_diff <= 1e-6,
    "optimizer_state_max_abs_diff": opt_diff,
    "worst_tensors": sorted(per.items(), key=lambda kv: -kv[1])[:5],
    "lr_trace_38_to_43": lrs,
}
ev = Path("docs/evidence/phase04b_same_horizon.json")
ev.parent.mkdir(parents=True, exist_ok=True)
ev.write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=1)[:3500])
