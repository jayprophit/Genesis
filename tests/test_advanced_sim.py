import sys, unittest, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.advanced_sim import LIFConnectome, NeuromorphicSTDP, SuperfluidLightField, VirtualNanoSwarm


class AdvancedSimTests(unittest.TestCase):
    def test_lif_spikes_refractory_and_snapshot(self):
        net = LIFConnectome(n_neurons=4, threshold=1.0, dt=0.1, refractory_steps=2)
        spikes = [sum(net.step([12.0] * 4)) for _ in range(6)]
        self.assertEqual(spikes, [4, 0, 0, 4, 0, 0])
        snap = net.snapshot()
        snap_steps = net.steps
        a = [net.step([12.0] * 4) for _ in range(3)]
        restored = LIFConnectome.restore(snap)
        b = [restored.step([12.0] * 4) for _ in range(3)]
        self.assertEqual(a, b)
        self.assertEqual(restored.steps, snap_steps + 3)

    def test_lif_validation(self):
        with self.assertRaises(ValueError):
            LIFConnectome(n_neurons=0)
        with self.assertRaises(ValueError):
            LIFConnectome(n_neurons=2, weights=[[0.1]])
        net = LIFConnectome(n_neurons=2)
        with self.assertRaises(ValueError):
            net.step([1.0])
        with self.assertRaises(ValueError):
            net.run(-1)

    def test_neuromorphic_stdp_causal_potentiation(self):
        syn = NeuromorphicSTDP(n_neurons=2, learning_rate=0.2)
        self.assertEqual(syn.step(1.0, [2.0, 0.0]), [0])
        self.assertAlmostEqual(syn.weights[1][0], 0.05)
        self.assertEqual(syn.step(1.0, [0.0, 2.0]), [1])
        self.assertGreater(syn.weights[1][0], 0.05)
        self.assertEqual(syn.events, 2)
        with self.assertRaises(ValueError):
            syn.step(0, [0, 0])

    def test_superfluid_field_norm_and_determinism(self):
        f1 = SuperfluidLightField(n=12, dt=0.05, coupling=0.05)
        f2 = SuperfluidLightField.restore(f1.snapshot())
        self.assertAlmostEqual(f1.norm(), 1.0, places=9)
        obs_a = [f1.observable() for _ in range(4)]
        obs_b = [f2.observable() for _ in range(4)]
        self.assertEqual(obs_a, obs_b)
        for o in obs_a:
            self.assertAlmostEqual(o["norm"], 1.0, places=9)
            self.assertTrue(math.isfinite(o["mean_position"]))
            self.assertTrue(math.isfinite(o["spread"]))

    def test_superfluid_field_validation(self):
        with self.assertRaises(ValueError):
            SuperfluidLightField(n=2)
        with self.assertRaises(ValueError):
            SuperfluidLightField(n=4, psi=[1 + 0j])
        with self.assertRaises(ValueError):
            SuperfluidLightField.restore({"n": 4, "psi": []})

    def test_nano_swarm_converges_stays_in_bounds_and_deterministic(self):
        swarm = VirtualNanoSwarm(n_agents=2, bounds=10, speed=0.4, sense_radius=4.0, target=[4.0, 5.0],
                                 positions=[[5.0, 5.0], [6.0, 5.0]], seed=7)
        start = swarm.task_error()
        for _ in range(20):
            err = swarm.step(0.1)
        self.assertLess(err, start)
        self.assertLess(swarm.task_error(), start)
        for x, y in swarm.positions:
            self.assertTrue(0.0 <= x <= 10.0 and 0.0 <= y <= 10.0)
        snap = swarm.snapshot()
        next_a = swarm.step(0.1)
        restored = VirtualNanoSwarm.restore(snap)
        next_b = restored.step(0.1)
        self.assertEqual(next_a, next_b)
        self.assertEqual(swarm.positions, restored.positions)

    def test_nano_swarm_validation_and_target(self):
        sw = VirtualNanoSwarm(n_agents=2, target=[2.0, 3.0], positions=[[2.0, 3.0], [2.0, 3.0]])
        self.assertEqual(sw.task_error(), 0.0)
        with self.assertRaises(ValueError):
            sw.step(0)
        with self.assertRaises(ValueError):
            VirtualNanoSwarm(n_agents=1)
        with self.assertRaises(ValueError):
            VirtualNanoSwarm.restore({"n": 2, "positions": [[1, 2]]})

    def test_snapshots_are_detached_copies(self):
        sw = VirtualNanoSwarm(n_agents=2, seed=3, positions=[[9, 9], [8, 8]])
        snap = sw.snapshot()
        sw.step(0.1)
        self.assertEqual(snap["positions"], [[9, 9], [8, 8]])
        f = SuperfluidLightField(n=8); fs = f.snapshot(); f.step()
        self.assertEqual(fs["psi"], SuperfluidLightField.restore(fs).snapshot()["psi"])


if __name__ == "__main__":
    unittest.main()
