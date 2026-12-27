"""Genesis JEPA V3 hybrid predictive experiment (Stage 93).

Separately versioned experimental hybrid: multiple predictor families share a predictor
contract; selection is based only on a validation split created from training data
(never the held-out test set). V1/V2 remain unchanged.
"""
from __future__ import annotations
import json, math, os, random, time
from pathlib import Path
from . import jepa as v1
from . import jepa_v2 as v2
from . import observable as obsmod


class PredictorContract:
    name = "base"; version = "1"; computational_cost = 1.0
    assumptions = []; limitations = []; expected_accuracy = None
    def fit(self, train): raise NotImplementedError
    def encode(self, obs): return list(obs)
    def predict(self, obs, action): raise NotImplementedError
    def predict_distribution(self, obs, action):
        return {self.predict(obs, action): 1.0}
    def predict_trajectory(self, obs, actions):
        out = []; cur_obs = obs
        for a in actions:
            state = tuple(self.predict(cur_obs, a)); out.append(state)
            cur_obs = v1.grid_observation(state[0], state[1], 5)
        return out
    def estimate_uncertainty(self, obs, action): return {"confidence": 1.0, "method": "deterministic_contract_default"}
    def evaluate(self, data):
        correct = 0; errors = []
        for r in data:
            pred = self.predict(r["obs"], r["action"]); actual = tuple(r["next_state"])
            if tuple(pred) == actual: correct += 1
            errors.append(obsmod.manhattan(tuple(pred), actual))
        n = len(data)
        return {"correct": correct, "total": n, "accuracy": correct / n if n else 0.0,
                "mean_manhattan_error": sum(errors) / n if n else 0.0}
    def explain_selection(self): return {"name": self.name, "assumptions": self.assumptions, "cost": self.computational_cost}
    def save_checkpoint(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        tmp = str(path) + ".tmp"; fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(self.retrieve_provenance(), f, sort_keys=True)
        os.replace(tmp, path); os.chmod(path, 0o600)
    def load_checkpoint(self, path):
        self._loaded = json.loads(Path(path).read_text()); return self._loaded
    def retrieve_provenance(self):
        return {"name": self.name, "version": self.version, "cost": self.computational_cost,
                "assumptions": self.assumptions, "limitations": self.limitations, "expected_accuracy": self.expected_accuracy}


class PersistencePredictor(PredictorContract):
    name = "persistence"; computational_cost = 0.1
    assumptions = ["next state equals current observed state"]
    limitations = ["cannot represent action effects"]
    def fit(self, train): self._fitted = True; return self
    def predict(self, obs, action): return obsmod.decode_state_obs(obs)


class MovementRulePredictor(PredictorContract):
    name = "movement_rule"; computational_cost = 1.0
    assumptions = ["observations expose grid coordinates", "most frequent training displacement applies per action", "known grid boundaries clamp movement"]
    limitations = ["domain-specific to grid coordinate observations", "deterministic displacement only"]
    def fit(self, train):
        self.table = obsmod.movement_table(train); self._fitted = True; return self
    def predict(self, obs, action):
        state = obsmod.decode_state_obs(obs); return obsmod.movement_predict(state, action, self.table, 5)


class LinearObservationPredictor(PredictorContract):
    name = "linear_observation"; computational_cost = 2.0
    assumptions = ["linear action-conditioned observation dynamics", "nearest training observation codebook"]
    limitations = ["single linear layer", "codebook decoding"]
    def __init__(self, seed=11, epochs=10): self.seed = seed; self.epochs = epochs
    def fit(self, train):
        self.linear = v1.train_linear_obs_baseline(train, epochs=self.epochs, seed=self.seed)
        self.codebook = [{"state": s, "obs": v1.grid_observation(*s, 5)} for s in sorted({(int(r["state"][0]), int(r["state"][1])) for r in train} | {(int(r["next_state"][0]), int(r["next_state"][1])) for r in train})]
        return self
    def predict(self, obs, action):
        av = v1.zeros(v1.ACTION_COUNT); av[int(action)] = 1.0; inp = list(obs) + av
        pred_obs = [v1.dot(self.linear["W"][j], inp) + self.linear["b"][j] for j in range(v1.OBS_DIM)]
        return obsmod.decode_observation(pred_obs, self.codebook)


class JepaV1Predictor(PredictorContract):
    name = "jepa_v1"; computational_cost = 5.0
    assumptions = ["latent EMA target encoder codebook decoding"]
    limitations = ["low observable accuracy on held-out grid transitions; not universal"]
    def __init__(self, seed=2026, epochs=15): self.seed = seed; self.epochs = epochs
    def fit(self, train):
        self.params, _ = v1.train_jepa(train, epochs=self.epochs, lr=0.08, seed=self.seed, latent_dim=4, seed_model=self.seed + 3)
        self.codebook = obsmod.codebook_from_training(train, self.params, lambda o, p: v1.encode_target(o, p)); return self
    def predict(self, obs, action):
        z = v1.encode(obs, self.params); pred = v1.predict_latent(z, int(action), self.params)
        s, _ = obsmod.decode_latent(pred, self.codebook); return s
    def estimate_uncertainty(self, obs, action):
        z = v1.encode(obs, self.params); pred = v1.predict_latent(z, int(action), self.params)
        _, conf = obsmod.decode_latent(pred, self.codebook); return {"confidence": conf, "method": "latent_codebook_margin"}


class HybridPredictor(PredictorContract):
    name = "genesis_hybrid_v3"; version = "v3"; computational_cost = 5.0
    assumptions = ["selection uses validation split only", "candidate predictors receive comparable observation/action access"]
    limitations = ["tiny grid demonstration only", "current validation split is random within training data"]
    def fit(self, train, candidates=None, validation_fraction=0.2, split_seed=9300):
        if len(train) < 5: raise ValueError("need at least 5 training transitions")
        rng = random.Random(split_seed); idx = list(range(len(train))); rng.shuffle(idx)
        nval = max(1, int(len(train) * validation_fraction)); val_idx = set(idx[:nval])
        fit_data = [r for i, r in enumerate(train) if i not in val_idx]
        val_data = [r for i, r in enumerate(train) if i in val_idx]
        if candidates is None:
            candidates = [PersistencePredictor(), MovementRulePredictor(), LinearObservationPredictor(seed=split_seed + 1),
                          JepaV1Predictor(seed=split_seed + 2, epochs=15)]
        self.selection = []
        for cand in candidates:
            t0 = time.time(); cand.fit(fit_data); elapsed = time.time() - t0
            val_metrics = cand.evaluate(val_data)
            self.selection.append({"name": cand.name, "validation": val_metrics, "fit_seconds": elapsed,
                                   "computational_cost": cand.computational_cost,
                                   "assumptions": cand.assumptions, "limitations": cand.limitations})
        # rank by validation accuracy, then lower cost, then deterministic name
        ranked = sorted(self.selection, key=lambda x: (-x["validation"]["accuracy"], x["computational_cost"], x["name"]))
        chosen = next(c for c in candidates if c.name == ranked[0]["name"])
        chosen.fit(train)  # refit selected model on all training data after validation selection
        self.selected = chosen; self.selected_name = chosen.name
        self._fitted = True; return self
    def encode(self, obs): return self.selected.encode(obs)
    def predict(self, obs, action): return self.selected.predict(obs, action)
    def predict_distribution(self, obs, action): return self.selected.predict_distribution(obs, action)
    def predict_trajectory(self, obs, actions): return self.selected.predict_trajectory(obs, actions)
    def estimate_uncertainty(self, obs, action): return self.selected.estimate_uncertainty(obs, action)
    def explain_selection(self):
        return {"selected": self.selected_name, "selection_basis": "validation accuracy (training split only), then computational cost, then name",
                "validation_candidates": self.selection, "test_data_used_for_selection": False}
    def retrieve_provenance(self):
        return {"name": self.name, "version": self.version, "selected": self.selected_name,
                "selection": self.explain_selection(), "selected_provenance": self.selected.retrieve_provenance()}


def run_hybrid_demonstration(seed=2026, out_path=None):
    split = v1.unseen_split_for_seed(seed); train, test = split["train"], split["test"]
    hybrid = HybridPredictor().fit(train)
    test_metrics = hybrid.evaluate(test)
    report = {"schema": "genesis.world-model.hybrid-demo/v1", "stage": 93, "experiment_id": f"GENESIS-JEPA-V3-HYBRID-{seed}",
              "status": "BENCHMARKED", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "methodology": "validation split inside training data selects predictor by exact state accuracy then cost; test held-out pairs untouched during selection; selected predictor refit on all training data",
              "selection": hybrid.explain_selection(), "test_metrics": test_metrics,
              "heldout_pairs": len(test), "test_train_overlap": split["test_train_overlap"],
              "independent_verification": False,
              "limitations": ["one seed demonstration", "tiny deterministic grid; movement rule has coordinate/boundary assumptions", "neural candidates are exploratory and not expected to win here", "V1/V2 retained unchanged"]}
    if out_path: Path(out_path).parent.mkdir(parents=True, exist_ok=True); Path(out_path).write_text(json.dumps(report, indent=1) + "\n")
    return report


def run_hybrid_benchmark(seeds=tuple(range(2026, 2046)), *, out_path=None):
    """Multi-seed validation-only hybrid selection benchmark; test seeds are unseen by selection."""
    import math
    records = []
    for seed in seeds:
        split = v1.unseen_split_for_seed(seed); train, test = split["train"], split["test"]
        hy = HybridPredictor().fit(train, candidates=[
            PersistencePredictor(), MovementRulePredictor(),
            LinearObservationPredictor(seed=seed + 11, epochs=10),
            JepaV1Predictor(seed=seed, epochs=15),
        ])
        tm = hy.evaluate(test)
        selection = hy.explain_selection()
        records.append({"seed": seed, "selected": hy.selected_name, "test": tm,
                        "selection": selection, "split": {"train": len(train), "test": len(test), "overlap": split["test_train_overlap"]}})
    n = len(records)
    def mean(k): return sum(r["test"][k] for r in records) / n if n else 0.0
    accs = [r["test"]["accuracy"] for r in records]
    mean_acc = sum(accs) / n if n else 0.0
    var = sum((a - mean_acc) ** 2 for a in accs) / max(1, n - 1) if n > 1 else 0.0
    sd = math.sqrt(var)
    sel_counts = {}
    for r in records: sel_counts[r["selected"]] = sel_counts.get(r["selected"], 0) + 1
    report = {
        "schema": "genesis.world-model.v3-hybrid-benchmark/v1", "stage": 94,
        "experiment_id": f"GENESIS-JEPA-V3-HYBRID-{seeds[0]}-{seeds[-1]}", "status": "BENCHMARKED",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "methodology": "Per seed: unseen_split_for_seed (600 train, 20 heldout); validation split inside training data selects among persistence, learned movement rule, linear observation and JEPA V1 by validation exact-state accuracy then cost; selected model refit on full training; test heldout pairs never used for selection.",
        "summary": {"runs": n, "seeds": list(seeds), "selection_counts": sel_counts,
                    "mean_test_exact_accuracy": mean_acc, "std_test_exact_accuracy": sd,
                    "min_test_exact_accuracy": min(accs) if accs else 0.0, "max_test_exact_accuracy": max(accs) if accs else 0.0,
                    "mean_test_manhattan_error": mean("mean_manhattan_error"),
                    "total_test_correct": sum(r["test"]["correct"] for r in records),
                    "total_test_pairs": sum(r["test"]["total"] for r in records),
                    "max_test_train_overlap": max((r["split"]["overlap"] for r in records), default=0)},
        "records": records, "independent_verification": False,
        "limitations": ["tiny deterministic 5x5 grid; movement rule expected to dominate", "validation split only 20% of training", "other environments and harder dynamics remain untested", "V1/V2 evidence unchanged"],
    }
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True); Path(out_path).write_text(json.dumps(report, indent=1) + "\n")
    return report
