"""Stage 93 observable-space evaluation and domain-informed movement baseline (S93-F001/F002).

Compares latent predictor quality against actual next grid position decoding on the same
held-out state-action pairs, with deterministic coordinate tie-breaking. Pure stdlib.
"""
from __future__ import annotations
import json, math, time
from pathlib import Path
from . import jepa as v1
from . import jepa_v2 as v2


def _dist2(a, b): return sum((x - y) ** 2 for x, y in zip(a, b))


def codebook_from_training(train, params, encoder_fn):
    states = sorted({(int(r["state"][0]), int(r["state"][1])) for r in train} |
                    {(int(r["next_state"][0]), int(r["next_state"][1])) for r in train})
    entries = []
    for (x, y) in states:
        obs = v1.grid_observation(x, y, 5)
        entries.append({"state": (x, y), "obs": obs, "encoded": encoder_fn(obs, params)})
    return entries


def decode_latent(pred, codebook):
    ranked = sorted((( _dist2(pred, e["encoded"]), e["state"]) for e in codebook))
    best_d, best_s = ranked[0]
    margin = (ranked[1][0] - best_d) if len(ranked) > 1 else 0.0
    confidence = 1.0 / (1.0 + math.sqrt(best_d)) * (1.0 if len(ranked) == 1 else (0.5 + 0.5 * margin / (margin + 1e-9)))
    return best_s, confidence


def decode_observation(obs_pred, codebook):
    ranked = sorted(((_dist2(obs_pred, e["obs"]), e["state"]) for e in codebook))
    return ranked[0][1]


def decode_state_obs(state_obs):
    # grid_observation uses one-hot x/y at indices x and 5+y
    xs = range(5); ys = range(5)
    x = max(xs, key=lambda i: state_obs[i]); y = max(ys, key=lambda j: state_obs[5 + j])
    return (x, y)


def manhattan(a, b): return abs(a[0] - b[0]) + abs(a[1] - b[1])
def euclidean(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])


def movement_table(train):
    counts = {}
    for r in train:
        a = int(r["action"]); s = tuple(r["state"]); ns = tuple(r["next_state"])
        d = (ns[0] - s[0], ns[1] - s[1])
        counts.setdefault(a, {}); counts[a][d] = counts[a].get(d, 0) + 1
    table = {}
    for a in range(v1.ACTION_COUNT):
        if counts.get(a):
            # deterministic tie break by displacement tuple order
            best = sorted(counts[a].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        else:
            best = v1.ACTIONS[a]
        table[a] = best
    return table


def movement_predict(state, action, table, grid=5):
    dx, dy = table[int(action)]
    return (max(0, min(grid - 1, state[0] + dx)), max(0, min(grid - 1, state[1] + dy)))


def _summarize_predictions(rows, key):
    correct = sum(1 for r in rows if r[key]["correct"])
    man = [r[key]["manhattan"] for r in rows]; euc = [r[key]["euclidean"] for r in rows]
    n = len(rows)
    return {"correct": correct, "total": n, "accuracy": correct / n if n else 0.0,
            "mean_manhattan_error": sum(man) / n if n else 0.0,
            "mean_euclidean_error": sum(euc) / n if n else 0.0}


def evaluate_observable_seed(seed, *, epochs=30, grid=5):
    split = v1.unseen_split_for_seed(seed); train, test = split["train"], split["test"]
    p1, _ = v1.train_jepa(train, epochs=epochs, lr=0.08, seed=seed, latent_dim=4, seed_model=seed + 3)
    p2, _ = v2.train_v2(train, epochs=epochs, lr=0.06, seed=seed, latent_dim=8, seed_model=seed + 3)
    linear = v1.train_linear_obs_baseline(train, seed=seed + 5)
    cb1 = codebook_from_training(train, p1, lambda obs, p: v1.encode_target(obs, p))
    cb2 = codebook_from_training(train, p2, lambda obs, p: v1.matvec(p["Wt"], obs, p["bt"]))
    obs_cb = [{"state": e["state"], "obs": e["obs"]} for e in cb1]
    table = movement_table(train); rows = []
    for r in test:
        obs = r["obs"]; a = int(r["action"]); actual = tuple(r["next_state"]); cur = tuple(r["state"])
        # persistence
        ps = cur
        # linear observation predictor
        av = v1.zeros(v1.ACTION_COUNT); av[a] = 1.0; inp = obs + av
        pred_obs = [v1.dot(linear["W"][j], inp) + linear["b"][j] for j in range(v1.OBS_DIM)]
        ls = decode_observation(pred_obs, obs_cb)
        # JEPA V1
        z1 = v1.encode(obs, p1); pred1 = v1.predict_latent(z1, a, p1); s1, conf1 = decode_latent(pred1, cb1)
        # JEPA V2
        z2 = v1.encode(obs, p2); pred2 = v2.predict_v2(z2, a, p2); s2, conf2 = decode_latent(pred2, cb2)
        # movement baseline
        ms = movement_predict(cur, a, table, grid)
        row = {"seed": seed, "state": cur, "action": a, "actual": actual,
               "persistence": {"pred": ps, "correct": ps == actual, "manhattan": manhattan(ps, actual), "euclidean": euclidean(ps, actual)},
               "linear_observation": {"pred": ls, "correct": ls == actual, "manhattan": manhattan(ls, actual), "euclidean": euclidean(ls, actual)},
               "jepa_v1": {"pred": s1, "correct": s1 == actual, "manhattan": manhattan(s1, actual), "euclidean": euclidean(s1, actual), "confidence": conf1},
               "jepa_v2": {"pred": s2, "correct": s2 == actual, "manhattan": manhattan(s2, actual), "euclidean": euclidean(s2, actual), "confidence": conf2},
               "movement_baseline": {"pred": ms, "correct": ms == actual, "manhattan": manhattan(ms, actual), "euclidean": euclidean(ms, actual)}}
        rows.append(row)
    return {"seed": seed, "split": {"train": len(train), "test": len(test), "heldout": split["heldout_count"], "overlap": split["test_train_overlap"]},
            "movement_table": {str(k): list(v) for k, v in table.items()}, "rows": rows}


def _subset_stats(rows, key, predicate):
    sub = [r for r in rows if predicate(r)]
    return _summarize_predictions(sub, key)


def run_observable_benchmark(seeds=tuple(range(2026, 2046)), *, epochs=30, out_path=None):
    t0 = time.time(); per_seed = []; all_rows = []
    for s in seeds:
        res = evaluate_observable_seed(s, epochs=epochs); per_seed.append({"seed": s, "split": res["split"], "movement_table": res["movement_table"]})
        all_rows.extend(res["rows"])
    models = ["persistence", "linear_observation", "jepa_v1", "jepa_v2", "movement_baseline"]
    summary = {}
    for m in models:
        stats = _summarize_predictions(all_rows, m)
        if m in ("jepa_v1", "jepa_v2"):
            confs = [r[m]["confidence"] for r in all_rows]
            stats["mean_confidence"] = sum(confs) / len(confs)
            stats["boundary"] = _subset_stats(all_rows, m, lambda r: r["state"][0] in (0, 4) or r["state"][1] in (0, 4))
            stats["interior"] = _subset_stats(all_rows, m, lambda r: r["state"][0] not in (0, 4) and r["state"][1] not in (0, 4))
            stats["per_action"] = {str(a): _subset_stats(all_rows, m, lambda r, a=a: r["action"] == a) for a in range(4)}
        if m == "movement_baseline":
            stats["assumptions"] = ["observations expose grid coordinates", "4-neighbour deterministic movement", "known grid boundaries clamp movement"]
        summary[m] = stats
    per_seed_acc = {}
    for s in seeds:
        rows = [r for r in all_rows if r["seed"] == s]
        per_seed_acc[str(s)] = {m: _summarize_predictions(rows, m)["accuracy"] for m in models}
    # paired v1-v2 per seed
    paired_v1_v2 = [per_seed_acc[str(s)]["jepa_v1"] - per_seed_acc[str(s)]["jepa_v2"] for s in seeds]
    summary["paired_per_seed_v1_minus_v2_accuracy"] = {"mean": sum(paired_v1_v2) / len(paired_v1_v2) if paired_v1_v2 else 0.0,
                                                       "seeds_v1_better": sum(1 for d in paired_v1_v2 if d > 0),
                                                       "seeds_v2_better": sum(1 for d in paired_v1_v2 if d < 0),
                                                       "ties": sum(1 for d in paired_v1_v2 if d == 0)}
    report = {
        "schema": "genesis.world-model.observable-benchmark/v1", "stage": 93,
        "experiment_id": "GENESIS-OBSERVABLE-V1-V2-2026-2045", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "BENCHMARKED", "seeds": list(seeds), "heldout_predictions": len(all_rows),
        "methodology": "same unseen_split_for_seed (600 train, 20 heldout, 30 epochs, V1 seed+3 lr0.08 dim4, V2 seed+3 lr0.06 dim8, linear seed+5). Codebook built from unique training grid states; JEPA target-encoder nearest Euclidean with deterministic coordinate tie-break. Linear nearest observation codebook. Persistence current state. Movement baseline most frequent training displacement per action clamped to known grid boundaries.",
        "summary": summary, "per_seed_accuracy": per_seed_acc, "per_seed_split": per_seed,
        "duration_seconds": round(time.time() - t0, 3), "independent_verification": False,
        "interpretation_limits": ["Tiny 5x5 deterministic grid only", "decoder choice affects observable accuracy; not universal model superiority", "movement baseline is domain-informed with coordinate/boundary assumptions", "latent MSE alone is insufficient to claim observable prediction quality"],
        "raw_predictions": all_rows if len(all_rows) <= 500 else all_rows[:500],
    }
    if out_path:
        p = Path(out_path); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(report, indent=1) + "\n")
    return report
