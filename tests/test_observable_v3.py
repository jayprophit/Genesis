import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model import observable, jepa_v3

class ObservableV3Tests(unittest.TestCase):
    def test_observable_seed_metrics_and_movement_baseline(self):
        res = observable.evaluate_observable_seed(2026, epochs=3)
        self.assertEqual(res["split"]["test"], 20); self.assertEqual(res["split"]["overlap"], 0)
        table = observable.movement_table(res and [r for r in __import__("world_model.jepa", fromlist=["unseen_split_for_seed"]).unseen_split_for_seed(2026)["train"]])
        self.assertEqual(len(table), 4)
        for row in res["rows"]:
            self.assertTrue(row["movement_baseline"]["correct"])
        self.assertEqual(len(res["rows"]), 20)

    def test_codebook_and_linear_decoder_deterministic(self):
        split = observable.v1.unseen_split_for_seed(2026)
        lin = observable.v1.train_linear_obs_baseline(split["train"], epochs=2, seed=2031)
        cb = [{"state": s, "obs": observable.v1.grid_observation(*s, 5)} for s in sorted({(int(r["state"][0]), int(r["state"][1])) for r in split["train"]})]
        r = split["test"][0]; av = observable.v1.zeros(4); av[r["action"]] = 1.0; inp = r["obs"] + av
        pred = [observable.v1.dot(lin["W"][j], inp) + lin["b"][j] for j in range(observable.v1.OBS_DIM)]
        s1 = observable.decode_observation(pred, cb); s2 = observable.decode_observation(pred, cb)
        self.assertEqual(s1, s2); self.assertTrue(0 <= s1[0] < 5 and 0 <= s1[1] < 5)

    def test_hybrid_selects_from_validation_and_beats_or_matches_without_test_leakage(self):
        rep = jepa_v3.run_hybrid_demonstration(2026)
        self.assertEqual(rep["selection"]["test_data_used_for_selection"], False)
        self.assertIn(rep["selection"]["selected"], [c["name"] for c in rep["selection"]["validation_candidates"]])
        self.assertGreaterEqual(rep["test_metrics"]["accuracy"], 0.9)
        self.assertEqual(rep["test_train_overlap"], 0)

    def test_hybrid_generic_contract_and_checkpoint(self):
        split = observable.v1.unseen_split_for_seed(2026)
        # force selection between two controlled candidates: movement should win validation
        hy = jepa_v3.HybridPredictor().fit(split["train"], candidates=[jepa_v3.PersistencePredictor(), jepa_v3.MovementRulePredictor()], validation_fraction=0.2)
        self.assertEqual(hy.selected_name, "movement_rule")
        self.assertTrue(set(["fit", "encode", "predict", "predict_distribution", "predict_trajectory", "estimate_uncertainty", "evaluate", "explain_selection", "save_checkpoint", "load_checkpoint", "retrieve_provenance"]).issubset(set(dir(hy))))
        self.assertEqual(len(hy.predict_trajectory(split["test"][0]["obs"], [0, 1, 2])), 3)
        self.assertIn("confidence", hy.estimate_uncertainty(split["test"][0]["obs"], 0))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "hybrid.json"; hy.save_checkpoint(p)
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertEqual(hy.load_checkpoint(p)["selected"], "movement_rule")
            self.assertIn("selection", hy.retrieve_provenance())

    def test_restore_fitted_predictors_without_retraining(self):
        split = jepa_v3.v1.unseen_split_for_seed(2026)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "predictor.json"
            for cls in (jepa_v3.PersistencePredictor, jepa_v3.MovementRulePredictor,
                        jepa_v3.LinearObservationPredictor, jepa_v3.JepaV1Predictor):
                candidate = cls()
                if hasattr(candidate, "epochs"):
                    candidate.epochs = 2
                hybrid = jepa_v3.HybridPredictor().fit(split["train"], candidates=[candidate])
                for original in (candidate, hybrid):
                    original.save_checkpoint(path)
                    restored = type(original)()
                    restored.load_checkpoint(path)
                    for row in split["test"]:
                        args = row["obs"], row["action"]
                        self.assertEqual(restored.predict(*args), original.predict(*args))
                        self.assertEqual(restored.predict_distribution(*args), original.predict_distribution(*args))
            path.write_text('{"selected":"movement_rule"}')
            with self.assertRaises(ValueError):
                jepa_v3.HybridPredictor().load_checkpoint(path)

if __name__ == "__main__": unittest.main()
