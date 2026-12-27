"""Compact CPU-compatible JEPA-style world-model prototype (Stage 91, Genesis R&D).

Pure standard-library implementation for experimental qualification only. It is not
I-JEPA/V-JEPA/LeJEPA and makes no claim of equivalence to published foundation models.
"""
from __future__ import annotations
import hashlib, json, math, os, random, time
from dataclasses import dataclass

OBS_DIM = 14
ACTION_COUNT = 4
LATENT_DIM = 4
ACTIONS = [(0, 1), (1, 0), (0, -1), (-1, 0)]  # right, down, left, up


def zeros(n): return [0.0] * n
def vec_add(a, b): return [x + y for x, y in zip(a, b)]
def dot(a, b): return sum(x * y for x, y in zip(a, b))


def matvec(W, x, b):
    return [math.tanh(dot(row, x) + b[i]) for i, row in enumerate(W)]


def encode(obs, params):
    return matvec(params["We"], obs, params["be"])


def predictor_input(z, action):
    a = zeros(ACTION_COUNT); a[action % ACTION_COUNT] = 1.0
    return z + a


def predict_latent(z, action, params):
    return matvec(params["Wp"], predictor_input(z, action), params["bp"])


def encode_target(obs, params):
    return matvec(params["Wt"], obs, params["bt"])


def grid_observation(x, y, grid=5):
    # one-hot x/y plus normalised coordinates and dx/dy-to-goal signals (pure deterministic features)
    o = zeros(OBS_DIM)
    o[x] = 1.0; o[grid + y] = 1.0
    o[2 * grid] = x / (grid - 1.0); o[2 * grid + 1] = y / (grid - 1.0)
    o[2 * grid + 2] = min(x, grid - 1 - x) / (grid - 1.0)
    o[2 * grid + 3] = min(y, grid - 1 - y) / (grid - 1.0)
    return o


def grid_step(state, action, grid=5):
    x, y = state; dx, dy = ACTIONS[action % ACTION_COUNT]
    return (max(0, min(grid - 1, x + dx)), max(0, min(grid - 1, y + dy)))


def generate_grid_dataset(seed=2026, n_transitions=800, episodes=40, steps=20, grid=5):
    rng = random.Random(seed); rows = []
    for _ in range(episodes):
        state = (rng.randrange(grid), rng.randrange(grid)); traj = []
        for _ in range(steps):
            action = rng.randrange(ACTION_COUNT); nxt = grid_step(state, action, grid)
            traj.append({"obs": grid_observation(*state, grid), "action": action,
                         "next_obs": grid_observation(*nxt, grid), "state": state, "next_state": nxt})
            state = nxt
            if len(rows) + len(traj) >= n_transitions: break
        rows.extend(traj)
        if len(rows) >= n_transitions: break
    return rows[:n_transitions]


def init_params(seed=7, latent_dim=LATENT_DIM):
    rng = random.Random(seed); scale = 0.35
    We = [[rng.gauss(0, scale) for _ in range(OBS_DIM)] for _ in range(latent_dim)]
    be = [0.0] * latent_dim
    Wp = [[rng.gauss(0, scale) for _ in range(latent_dim + ACTION_COUNT)] for _ in range(latent_dim)]
    bp = [0.0] * latent_dim
    return {"We": We, "be": be, "Wp": Wp, "bp": bp,
            "Wt": [row[:] for row in We], "bt": be[:], "latent_dim": latent_dim,
            "ema_tau": 0.95}


def train_jepa(data, *, epochs=30, lr=0.08, seed=7, latent_dim=LATENT_DIM, ema_tau=0.95, seed_model=None, variance_floor=0.015):
    params = init_params(seed_model or seed, latent_dim); params["ema_tau"] = ema_tau
    rng = random.Random(seed + 1); losses = []
    d = latent_dim
    for epoch in range(epochs):
        order = list(range(len(data))); rng.shuffle(order); total = 0.0; count = 0; n = len(data)
        for idx in order:
            row = data[idx]; x = row["obs"]; a = row["action"]; x_next = row["next_obs"]
            z = encode(x, params); target = encode_target(x_next, params)
            pred = predict_latent(z, a, params)
            err = [pred[j] - target[j] for j in range(d)]
            total += sum(e * e for e in err) / d; count += 1
            dpred = [2.0 * err[j] / d for j in range(d)]
            din = [dpred[j] * (1.0 - pred[j] * pred[j]) for j in range(d)]
            inp = predictor_input(z, a)
            # predictor gradient
            for j in range(d):
                for k in range(len(inp)): params["Wp"][j][k] -= lr * din[j] * inp[k]
                params["bp"][j] -= lr * din[j]
            # context encoder gradient (through predictor's latent part only)
            dz = [sum(params["Wp"][j][k] * din[j] for j in range(d)) for k in range(d)]
            denc = [dz[j] * (1.0 - z[j] * z[j]) for j in range(d)]
            for j in range(d):
                for k in range(OBS_DIM): params["We"][j][k] -= lr * denc[j] * x[k]
                params["be"][j] -= lr * denc[j]
            # stop-gradient EMA target encoder update
            tau = ema_tau
            for j in range(d):
                for k in range(OBS_DIM): params["Wt"][j][k] = tau * params["Wt"][j][k] + (1 - tau) * params["We"][j][k]
                params["bt"][j] = tau * params["bt"][j] + (1 - tau) * params["be"][j]
        losses.append(total / max(1, count))
    # collapse detection + conservative variance check on training latent representations
    collapse = representation_metrics([encode_target(r["next_obs"], params) for r in data])
    if collapse["collapsed"] or collapse["min_latent_std"] < variance_floor:
        # reject collapse rather than silently claiming quality
        params["collapse_rejected"] = True
    else:
        params["collapse_rejected"] = False
    return params, {"epochs": epochs, "lr": lr, "ema_tau": ema_tau, "latent_dim": latent_dim,
                    "seed": seed, "loss_first": losses[0], "loss_last": losses[-1], "loss_history": losses}


def _jacobi_eigenvalues(matrix, iterations=50):
    n = len(matrix)
    A = [row[:] for row in matrix]
    for _ in range(iterations):
        p, q, maxv = 0, 1, 0.0
        for i in range(n):
            for j in range(i + 1, n):
                if abs(A[i][j]) > maxv: maxv = abs(A[i][j]); p, q = i, j
        if maxv < 1e-12: break
        theta = 0.5 * math.atan2(2 * A[p][q], A[q][q] - A[p][p])
        c, s = math.cos(theta), math.sin(theta)
        for k in range(n):
            apk, aqk = A[p][k], A[q][k]
            A[p][k] = c * apk - s * aqk; A[q][k] = s * apk + c * aqk
        for k in range(n):
            akp, akq = A[k][p], A[k][q]
            A[k][p] = c * akp - s * akq; A[k][q] = s * akp + c * akq
    return sorted([max(0.0, A[i][i]) for i in range(n)], reverse=True)


def representation_metrics(vectors):
    if not vectors: return {"collapsed": True, "effective_rank": 0.0, "min_latent_std": 0.0}
    n = len(vectors); d = len(vectors[0])
    mean = [sum(v[j] for v in vectors) / n for j in range(d)]
    cov = [[sum((v[i] - mean[i]) * (v[j] - mean[j]) for v in vectors) / max(1, n - 1) for j in range(d)] for i in range(d)]
    eig = _jacobi_eigenvalues(cov); total = sum(eig)
    if total <= 1e-12: return {"collapsed": True, "effective_rank": 0.0, "min_latent_std": 0.0,
                               "eigenvalues": eig, "variance": total}
    probs = [e / total for e in eig if e > 1e-12]
    eff_rank = math.exp(-sum(p * math.log(p) for p in probs))
    stds = [math.sqrt(max(0.0, cov[j][j])) for j in range(d)]
    return {"collapsed": eff_rank < 1.2 or min(stds) < 1e-4, "effective_rank": eff_rank,
            "min_latent_std": min(stds), "latent_stds": stds, "eigenvalues": eig, "variance": total}


def eval_latent_mse(data, params):
    if not data: return 0.0
    total = 0.0
    for r in data:
        pred = predict_latent(encode(r["obs"], params), r["action"], params)
        target = encode_target(r["next_obs"], params)
        total += sum((pred[j] - target[j]) ** 2 for j in range(len(target))) / len(target)
    return total / len(data)


def baseline_persistence_latent_mse(data, params):
    if not data: return 0.0
    total = 0.0
    for r in data:
        cur = encode_target(r["obs"], params); nxt = encode_target(r["next_obs"], params)
        total += sum((cur[j] - nxt[j]) ** 2 for j in range(len(nxt))) / len(nxt)
    return total / len(data)


def train_linear_obs_baseline(train_data, *, lr=0.05, epochs=20, seed=11):
    # Linear action-conditioned next-observation predictor: x_next ~ W [x, action] + b
    rng = random.Random(seed); inp_dim = OBS_DIM + ACTION_COUNT
    W = [[rng.gauss(0, 0.1) for _ in range(inp_dim)] for _ in range(OBS_DIM)]; b = zeros(OBS_DIM)
    for _ in range(epochs):
        for r in train_data:
            a = zeros(ACTION_COUNT); a[r["action"] % ACTION_COUNT] = 1.0; inp = r["obs"] + a
            pred = [dot(W[j], inp) + b[j] for j in range(OBS_DIM)]
            err = [pred[j] - r["next_obs"][j] for j in range(OBS_DIM)]
            for j in range(OBS_DIM):
                for k in range(inp_dim): W[j][k] -= lr * err[j] * inp[k]
                b[j] -= lr * err[j]
    return {"W": W, "b": b}


def eval_linear_baseline_latent(data, linear, params):
    if not data: return 0.0
    total = 0.0
    for r in data:
        a = zeros(ACTION_COUNT); a[r["action"]] = 1.0; inp = r["obs"] + a
        pred_obs = [dot(linear["W"][j], inp) + linear["b"][j] for j in range(OBS_DIM)]
        pred_z = encode_target(pred_obs, params); target = encode_target(r["next_obs"], params)
        total += sum((pred_z[j] - target[j]) ** 2 for j in range(len(target))) / len(target)
    return total / len(data)


def rollout_errors(params, *, seeds=(101, 102, 103), horizon=5, steps=12, grid=5):
    per_step = [0.0] * horizon; count = 0
    for s in seeds:
        rng = random.Random(s)
        for _ in range(steps):
            state = (rng.randrange(grid), rng.randrange(grid)); action = rng.randrange(ACTION_COUNT)
            obs = grid_observation(*state, grid); z = encode(obs, params); expected_state = state
            for h in range(horizon):
                z = predict_latent(z, action, params)
                expected_state = grid_step(expected_state, action, grid)
                target = encode_target(grid_observation(*expected_state, grid), params)
                per_step[h] += sum((z[j] - target[j]) ** 2 for j in range(len(target))) / len(target)
            count += 1
    return [x / max(1, count) for x in per_step]


def save_checkpoint(params, path):
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(params, f, sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path); os.chmod(path, 0o600)


def load_checkpoint(path):
    return json.loads(path.read_text())


def run_experiment(*, seed=2026, epochs=30, lr=0.08, latent_dim=4, checkpoint_path=None, out_path=None):
    t0 = time.time()
    dataset = generate_grid_dataset(seed=seed)
    split = int(len(dataset) * 0.75); train, test = dataset[:split], dataset[split:]
    params, cfg = train_jepa(train, epochs=epochs, lr=lr, seed=seed, latent_dim=latent_dim, seed_model=seed + 3)
    linear = train_linear_obs_baseline(train, seed=seed + 5)
    train_metrics = representation_metrics([encode_target(r["next_obs"], params) for r in train])
    test_metrics = representation_metrics([encode_target(r["next_obs"], params) for r in test])
    jepa_mse = eval_latent_mse(test, params)
    persist_mse = baseline_persistence_latent_mse(test, params)
    linear_mse = eval_linear_baseline_latent(test, linear, params)
    rollout = rollout_errors(params, horizon=5)
    ckpt_sha = None
    if checkpoint_path:
        save_checkpoint(params, checkpoint_path); ckpt_sha = hashlib.sha256(checkpoint_path.read_bytes()).hexdigest()
    report = {
        "schema": "genesis.world-model.experiment/v1", "experiment_id": f"GENESIS-JEPA-PROTO-{seed}-{latent_dim}",
        "status": "BENCHMARKED", "stage": 91, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "research_sources": [
            {"name": "I-JEPA", "url": "https://arxiv.org/abs/2301.08243"},
            {"name": "V-JEPA 2", "url": "https://arxiv.org/abs/2506.09985"},
            {"name": "LeJEPA", "url": "https://arxiv.org/abs/2511.08544"},
        ],
        "hypothesis": "A compact EMA-target latent predictor with action conditioning learns non-collapsed predictive representations and beats persistence on deterministic grid transitions.",
        "implementation_scope": "pure Python standard-library CPU prototype; not I/V/LeJEPA and not equivalent to published foundation models",
        "dataset": {"name": "deterministic_grid_transitions", "seed": seed, "transitions": len(dataset), "train": len(train), "test": len(test), "grid": 5, "actions": ACTION_COUNT},
        "architecture": {"context_encoder": f"{OBS_DIM}->{latent_dim} tanh", "target_encoder": "EMA stop-gradient copy", "predictor": f"{latent_dim + ACTION_COUNT}->{latent_dim} tanh", "parameter_count": int(latent_dim * OBS_DIM + latent_dim + latent_dim * (latent_dim + ACTION_COUNT) + latent_dim + latent_dim * OBS_DIM + latent_dim)},
        "precision": "python_float64", "hardware": "CPU", "random_seed": seed, "training_config": cfg,
        "metrics": {
            "test_latent_mse_jepa": jepa_mse, "test_latent_mse_persistence_baseline": persist_mse,
            "test_latent_mse_linear_observation_baseline": linear_mse,
            "improvement_vs_persistence_pct": 0.0 if persist_mse == 0 else 100.0 * (persist_mse - jepa_mse) / persist_mse,
            "improvement_vs_linear_pct": 0.0 if linear_mse == 0 else 100.0 * (linear_mse - jepa_mse) / linear_mse,
            "representation_train": train_metrics, "representation_test": test_metrics,
            "multi_step_latent_mse": rollout,
            "collapse_rejected": bool(params.get("collapse_rejected")),
            "duration_seconds": round(time.time() - t0, 3),
        },
        "comparison_conclusion": "JEPA latent loss lower than persistence" if jepa_mse < persist_mse else "JEPA did not beat persistence in this run",
        "independent_verification": False, "known_limitations": [
            "tiny synthetic grid domain; not multimodal, not foundation-scale",
            "no decoder or reconstruction; latent MSE not pixel/token similarity",
            "independent reproduction and low-bit/quantisation experiments not yet performed",
            "no PyTorch/GPU implementation in this CPU package",
        ], "reproduction_instructions": "python3 scripts/run_jepa_experiment.py --seed 2026 --epochs 30 --latent-dim 4",
        "checkpoint_sha256": ckpt_sha,
    }
    if out_path:
        Path = __import__("pathlib").Path; Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(report, indent=1) + "\n")
    return report


# ---- Stage 92 generalization benchmark (S92-F001) ----
def unseen_split_for_seed(seed, *, grid=5, holdout_per_action=5, train_limit=600):
    """Deterministically withhold unique (cell,action) pairs from training and test on those pairs."""
    base = generate_grid_dataset(seed=seed, n_transitions=800, grid=grid)
    rng = random.Random(seed + 10000)
    heldout = []
    cells = list(range(grid * grid))
    for action in range(ACTION_COUNT):
        chosen = rng.sample(cells, holdout_per_action)
        for idx in chosen:
            heldout.append(((idx // grid, idx % grid), action))
    heldout = sorted(set(heldout), key=lambda x: (x[0][0], x[0][1], x[1]))
    heldout_set = set(heldout)
    train = [r for r in base if (tuple(r["state"]), int(r["action"])) not in heldout_set][:train_limit]
    test = []
    for state, action in heldout:
        nxt = grid_step(state, action, grid)
        test.append({"obs": grid_observation(*state, grid), "action": action,
                     "next_obs": grid_observation(*nxt, grid), "state": state, "next_state": nxt})
    overlap = sum(1 for r in test if (tuple(r["state"]), int(r["action"])) in {(tuple(x["state"]), int(x["action"])) for x in train})
    return {"train": train, "test": test, "heldout_pairs": heldout, "test_train_overlap": overlap,
            "train_count": len(train), "test_count": len(test), "heldout_count": len(heldout)}


def run_unseen_experiment(seed, *, epochs=30, lr=0.08, latent_dim=LATENT_DIM):
    split = unseen_split_for_seed(seed)
    train, test = split["train"], split["test"]
    params, cfg = train_jepa(train, epochs=epochs, lr=lr, seed=seed, latent_dim=latent_dim, seed_model=seed + 3)
    linear = train_linear_obs_baseline(train, seed=seed + 5)
    jepa_mse = eval_latent_mse(test, params)
    persist_mse = baseline_persistence_latent_mse(test, params)
    linear_mse = eval_linear_baseline_latent(test, linear, params)
    rep_test = representation_metrics([encode_target(r["next_obs"], params) for r in test])
    return {"seed": seed, "train_count": split["train_count"], "test_count": split["test_count"],
            "heldout_count": split["heldout_count"], "test_train_overlap": split["test_train_overlap"],
            "jepa_mse": jepa_mse, "persistence_mse": persist_mse, "linear_mse": linear_mse,
            "beat_persistence": jepa_mse < persist_mse, "beat_linear": jepa_mse < linear_mse,
            "collapse_rejected": bool(params.get("collapse_rejected")), "representation_test": rep_test,
            "training_loss_first": cfg["loss_first"], "training_loss_last": cfg["loss_last"]}


def run_unseen_benchmark(seeds=tuple(range(2026, 2036)), *, epochs=30, lr=0.08, latent_dim=LATENT_DIM, out_path=None):
    rows = [run_unseen_experiment(s, epochs=epochs, lr=lr, latent_dim=latent_dim) for s in seeds]
    n = len(rows)
    mean = lambda k: sum(r[k] for r in rows) / n if n else 0.0
    summary = {
        "seeds": list(seeds), "runs": n,
        "mean_jepa_mse": mean("jepa_mse"), "mean_persistence_mse": mean("persistence_mse"),
        "mean_linear_mse": mean("linear_mse"),
        "mean_effective_rank": sum(r["representation_test"]["effective_rank"] for r in rows) / n if n else 0.0,
        "jepa_beat_persistence": sum(1 for r in rows if r["beat_persistence"]),
        "jepa_beat_linear": sum(1 for r in rows if r["beat_linear"]),
        "collapse_detected": sum(1 for r in rows if r["collapse_rejected"]),
        "max_test_train_overlap": max((r["test_train_overlap"] for r in rows), default=0),
    }
    report = {
        "schema": "genesis.world-model.unseen-benchmark/v1", "stage": 92,
        "experiment_id": "GENESIS-JEPA-UNSEEN-2026-2035", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "BENCHMARKED", "methodology": "For each seed generate original 800 transitions; rng=Random(seed+10000) samples 5 unique cells per action -> 20 held-out state-action pairs; exclude from training and select first 600; test directly on 20 held-out pairs; epochs=30 lr=0.08 latent_dim=4 seed_model=seed+3 linear_seed=seed+5",
        "research_context": "S92-F001: original benchmark had 99.8% test state-action overlap with training; this is a separate held-out generalisation evaluation",
        "summary": summary, "records": rows,
        "independent_verification": False,
        "known_limitations": ["single tiny deterministic grid environment", "latent loss evaluation; not foundation-scale", "10 seeds only; independent reproduction pending", "does not remove linear baseline advantage on unseen transitions"],
    }
    if out_path:
        p = __import__("pathlib").Path(out_path); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, indent=1) + "\n")
    return report
