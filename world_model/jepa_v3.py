"""Genesis JEPA V3 hybrid predictive experiment (Stage 93).

Separately versioned experimental hybrid: multiple predictor families share a predictor
contract; selection is based only on a validation split created from training data
(never the held-out test set). V1/V2 remain unchanged.
"""
from __future__ import annotations
import json, math, os, random, time, tempfile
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
        """Persist executable fitted state, not just a provenance report."""
        payload = {"schema": CHECKPOINT_SCHEMA, **self.retrieve_provenance(),
                   "predictor": _pack(self)}
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(payload, f, sort_keys=True, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def load_checkpoint(self, path):
        """Restore into a fresh instance; reject legacy metadata-only files."""
        def reject_constant(value):
            raise ValueError("non-finite checkpoint value: " + value)
        payload = json.loads(Path(path).read_text(), parse_constant=reject_constant)
        if not isinstance(payload, dict) or payload.get("schema") != CHECKPOINT_SCHEMA:
            raise ValueError("unsupported checkpoint schema (legacy provenance-only files are not executable)")
        restored = _unpack(payload.get("predictor"))
        if type(restored) is not type(self):
            raise ValueError("checkpoint predictor type mismatch")
        # Commit state only after complete validation.
        self.__dict__.clear()
        self.__dict__.update(restored.__dict__)
        return payload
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


CHECKPOINT_SCHEMA = "genesis.world-model.predictor-checkpoint/v1"


def _pack(model):
    """Explicit allowlisted state; no pickle or arbitrary object construction."""
    if type(model) is HybridPredictor:
        if not getattr(model, "_fitted", False):
            raise ValueError("predictor is not fitted")
        return {"kind": model.name, "selection": model.selection,
                "selected": _pack(model.selected)}
    if type(model) is PersistencePredictor and getattr(model, "_fitted", False):
        return {"kind": model.name}
    if type(model) is MovementRulePredictor and getattr(model, "_fitted", False):
        return {"kind": model.name, "table": model.table}
    if type(model) is LinearObservationPredictor and hasattr(model, "linear"):
        return {"kind": model.name, "seed": model.seed, "epochs": model.epochs,
                "linear": model.linear, "codebook": model.codebook}
    if type(model) is JepaV1Predictor and hasattr(model, "params"):
        return {"kind": model.name, "seed": model.seed, "epochs": model.epochs,
                "params": model.params, "codebook": model.codebook}
    raise ValueError("predictor is not fitted or is not an allowlisted checkpoint type")


def _vector(value, n):
    if not isinstance(value, list) or len(value) != n or any(
        type(x) not in (int, float) or not math.isfinite(x) for x in value
    ):
        raise ValueError("invalid checkpoint vector")
    return value


def _matrix(value, rows, cols):
    if not isinstance(value, list) or len(value) != rows:
        raise ValueError("invalid checkpoint matrix")
    return [_vector(row, cols) for row in value]


def _state(value):
    if not isinstance(value, list) or len(value) != 2 or any(
        type(x) is not int or not 0 <= x < 5 for x in value
    ):
        raise ValueError("invalid checkpoint grid state")
    return tuple(value)


def _codebook(rows, latent_dim=None):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 25:
        raise ValueError("invalid checkpoint codebook")
    result = []
    for row in rows:
        entry = {"state": _state(row["state"]), "obs": _vector(row["obs"], v1.OBS_DIM)}
        if latent_dim is not None:
            entry["encoded"] = _vector(row["encoded"], latent_dim)
        result.append(entry)
    if len({row["state"] for row in result}) != len(result):
        raise ValueError("duplicate codebook state")
    return result


def _unpack(data):
    if not isinstance(data, dict):
        raise ValueError("invalid checkpoint predictor")
    kind = data.get("kind")
    if kind == PersistencePredictor.name:
        return PersistencePredictor().fit([])
    if kind == MovementRulePredictor.name:
        raw = data.get("table")
        if not isinstance(raw, dict) or set(raw) != {str(i) for i in range(v1.ACTION_COUNT)}:
            raise ValueError("invalid movement table")
        model = MovementRulePredictor()
        table = {}
        for key, delta in raw.items():
            if not isinstance(delta, list) or len(delta) != 2 or any(
                type(x) is not int or abs(x) > 4 for x in delta
            ):
                raise ValueError("invalid movement displacement")
            table[int(key)] = tuple(delta)
        model.table = table
        model._fitted = True
        return model
    if kind in (LinearObservationPredictor.name, JepaV1Predictor.name):
        seed, epochs = data["seed"], data["epochs"]
        if type(seed) is not int or type(epochs) is not int or epochs < 1:
            raise ValueError("invalid predictor training configuration")
        if kind == LinearObservationPredictor.name:
            model = LinearObservationPredictor(seed=seed, epochs=epochs)
            lin = data["linear"]
            model.linear = {"W": _matrix(lin["W"], v1.OBS_DIM, v1.OBS_DIM + v1.ACTION_COUNT),
                            "b": _vector(lin["b"], v1.OBS_DIM)}
            model.codebook = _codebook(data["codebook"])
            return model
        model = JepaV1Predictor(seed=seed, epochs=epochs)
        params = data["params"]
        dim = params["latent_dim"]
        if type(dim) is not int or dim != 4:
            raise ValueError("unsupported JEPA V1 latent dimension")
        for key in ("We", "Wt"):
            _matrix(params[key], dim, v1.OBS_DIM)
        _matrix(params["Wp"], dim, dim + v1.ACTION_COUNT)
        for key in ("be", "bt", "bp"):
            _vector(params[key], dim)
        model.params = params
        model.codebook = _codebook(data["codebook"], dim)
        return model
    if kind == HybridPredictor.name:
        selected = data["selected"]
        if not isinstance(selected, dict) or selected.get("kind") == HybridPredictor.name:
            raise ValueError("invalid nested hybrid selection")
        model = HybridPredictor()
        model.selected = _unpack(selected)
        model.selected_name = model.selected.name
        selection = data.get("selection")
        if not isinstance(selection, list) or not any(
            isinstance(row, dict) and row.get("name") == model.selected_name for row in selection
        ):
            raise ValueError("invalid hybrid selection metadata")
        model.selection = selection
        model._fitted = True
        return model
    raise ValueError("unsupported checkpoint predictor type")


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
