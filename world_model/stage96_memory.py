"""Stage 96 memory and hidden-state inference benchmark (partial observability).

Ordinary predictors receive only position observations, actions and their own memory of
observed interaction outcomes. They never receive ground-truth obstacle maps. A privileged
full-map oracle is evaluated separately and labelled upper bound only. Pure stdlib.
"""
from __future__ import annotations
import json, math, random, time
from pathlib import Path
from . import jepa as v1
from . import observable as obsmod
from . import stage95_env as env95

GRID = 5


class MovementNoMemory:
    name = "movement_no_memory"
    def __init__(self, table): self.table = table
    def reset(self): pass
    def observe(self, prev, action, actual): pass
    def predict(self, state, action): return obsmod.movement_predict(state, action, self.table, GRID)


class CollisionFrequencyPredictor:
    """Uses training collision/stay frequency per action; no spatial memory."""
    name = "collision_frequency"
    def __init__(self, train):
        self.counts = {a: {"stay": 0, "move": 0} for a in range(4)}
        for r in train:
            a = int(r["action"]); moved = tuple(r["next_state"]) != tuple(r["state"])
            self.counts[a]["move" if moved else "stay"] += 1
    def reset(self): pass
    def observe(self, prev, action, actual): pass
    def predict(self, state, action):
        a = int(action); d = self.counts[a]
        if d["stay"] > d["move"]:
            return tuple(state)
        return env95.obstacle_step(state, a, set(), GRID)  # boundary only, no obstacle knowledge


class SpatialBeliefPredictor:
    """Online episodic spatial memory of observed blocked/traversable cells (history-window optional)."""
    name = "spatial_belief"
    def __init__(self, history_len=None):
        self.history_len = history_len  # None = full episode memory; int = retain last K transitions
        self.reset()
    def reset(self):
        self.blocked = set(); self.free = set(); self.history = []
    def observe(self, prev, action, actual):
        prev = tuple(prev); actual = tuple(actual); a = int(action)
        dx, dy = v1.ACTIONS[a]; target = (prev[0] + dx, prev[1] + dy)
        self.history.append((prev, a, actual))
        if self.history_len is not None:
            self.history = self.history[-self.history_len:]
            # rebuild belief from retained window
            self.blocked = set(); self.free = set()
            for p, aa, act in self.history:
                self._apply(p, aa, act)
        else:
            self._apply(prev, a, actual)
    def _apply(self, prev, action, actual):
        dx, dy = v1.ACTIONS[int(action)]; tgt = (prev[0] + dx, prev[1] + dy)
        in_bounds = 0 <= tgt[0] < GRID and 0 <= tgt[1] < GRID
        if actual == prev:
            if in_bounds: self.blocked.add(tgt)
        else:
            if actual == tgt: self.free.add(tgt)
    def predict(self, state, action):
        state = tuple(state); a = int(action); dx, dy = v1.ACTIONS[a]
        tgt = (state[0] + dx, state[1] + dy)
        if tgt[0] < 0 or tgt[0] >= GRID or tgt[1] < 0 or tgt[1] >= GRID: return state
        if tgt in self.blocked: return state
        return tgt
    def predict_distribution(self, state, action):
        # binary move/stay probability from explicit memory or uniform 0.8/0.2 prior
        state = tuple(state); a = int(action); dx, dy = v1.ACTIONS[a]; tgt = (state[0] + dx, state[1] + dy)
        if tgt[0] < 0 or tgt[0] >= GRID or tgt[1] < 0 or tgt[1] >= GRID:
            return {"stay": 1.0, "move": 0.0}
        if tgt in self.blocked: return {"stay": 1.0, "move": 0.0}
        if tgt in self.free: return {"stay": 0.0, "move": 1.0}
        return {"stay": 0.2, "move": 0.8}


class PrivilegedOracleMap:
    """Upper-bound only; uses ground-truth obstacle map which ordinary predictors never receive."""
    name = "privileged_full_map_oracle"
    def __init__(self, obstacles): self.obstacles = set(tuple(o) for o in obstacles)
    def reset(self): pass
    def observe(self, prev, action, actual): pass
    def predict(self, state, action): return env95.obstacle_step(state, action, self.obstacles, GRID)


def generate_episodes(seed, test_maps=3, episodes_per_map=8, steps=20, obstacle_count=4):
    out = []
    for m in range(test_maps):
        mp = env95.make_obstacle_map(seed + 10000 + m, obstacle_count)
        rng = random.Random(seed * 131 + m + 7700)
        for ep in range(episodes_per_map):
            state = rng.choice(mp["start_pool"]); seq = []
            for step in range(steps):
                action = rng.randrange(4); nxt = env95.obstacle_step(state, action, set(tuple(o) for o in mp["obstacles"]), GRID)
                seq.append({"state": tuple(state), "action": action, "next_state": tuple(nxt), "step": step})
                state = nxt
            out.append({"map_seed": seed + 10000 + m, "episode": ep, "obstacles": [tuple(o) for o in mp["obstacles"]], "steps": seq})
    return out


def evaluate_predictor(episodes, factory):
    correct = 0; total = 0; manhattan = 0.0; by_history = {}; by_density = {}
    for ep in episodes:
        predictor = factory(ep); predictor.reset(); past = []
        density = len(ep["obstacles"])
        by_density.setdefault(str(density), {"correct": 0, "total": 0})
        for step in ep["steps"]:
            pred = tuple(predictor.predict(step["state"], step["action"]))
            actual = tuple(step["next_state"]); hist_len = len(past)
            # bucket by available history length before prediction
            b = "0" if hist_len == 0 else "1" if hist_len == 1 else "2-3" if hist_len <= 3 else "4-7" if hist_len <= 7 else "8-15" if hist_len <= 15 else "16+"
            by_history.setdefault(b, {"correct": 0, "total": 0})
            ok = int(pred == actual); error = abs(pred[0] - actual[0]) + abs(pred[1] - actual[1])
            correct += ok; total += 1; manhattan += error
            by_history[b]["correct"] += ok; by_history[b]["total"] += 1
            by_density[str(density)]["correct"] += ok; by_density[str(density)]["total"] += 1
            predictor.observe(step["state"], step["action"], actual); past.append(step)
    return {"correct": correct, "total": total, "accuracy": correct / total if total else 0.0,
            "mean_manhattan_error": manhattan / total if total else 0.0,
            "by_history_length": {k: {"accuracy": v["correct"] / v["total"] if v["total"] else 0.0, "total": v["total"]} for k, v in sorted(by_history.items())},
            "by_obstacle_density": {k: {"accuracy": v["correct"] / v["total"] if v["total"] else 0.0, "total": v["total"]} for k, v in sorted(by_density.items())}}


def run_memory_benchmark(seeds=tuple(range(2026, 2031)), *, out_path=None):
    t0 = time.time(); per_seed = []
    factories = [
        ("movement_no_memory", lambda ep, tr: MovementNoMemory(obsmod.movement_table(tr))),
        ("collision_frequency", lambda ep, tr: CollisionFrequencyPredictor(tr)),
        ("spatial_belief_full_history", lambda ep, tr: SpatialBeliefPredictor(None)),
        ("spatial_belief_history_16", lambda ep, tr: SpatialBeliefPredictor(16)),
        ("spatial_belief_history_8", lambda ep, tr: SpatialBeliefPredictor(8)),
        ("spatial_belief_history_4", lambda ep, tr: SpatialBeliefPredictor(4)),
        ("spatial_belief_history_2", lambda ep, tr: SpatialBeliefPredictor(2)),
        ("privileged_full_map_oracle", lambda ep, tr: PrivilegedOracleMap(ep["obstacles"])),
    ]
    for seed in seeds:
        train, _ = env95.make_split(seed)
        episodes = generate_episodes(seed)
        metrics = {}
        for name, factory in factories:
            metrics[name] = evaluate_predictor(episodes, lambda ep, f=factory, tr=train: f(ep, tr))
        # belief calibration Brier score (binary stay/move) on full history belief
        brier_sum = 0.0; brier_n = 0; uncorrectable_ambiguity = {}
        for ep in episodes:
            p = SpatialBeliefPredictor(None); p.reset()
            for step in ep["steps"]:
                dist = p.predict_distribution(step["state"], step["action"])
                moved = 1 if tuple(step["next_state"]) != tuple(step["state"]) else 0
                brier_sum += (dist["move"] - moved) ** 2; brier_n += 1
                p.observe(step["state"], step["action"], tuple(step["next_state"]))
        per_seed.append({"seed": seed, "episodes": len(episodes), "transitions": len(episodes) * 20,
                         "metrics": metrics, "spatial_belief_brier_move": brier_sum / brier_n if brier_n else 0.0})
    summary = {}
    for name, _ in factories:
        summary[name] = {"mean_accuracy": sum(x["metrics"][name]["accuracy"] for x in per_seed) / len(per_seed),
                         "mean_manhattan_error": sum(x["metrics"][name]["mean_manhattan_error"] for x in per_seed) / len(per_seed)}
    summary["spatial_belief_full_history"]["mean_brier_move"] = sum(x["spatial_belief_brier_move"] for x in per_seed) / len(per_seed)
    report = {
        "schema": "genesis.world-model.stage96-memory-benchmark/v1", "stage": 96,
        "experiment_id": "GENESIS-STAGE96-MEMORY-HIDDEN-STATE", "status": "BENCHMARKED",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "methodology": "5x5 hidden-obstacle maps, 3 unseen layouts per seed, 8 episodes x 20 steps per layout. Ordinary predictors receive only position observations/actions and their own observed outcome memory; obstacles never supplied. Spatial belief records observed blocked/free cells from collisions/moves and resets each episode; history windows restrict retained transitions. Privileged oracle uses ground truth only as upper bound.",
        "seeds": list(seeds), "summary": summary, "per_seed": per_seed,
        "duration_seconds": round(time.time() - t0, 3), "independent_verification": False,
        "limitations": ["tiny 5x5 hidden-obstacle environment", "deterministic collision dynamics", "no neural recurrent latent model yet; symbolic spatial belief tested", "privileged oracle not deployable; upper bound only", "calibration assessed only for binary stay/move belief predictions"],
        "preserved_prior_results": ["Stage 91 grid JEPA", "Stage 92 unseen transition", "Stage 93 observable evaluation", "Stage 94 V3 hybrid", "Stage 95 hidden-obstacle benchmark"],
    }
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True); Path(out_path).write_text(json.dumps(report, indent=1) + "\n")
    return report
