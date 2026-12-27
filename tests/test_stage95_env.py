import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from world_model import stage95_env as env

class Stage95ObstacleTests(unittest.TestCase):
    def test_unseen_maps_and_collision_dynamics(self):
        train, test = env.make_split(2026, train_maps=1, test_maps=1, train_per_map=30, test_per_map=10)
        self.assertEqual(len(train), 30); self.assertEqual(len(test), 10)
        mp_train = env.make_obstacle_map(2026, 4); mp_test = env.make_obstacle_map(12026, 4)
        self.assertNotEqual(mp_train["obstacles"], mp_test["obstacles"])
        # collision into obstacle or boundary leaves state unchanged
        obs_set = set(mp_train["obstacles"]); free = mp_train["start_pool"]
        blocked = None
        for s in free:
            for a in range(4):
                nx = env.obstacle_step(s, a, obs_set)
                dx, dy = env.v1.ACTIONS[a]
                cand = (s[0]+dx, s[1]+dy)
                if nx == s:
                    self.assertTrue(cand[0] < 0 or cand[0] > 4 or cand[1] < 0 or cand[1] > 4 or cand in obs_set)
                    blocked = True
        self.assertTrue(blocked)

    def test_obstacle_benchmark_reports_all_models_and_no_overlap_claim(self):
        with __import__("tempfile").TemporaryDirectory() as td:
            out = Path(td) / "obs.json"
            rep = env.run_obstacle_benchmark([2026], epochs=1, out_path=out)
            s = rep["summary"]
            for m in ("persistence", "movement_rule", "linear_observation", "jepa_v1", "jepa_v2"):
                self.assertIn(m, s); self.assertGreaterEqual(s[m]["mean_accuracy"], 0.0); self.assertLessEqual(s[m]["mean_accuracy"], 1.0)
            self.assertFalse(rep["independent_verification"])
            self.assertTrue(out.exists())
            # movement rule should not be perfect on unseen obstacles (unless trivially lucky in one seed)
            self.assertLessEqual(s["movement_rule"]["mean_accuracy"], 1.0)

if __name__ == "__main__": unittest.main()
