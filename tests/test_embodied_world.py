import math
import unittest

from genesis_model.embodied_world import EmbodiedWorld, WorldSimulationError


class TestEmbodiedWorld(unittest.TestCase):
    def test_force_actuator_limit_and_energy_accounting(self):
        w = EmbodiedWorld(10, 10, dt=0.1)
        w.add_body("robot", 2.0, 0.2, (2.0, 2.0), max_force_n=10.0)
        w.step({"robot": (4.0, 0.0)})
        b = w.bodies["robot"]
        self.assertAlmostEqual(b.velocity[0], 0.2)
        self.assertAlmostEqual(b.position[0], 2.02)
        self.assertGreater(w.actuator_energy_j, 0.0)
        # Requested 50 N is clamped to 10 N and flagged.
        out = w.step({"robot": (50.0, 0.0)})
        self.assertTrue(any(e["event"] == "actuator_saturated" for e in out["events"]))
        self.assertIn("actuator:saturated", w.bodies["robot"].contacts)

    def test_wall_bounce_and_range_sensor(self):
        w = EmbodiedWorld(10, 10, dt=0.1)
        w.add_body("robot", 1.0, 0.5, (0.6, 5.0), velocity=(-5.0, 0.0), restitution=0.5)
        w.step()
        b = w.bodies["robot"]
        self.assertGreaterEqual(b.position[0], b.radius_m)
        self.assertAlmostEqual(b.velocity[0], 2.5)
        self.assertIn("wall:left", b.contacts)
        self.assertAlmostEqual(w.range_sensor("robot", 0.0, 20.0), 10 - 0.5 - b.position[0], places=4)
        self.assertLessEqual(w.range_sensor("robot", 180.0, 1.0), 1.0)

    def test_obstacle_collision_and_contact_sensor(self):
        w = EmbodiedWorld(20, 10, dt=0.1)
        w.add_body("robot", 1.0, 0.3, (2.0, 5.0), velocity=(10.0, 0.0), restitution=0.0)
        w.add_obstacle("pillar", (3.5, 5.0), 0.5)
        self.assertAlmostEqual(w.range_sensor("robot", 0.0, 10.0), 0.7, places=5)
        readings = w.read_sensors()
        self.assertEqual(readings["provenance"]["evidenceClass"], "simulated")
        self.assertFalse(readings["provenance"]["physicalValidation"])
        w.step()
        b = w.bodies["robot"]
        self.assertIn("obstacle:pillar", b.contacts)
        self.assertTrue(any(e.get("with") == "obstacle:pillar" for e in w.events))
        self.assertGreaterEqual(math.hypot(b.position[0] - 3.5, b.position[1] - 5.0), 0.8 - 1e-9)

    def test_body_collision_conserves_momentum(self):
        w = EmbodiedWorld(20, 10, dt=0.1)
        w.add_body("a", 2.0, 0.5, (2.0, 5.0), velocity=(3.0, 0.0), restitution=0.5)
        w.add_body("b", 1.0, 0.5, (2.95, 5.0), velocity=(0.0, 0.0), restitution=0.5)
        p_before = 2.0 * 3.0 + 1.0 * 0.0
        w.step()
        p_after = 2.0 * w.bodies["a"].velocity[0] + 1.0 * w.bodies["b"].velocity[0]
        self.assertAlmostEqual(p_after, p_before, places=6)
        self.assertIn("body:a", w.bodies["b"].contacts)

    def test_snapshot_digest_restore_and_determinism(self):
        w = EmbodiedWorld(10, 10, dt=0.05, gravity=(0.0, -1.0))
        w.add_body("r", 1.0, 0.2, (2.0, 2.0), max_force_n=5.0)
        w.step({"r": (1.0, 0.0)})
        snap = w.snapshot()
        w2 = EmbodiedWorld.restore(snap)
        self.assertEqual(w2.snapshot()["digest_sha256"], snap["digest_sha256"])
        for _ in range(5):
            w.step({"r": (1.0, 0.0)}); w2.step({"r": (1.0, 0.0)})
        self.assertEqual(w.snapshot()["digest_sha256"], w2.snapshot()["digest_sha256"])
        bad = dict(snap); bad["tick"] = 99
        with self.assertRaises(WorldSimulationError):
            EmbodiedWorld.restore(bad)

    def test_invalid_inputs_fail_closed(self):
        w = EmbodiedWorld(10, 10)
        for args in [(float("nan"), 1.0, 0.2, (1, 1)), (1.0, -1.0, 0.2, (1, 1))]:
            with self.assertRaises(WorldSimulationError):
                w.add_body("x", *args)
        w.add_body("ok", 1.0, 0.2, (1, 1))
        with self.assertRaises(WorldSimulationError):
            w.step({"unknown": (1, 0)})
        with self.assertRaises(WorldSimulationError):
            w.step({"ok": (float("inf"), 0)})
        with self.assertRaises(WorldSimulationError):
            w.add_obstacle("o", (50, 50), 1.0)


if __name__ == "__main__":
    unittest.main()
