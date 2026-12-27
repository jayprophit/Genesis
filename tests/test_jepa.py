import json, math, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model import jepa

class JepaPrototypeTests(unittest.TestCase):
    def test_dataset_deterministic_and_action_conditioned(self):
        a = jepa.generate_grid_dataset(seed=42, n_transitions=40)
        b = jepa.generate_grid_dataset(seed=42, n_transitions=40)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 40)
        for r in a:
            self.assertEqual(len(r["obs"]), jepa.OBS_DIM)
            exp = jepa.grid_step(r["state"], r["action"])
            self.assertEqual(r["next_state"], exp)

    def test_training_beats_persistence_and_checkpoint_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            rep = jepa.run_experiment(seed=2026, epochs=12, checkpoint_path=Path(td) / "ckpt.json")
            m = rep["metrics"]
            self.assertEqual(rep["status"], "BENCHMARKED")
            self.assertTrue(math.isfinite(m["test_latent_mse_jepa"]))
            self.assertLess(m["test_latent_mse_jepa"], m["test_latent_mse_persistence_baseline"])
            self.assertFalse(m["collapse_rejected"])
            self.assertGreater(m["representation_test"]["effective_rank"], 1.2)
            self.assertEqual(len(m["multi_step_latent_mse"]), 5)
            ckpt = jepa.load_checkpoint(Path(td) / "ckpt.json")
            self.assertIn("We", ckpt); self.assertIn("Wp", ckpt)
            self.assertEqual(Path(td, "ckpt.json").stat().st_mode & 0o777, 0o600)

    def test_collapse_detection_rejects_constant_vectors(self):
        rep = jepa.representation_metrics([[1.0, 1.0, 1.0, 1.0]] * 20)
        self.assertTrue(rep["collapsed"]); self.assertEqual(rep["effective_rank"], 0.0)

    def test_experiment_evidence_is_honest_and_bounded(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "report.json"
            rep = jepa.run_experiment(seed=2027, epochs=2, out_path=out)
            self.assertFalse(rep["independent_verification"])
            self.assertIn("not equivalent", rep["implementation_scope"])
            self.assertEqual(json.loads(out.read_text())["experiment_id"], rep["experiment_id"])
            self.assertTrue(rep["known_limitations"])

if __name__ == "__main__": unittest.main()
