"""Stage 36/37 Genesis runtime integration and Ghost regression tests."""
import json
import tempfile
import unittest

from genesis_model.ghost import Ghost, GhostError
from genesis_model.identity import PersistentIdentity
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError, demo


class TestGenesisRuntimeIntegration(unittest.TestCase):
    def test_demo_connects_identity_memory_tools_lowbit_protocol_embodiment_ghost(self):
        with tempfile.TemporaryDirectory() as td:
            out = demo(td)
            snap = out["snapshot"]
            self.assertTrue(snap["identity_verified"])
            self.assertTrue(snap["ghost_verified"])
            self.assertEqual(snap["cycles"], 1)
            self.assertGreaterEqual(snap["memory"]["L0"], 3)
            self.assertGreaterEqual(snap["graph"]["edges"], 1)
            self.assertEqual(out["tool_calculator"]["ok"], True)
            self.assertAlmostEqual(out["tool_calculator"]["output"]["value"], 2330.0, delta=5.0)
            for key in ("ternary_lossless", "binary_lossless", "four_bit_lossless", "pattern_lossless"):
                self.assertTrue(out["lowbit"][key])
            self.assertEqual(out["protocol"]["send_status"], "delivered")
            self.assertEqual(out["protocol"]["received"], 1)
            self.assertEqual(out["cycle"]["organism"]["homeostasis_ok"], True)
            self.assertEqual(out["cycle"]["embodied"]["sensors_provenance"]["evidenceClass"], "simulated")
            self.assertTrue(out["evidence_digest"].startswith("sha256:"))

    def test_persistence_reopens_identity_memory_graph_ghost(self):
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td, owner="owner-a")
            item = rt.ingest("persistent silicon fact", source="test", confidence=0.8, tags=["silicon"])
            other = rt.ingest("second persistent fact", source="test", confidence=0.7, tags=["silicon"])
            rt.link_memory(item["graph_id"], other["graph_id"], "supports")
            rt.run_cycle("persist state")
            head = rt.identity.current.hash
            ghost_head = rt.ghost.traces[-1].trace_hash
            cycles = rt.identity.current.state["cycles"]
            rt.close()
            reopened = GenesisRuntime(td)
            self.assertEqual(reopened.identity.current.hash, head)
            self.assertEqual(int(reopened.identity.current.state["cycles"]), cycles)
            self.assertEqual(reopened.graph.stats()["records"], 3)
            self.assertEqual(reopened.graph.stats()["edges"], 1)
            self.assertEqual(reopened.ghost.traces[-1].trace_hash, ghost_head)
            self.assertTrue(reopened.ghost.verify(reopened.identity))
            recalled = reopened.recall("persistent silicon")
            self.assertTrue(any("persistent silicon fact" in x["content"] for x in recalled["layered"]))
            reopened.close()

    def test_ghost_tamper_detection_and_identity_integrity(self):
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            rt.run_cycle("first")
            data = rt.ghost.export()
            restored = Ghost.restore(data, rt.identity)
            self.assertTrue(restored.verify(rt.identity))
            data["traces"][0]["world_digest"] = "sha256:" + "0" * 64
            with self.assertRaises(GhostError):
                Ghost.restore(data, rt.identity)
            exported_identity = rt.identity.export()
            exported_identity["versions"][0]["state"]["core_values"] = ["tampered"]
            with self.assertRaises(Exception):
                PersistentIdentity.load(exported_identity)
            rt.close()

    def test_agent_control_loop_when_torch_available(self):
        try:
            import torch  # noqa: F401
        except Exception:
            self.skipTest("torch unavailable on this worker")
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            result = rt.run_agent("compute 6*7",
                                  ['<|tool_call|>{"name":"calculator","arguments":{"expression":"6*7"}}<|/tool_call|>',
                                   "The answer is 42."])
            self.assertEqual(result["answer"], "The answer is 42.")
            self.assertTrue(result["tool_results"][0]["ok"])
            self.assertEqual(result["tool_results"][0]["output"]["value"], 42)
            rt.close()


if __name__ == "__main__":
    unittest.main()
