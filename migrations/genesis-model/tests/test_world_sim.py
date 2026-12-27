import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.world_sim import PersistentWorld


class WorldTests(unittest.TestCase):
    def make(self):
        w = PersistentWorld(4, 4)
        w.add_agent("g1", 0, 0, 5.0)
        w.add_agent("g2", 3, 3, 5.0)
        w.add_object("berry", 1, 0, "food")
        return w

    def test_movement_collision_pickup_and_persistence(self):
        w = self.make()
        w.add_agent("g3", 2, 0, 2.0)
        r = w.step({"g1": "east", "g3": "west"})
        self.assertEqual(w.state.agents["g1"], (1, 0))
        self.assertIn("food:berry", [e.get("picked") for e in r["events"] if e.get("picked")])
        self.assertGreater(w.state.energy["g1"], 5.0 - 0.5)
        # collision: g1 at 1,0 moving east into g3 at 2,0? move g3 to 1? test direct blocked
        w.step({"g3": "west"})  # g3 tries to move into g1 at 1,0
        self.assertEqual(w.state.agents["g3"], (2, 0))

    def test_checkpoint_tamper_and_restore(self):
        w = self.make(); w.step({"g1": "east"})
        cp = w.checkpoint()
        restored = PersistentWorld.restore(cp)
        self.assertEqual(restored.state.snapshot(), w.state.snapshot())
        cp["state"]["tick"] += 1
        with self.assertRaises(ValueError):
            PersistentWorld.restore(cp)

    def test_replay_and_counterfactual(self):
        w = self.make()
        start = PersistentWorld.restore(w.checkpoint())
        log = [{"g1": "east"}, {"g1": "south"}, {"g2": "west"}]
        for a in log: w.step(a)
        self.assertEqual(start.replay(log).state.snapshot(), w.state.snapshot())
        alt = w.counterfactual({"g1": "south"})
        self.assertNotEqual(alt.state.snapshot(), w.state.snapshot())
        self.assertEqual(alt.state.tick, w.state.tick + 1)

    def test_bounds_and_unknown_action_rejected(self):
        w = self.make()
        with self.assertRaises(ValueError):
            w.add_agent("bad", 9, 9)
        with self.assertRaises(ValueError):
            w.step({"g1": "teleport"})


if __name__ == "__main__":
    unittest.main()
