import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.coordination import SpecialistRegistry, TaskAuction, Consensus, detect_deadlock, arbitrate_conflict


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.reg = SpecialistRegistry()
        self.reg.register("a", ["code", "review"], 0.8)
        self.reg.register("b", ["code"], 0.5)
        self.reg.register("c", ["review"], 0.9)

    def test_registry_discovery_reputation_revocation(self):
        self.assertEqual([a.agent_id for a in self.reg.discover("code")], ["a", "b"])
        self.assertGreater(self.reg.update_reputation("b", True), 0.5)
        self.reg.revoke("a")
        self.assertEqual([a.agent_id for a in self.reg.discover("code")], ["b"])

    def test_auction_eligibility_and_budget(self):
        auc = TaskAuction(self.reg)
        res = auc.run("code", {"b": 1.0, "a": 5.0, "c": 0.1})
        self.assertEqual(res["status"], "awarded")
        self.assertEqual(res["winner"], "b")  # 0.5/(1+1) beats 0.8/(1+5)
        self.assertNotIn("c", res["eligible"])
        self.assertEqual(auc.run("code", {"a": 100}, max_price=10)["status"], "no_bid")

    def test_consensus_quorum_weights_tie(self):
        con = Consensus(self.reg)
        res = con.vote("p1", {"a": "yes", "b": "no"}, ["yes", "no"], quorum=0.6)
        self.assertEqual(res["status"], "accepted")
        self.assertEqual(res["winner"], "yes")
        tie = Consensus()  # equal weights
        self.assertEqual(tie.vote("p2", {"a": "yes", "b": "no"}, ["yes", "no"])["status"], "tie")

    def test_deadlock_detection_and_arbitration(self):
        self.assertEqual(detect_deadlock({"a": "b", "b": "c", "c": "a"}), ["a", "b", "c", "a"])
        self.assertEqual(detect_deadlock({"a": "b", "b": "done"}), [])
        r = arbitrate_conflict({"x": (False, 0.99), "y": (True, 0.5), "z": (True, 0.7)})
        self.assertEqual(r.winner, "z")
        self.assertEqual(r.rejected, ["y", "x"])


    def test_deadlock_long_chain_and_cycle_without_recursion_overflow(self):
        chain={"node-%05d"%i:"node-%05d"%(i+1) for i in range(5000)}
        self.assertEqual(detect_deadlock(chain),[])
        chain["node-05000"]="node-04998"
        self.assertEqual(detect_deadlock(chain),["node-04998","node-04999","node-05000","node-04998"])

    def test_deadlock_rejects_malformed_edges_even_in_unrelated_component(self):
        for graph in ([], {"a":None},{"a":True},{"a":["b"]},{"": "a"},
                      {"a":" a"}, {"a":"a","b":None}, {1:"a"}):
            with self.assertRaises(ValueError):
                detect_deadlock(graph)

    def test_deadlock_deterministic_self_cycle_and_shared_terminal_paths(self):
        graph={"z":"z","b":"a","a":"b","m":"done","n":"m"}
        self.assertEqual(detect_deadlock(graph),["a","b","a"])
        self.assertEqual(detect_deadlock(dict(reversed(list(graph.items())))),["a","b","a"])
        self.assertEqual(detect_deadlock({"z":"z"}),["z","z"])
        self.assertEqual(detect_deadlock({"a":"done","b":"a","c":"b"}),[])


if __name__ == "__main__":
    unittest.main()
