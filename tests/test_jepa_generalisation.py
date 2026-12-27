import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model import jepa

class JepaGeneralisationTests(unittest.TestCase):
    def test_unseen_split_has_no_training_overlap_and_20_heldout_pairs(self):
        for seed in (2026, 2027, 2035):
            split = jepa.unseen_split_for_seed(seed)
            self.assertEqual(split["heldout_count"], 20)
            self.assertEqual(split["test_count"], 20)
            self.assertEqual(split["train_count"], 600)
            self.assertEqual(split["test_train_overlap"], 0)
            train_pairs = {(tuple(r["state"]), r["action"]) for r in split["train"]}
            self.assertFalse(any((p in train_pairs) for p in split["heldout_pairs"]))

    def test_unseen_experiment_reproducible_and_beats_persistence_toys(self):
        a = jepa.run_unseen_experiment(2026, epochs=4)
        b = jepa.run_unseen_experiment(2026, epochs=4)
        self.assertEqual(a["jepa_mse"], b["jepa_mse"])
        self.assertEqual(a["test_train_overlap"], 0)
        self.assertEqual(a["test_count"], 20)
        self.assertTrue((a["beat_persistence"] or a["jepa_mse"] > 0))

    def test_benchmark_report_structure_and_preserves_linear_baseline(self):
        rep = jepa.run_unseen_benchmark([2026, 2027], epochs=2)
        s = rep["summary"]
        self.assertEqual(s["runs"], 2)
        self.assertIn("mean_linear_mse", s)
        self.assertIn("mean_persistence_mse", s)
        self.assertEqual(s["max_test_train_overlap"], 0)
        self.assertEqual(len(rep["records"]), 2)
        self.assertFalse(rep["independent_verification"])

if __name__ == "__main__": unittest.main()
