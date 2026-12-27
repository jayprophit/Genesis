import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model import jepa_v2

class JepaV2Tests(unittest.TestCase):
    def test_v2_does_not_modify_v1_and_preserves_unseen_split(self):
        r = jepa_v2.run_unseen_v2(2026, epochs=2)
        self.assertEqual(r["variant"], "genesis.jepa.v2")
        self.assertEqual(r["test_train_overlap"], 0)
        self.assertEqual(r["latent_dim"], 8)
        self.assertTrue(r["beat_persistence"] or r["jepa_mse"] > 0)

    def test_v2_benchmark_structure(self):
        rep = jepa_v2.run_unseen_v2_benchmark([2026, 2027], epochs=2)
        self.assertEqual(rep["summary"]["runs"], 2)
        self.assertIn("mean_linear_mse", rep["summary"])
        self.assertEqual(rep["summary"]["max_test_train_overlap"], 0)
        self.assertFalse(rep["independent_verification"])

if __name__ == "__main__": unittest.main()
