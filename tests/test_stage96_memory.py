import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model import stage96_memory as mem

class Stage96MemoryTests(unittest.TestCase):
    def test_belief_learns_blocked_and_free_cells_and_resets(self):
        p = mem.SpatialBeliefPredictor(None); p.reset()
        # cell (1,0) blocked from (0,0) action right=0
        p.observe((0, 0), 0, (0, 0))
        self.assertEqual(p.predict((0, 0), 0), (0, 0))
        # now observed free target from (1,1) move? test reset clears memory
        p.reset(); self.assertEqual(p.predict((0, 0), 0), (0, 1))
        # boundary stay always
        p.reset(); self.assertEqual(p.predict((4, 0), 1), (4, 0))

    def test_history_window_reduces_memory_and_oracle_is_privileged_only(self):
        episodes = mem.generate_episodes(2026, test_maps=1, episodes_per_map=2, steps=15)
        full = mem.evaluate_predictor(episodes, lambda ep: mem.SpatialBeliefPredictor(None))
        h2 = mem.evaluate_predictor(episodes, lambda ep: mem.SpatialBeliefPredictor(2))
        oracle = mem.evaluate_predictor(episodes, lambda ep: mem.PrivilegedOracleMap(ep["obstacles"]))
        self.assertEqual(full["total"], 30)
        self.assertAlmostEqual(oracle["accuracy"], 1.0)
        self.assertGreaterEqual(full["accuracy"], h2["accuracy"] - 1e-9)
        self.assertIn("0", full["by_history_length"])
        # predictor factory must not receive obstacles for ordinary predictors
        train, _ = mem.env95.make_split(2026)
        p = mem.SpatialBeliefPredictor(None); p.reset()
        self.assertNotIn("obstacles", p.__dict__)

    def test_memory_benchmark_structure_and_no_oracle_in_ordinary_names(self):
        rep = mem.run_memory_benchmark([2026], out_path=None)
        self.assertEqual(rep["status"], "BENCHMARKED")
        self.assertIn("spatial_belief_full_history", rep["summary"])
        self.assertIn("privileged_full_map_oracle", rep["summary"])
        self.assertGreaterEqual(rep["summary"]["privileged_full_map_oracle"]["mean_accuracy"], rep["summary"]["movement_no_memory"]["mean_accuracy"])
        self.assertFalse(rep["independent_verification"])

if __name__ == "__main__": unittest.main()
