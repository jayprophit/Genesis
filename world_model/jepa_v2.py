"""Genesis JEPA V2 experimental variant (Stage 92). V1 in jepa.py is preserved unchanged.

Controlled variant: wider latent (8 default), linear latent skip path plus nonlinear residual
predictor, action conditioning, EMA stop-gradient target encoder, latent MSE objective.
This is a research variant, not a claim of superiority until measured.
"""
from __future__ import annotations
import json, math, random, time
from pathlib import Path
from . import jepa as v1


def init_v2(seed=7, latent_dim=8):
    rng = random.Random(seed); scale = 0.25; d = latent_dim; u = d + v1.ACTION_COUNT
    return {
        "version": "genesis.jepa.v2",
        "We": [[rng.gauss(0, 0.3) for _ in range(v1.OBS_DIM)] for _ in range(d)], "be": [0.0] * d,
        "Wt": None, "bt": [0.0] * d,
        "A": [[rng.gauss(0, 0.08) for _ in range(u)] for _ in range(d)],  # linear latent skip
        "Wp": [[rng.gauss(0, scale) for _ in range(u)] for _ in range(d)], "bp": [0.0] * d,
        "residual_scale": 0.5, "latent_dim": d, "ema_tau": 0.95,
    }


def train_v2(data, *, epochs=30, lr=0.06, seed=7, latent_dim=8, ema_tau=0.95, residual_scale=0.5, seed_model=None):
    p = init_v2(seed_model or seed, latent_dim); p["ema_tau"] = ema_tau; p["residual_scale"] = residual_scale
    p["Wt"] = [row[:] for row in p["We"]]; p["bt"] = p["be"][:]
    rng = random.Random(seed + 1); d = latent_dim; u = d + v1.ACTION_COUNT; losses = []
    for _ in range(epochs):
        order = list(range(len(data))); rng.shuffle(order); total = 0.0; count = 0
        for idx in order:
            r = data[idx]; x = r["obs"]; a = r["action"]; xn = r["next_obs"]
            z = v1.encode(x, p); target = v1.matvec(p["Wt"], xn, p["bt"])
            inp = v1.predictor_input(z, a)
            lin = [v1.dot(p["A"][j], inp) for j in range(d)]
            res = [math.tanh(v1.dot(p["Wp"][j], inp) + p["bp"][j]) for j in range(d)]
            pred = [lin[j] + residual_scale * res[j] for j in range(d)]
            err = [pred[j] - target[j] for j in range(d)]
            total += sum(e * e for e in err) / d; count += 1
            dp = [2.0 * err[j] / d for j in range(d)]
            # linear skip gradient
            for j in range(d):
                for k in range(u): p["A"][j][k] -= lr * dp[j] * inp[k]
            # residual gradient
            dres = [dp[j] * residual_scale * (1.0 - res[j] * res[j]) for j in range(d)]
            for j in range(d):
                for k in range(u): p["Wp"][j][k] -= lr * dres[j] * inp[k]
                p["bp"][j] -= lr * dres[j]
            # context encoder gradient through both paths
            dz = [sum(p["A"][j][k] * dp[j] for j in range(d)) + sum(p["Wp"][j][k] * dres[j] for j in range(d)) for k in range(d)]
            denc = [dz[j] * (1.0 - z[j] * z[j]) for j in range(d)]
            for j in range(d):
                for k in range(v1.OBS_DIM): p["We"][j][k] -= lr * denc[j] * x[k]
                p["be"][j] -= lr * denc[j]
            # EMA target encoder
            for j in range(d):
                for k in range(v1.OBS_DIM):
                    p["Wt"][j][k] = ema_tau * p["Wt"][j][k] + (1 - ema_tau) * p["We"][j][k]
                p["bt"][j] = ema_tau * p["bt"][j] + (1 - ema_tau) * p["be"][j]
        losses.append(total / max(1, count))
    collapse = v1.representation_metrics([v1.matvec(p["Wt"], r["next_obs"], p["bt"]) for r in data])
    p["collapse_rejected"] = bool(collapse["collapsed"] or collapse["min_latent_std"] < 0.015)
    return p, {"variant": "genesis.jepa.v2", "epochs": epochs, "lr": lr, "ema_tau": ema_tau, "latent_dim": latent_dim,
               "residual_scale": residual_scale, "seed": seed, "loss_first": losses[0], "loss_last": losses[-1]}


def predict_v2(z, action, p):
    inp = v1.predictor_input(z, action); d = len(z)
    lin = [v1.dot(p["A"][j], inp) for j in range(d)]
    res = [math.tanh(v1.dot(p["Wp"][j], inp) + p["bp"][j]) for j in range(d)]
    return [lin[j] + p.get("residual_scale", 0.5) * res[j] for j in range(d)]


def eval_v2(data, p):
    if not data: return 0.0
    total = 0.0
    for r in data:
        z = v1.encode(r["obs"], p); pred = predict_v2(z, r["action"], p)
        target = v1.matvec(p["Wt"], r["next_obs"], p["bt"])
        total += sum((pred[j] - target[j]) ** 2 for j in range(len(target))) / len(target)
    return total / len(data)


def persistence_v2(data, p):
    total = 0.0
    for r in data:
        cur = v1.matvec(p["Wt"], r["obs"], p["bt"]); nxt = v1.matvec(p["Wt"], r["next_obs"], p["bt"])
        total += sum((cur[j] - nxt[j]) ** 2 for j in range(len(nxt))) / len(nxt)
    return total / len(data) if data else 0.0


def run_unseen_v2(seed, *, epochs=30, lr=0.06, latent_dim=8):
    split = v1.unseen_split_for_seed(seed); train, test = split["train"], split["test"]
    p, cfg = train_v2(train, epochs=epochs, lr=lr, seed=seed, latent_dim=latent_dim, seed_model=seed + 3)
    linear = v1.train_linear_obs_baseline(train, seed=seed + 5)
    j = eval_v2(test, p); per = persistence_v2(test, p)
    lin_mse = v1.eval_linear_baseline_latent(test, linear, p)
    rep = v1.representation_metrics([v1.matvec(p["Wt"], r["next_obs"], p["bt"]) for r in test])
    return {"seed": seed, "variant": "genesis.jepa.v2", "latent_dim": latent_dim, "jepa_mse": j,
            "persistence_mse": per, "linear_mse": lin_mse, "beat_persistence": j < per, "beat_linear": j < lin_mse,
            "collapse_rejected": bool(p.get("collapse_rejected")), "representation_test": rep,
            "test_train_overlap": split["test_train_overlap"], "training": cfg}


def run_unseen_v2_benchmark(seeds=tuple(range(2026, 2036)), *, epochs=30, latent_dim=8, out_path=None):
    rows = [run_unseen_v2(s, epochs=epochs, latent_dim=latent_dim) for s in seeds]; n = len(rows)
    avg = lambda k: sum(r[k] for r in rows) / n if n else 0.0
    summary = {"runs": n, "seeds": list(seeds), "latent_dim": latent_dim,
               "mean_jepa_v2_mse": avg("jepa_mse"), "mean_persistence_mse": avg("persistence_mse"), "mean_linear_mse": avg("linear_mse"),
               "mean_effective_rank": sum(r["representation_test"]["effective_rank"] for r in rows) / n if n else 0,
               "beat_persistence": sum(1 for r in rows if r["beat_persistence"]), "beat_linear": sum(1 for r in rows if r["beat_linear"]),
               "collapse_detected": sum(1 for r in rows if r["collapse_rejected"]), "max_test_train_overlap": max((r["test_train_overlap"] for r in rows), default=0)}
    report = {"schema": "genesis.world-model.v2-unseen-benchmark/v1", "stage": 92,
              "experiment_id": f"GENESIS-JEPA-V2-UNSEEN-{seeds[0]}-{seeds[-1]}", "status": "BENCHMARKED",
              "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "methodology": "same 20-pair held-out split as V1; V2 adds wider latent, linear latent skip path and nonlinear residual predictor; controlled comparison against V1 and linear baseline",
              "summary": summary, "records": rows, "independent_verification": False,
              "limitations": ["single synthetic grid environment", "V2 is an experimental variant; results reported even if not superior", "no PyTorch/low-bit/planning yet"]}
    if out_path: Path(out_path).parent.mkdir(parents=True, exist_ok=True); Path(out_path).write_text(json.dumps(report, indent=1) + "\n")
    return report
