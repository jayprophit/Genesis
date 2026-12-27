import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.organism_sim import DigitalOrganism


class OrganismTests(unittest.TestCase):
    def test_circadian_sleep_wake_and_consolidation(self):
        org = DigitalOrganism()
        for _ in range(24):
            org.step(compute_load=1.0)
        self.assertTrue(org.state.asleep)  # hour 0 sleep window
        self.assertGreaterEqual(org.state.consolidated_cycles, 1)
        for _ in range(24):
            org.step(compute_load=0.5)
        self.assertTrue(org.state.awake or org.state.asleep)  # deterministic state

    def test_immune_quarantine_and_recovery(self):
        org = DigitalOrganism()
        before = org.state.health
        obs = org.step(threat="prompt-injection-file", compute_load=2.0)
        self.assertIn("prompt-injection-file", obs["immune_quarantine"])
        self.assertLess(org.state.health, before)
        for _ in range(3):
            org.step(compute_load=1.0)
        self.assertNotIn("prompt-injection-file", org.state.quarantine)
        self.assertGreater(org.state.health, before - 8)

    def test_homeostasis_bounds_and_checkpoint(self):
        org = DigitalOrganism()
        for _ in range(100):
            org.step(compute_load=3.0, ambient_temp=40.0)
        self.assertGreaterEqual(org.state.energy, 0.0)
        self.assertLessEqual(org.state.energy, 100.0)
        data = org.export()
        restored = DigitalOrganism.restore(data)
        self.assertEqual(restored.checkpoint_hash(), org.checkpoint_hash())
        data["state"]["energy"] += 1
        with self.assertRaises(ValueError):
            DigitalOrganism.restore(data)

    def test_deterministic(self):
        a = DigitalOrganism(); b = DigitalOrganism()
        for i in range(40):
            a.step(compute_load=1.5, threat="t1" if i == 5 else None)
            b.step(compute_load=1.5, threat="t1" if i == 5 else None)
        self.assertEqual(a.checkpoint_hash(), b.checkpoint_hash())


if __name__ == "__main__":
    unittest.main()
