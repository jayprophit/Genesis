"""Local cognitive primitives must not imply verified truth or authorization."""
import math
import unittest
from dataclasses import FrozenInstanceError

from genesis_model.coordination import SpecialistRegistry, Consensus, TaskAuction, arbitrate_conflict
from genesis_model.memory_layers import LayeredMemoryStore, MemoryError
from genesis_model import metacognition as mc


class CollectiveIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.registry = SpecialistRegistry()
        self.registry.register("a", ["code"], 0.8)
        self.registry.register("b", ["code"], 0.5)

    def test_detached_immutable_cards_and_revoked_registry(self):
        card = self.registry.discover("code")[0]
        with self.assertRaises((FrozenInstanceError, AttributeError)):
            card.reputation = 100
        with self.assertRaises(AttributeError):
            card.capabilities.add("admin")
        copied = self.registry.agents
        copied.clear()
        self.assertEqual(len(self.registry.discover("code")), 2)
        self.registry.revoke("a")
        self.assertEqual([x.agent_id for x in self.registry.discover("code")], ["b"])

    def test_reputation_requires_finite_bounded_real_input(self):
        for bad in (float("nan"), float("inf"), -1, 1.1, True):
            with self.assertRaises(ValueError):
                self.registry.register("invalid", ["code"], bad)
        for val in ("yes", 1, None):
            with self.assertRaises(ValueError):
                self.registry.update_reputation("a", val)
        for weight in (-1, 1.1, float("nan"), True):
            with self.assertRaises(ValueError):
                self.registry.update_reputation("a", True, weight)
        self.assertEqual(self.registry.agents["a"].reputation, 0.8)

    def test_unknown_revoked_voters_cannot_amplify_consensus(self):
        self.registry.revoke("b")
        result = Consensus(self.registry).vote("p", {"a": "yes", "b": "no", "unknown": "no"}, ["yes", "no"])
        self.assertEqual(result["winner"], "yes")
        self.assertEqual(result["excluded_voters"], {"b": "inactive", "unknown": "unregistered"})
        self.assertFalse(result["truth_verified"])
        self.assertEqual(result["totals"], {"yes": 0.8, "no": 0.0})

    def test_consensus_keeps_dissent_and_refuses_malformed_inputs(self):
        c = Consensus(self.registry)
        r = c.vote("p", {"a":"yes","b":"no"}, ["yes","no"], quorum=0.6)
        self.assertEqual(r["dissent"], {"b": "no"})
        self.assertFalse(r["truth_verified"])
        for q in (float("nan"), True, -1, 1.1):
            self.assertEqual(c.vote("p", {"a":"yes"}, ["yes","no"], quorum=q)["status"], "invalid")
        self.assertEqual(c.vote("p", {"a":"yes"}, ["yes","yes"])["status"], "invalid")
        self.assertEqual(c.vote("p", {"a":"unknown"}, ["yes","no"])["status"], "no_votes")

    def test_nonfinite_or_bool_assignment_scores_are_not_awarded(self):
        auc = TaskAuction(self.registry)
        for bad in (float("nan"), float("inf"), True, "free"):
            self.assertEqual(auc.run("code", {"a":bad})["status"], "no_bid")
        with self.assertRaises(ValueError):
            auc.run("code", {"a":1}, max_price=float("nan"))
        with self.assertRaises(ValueError):
            arbitrate_conflict({"a": (1, 0.9)})
        with self.assertRaises(ValueError):
            arbitrate_conflict({"a": (True, float("nan"))})


class MemoryIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.memory = LayeredMemoryStore()
        self.addCleanup(self.memory.close)

    def test_promoted_layers_cannot_be_inserted_directly(self):
        for layer in ("L4", "L5", "L6", "L7"):
            with self.assertRaises(MemoryError):
                self.memory.add("untested", source="fixture", layer=layer)
        self.assertEqual(self.memory.stats(), {})

    def test_content_and_high_layer_evidence_cannot_be_silently_rewritten(self):
        item = self.memory.add("original", source="fixture")
        with self.assertRaises(MemoryError):
            self.memory.update_fields(item.id, content="modified")
        self.memory.promote(item.id, "L1")
        self.memory.promote(item.id, "L3")
        item = self.memory.promote(item.id, "L4", evidence=["evidence-1"])
        with self.assertRaises(MemoryError):
            self.memory.update_fields(item.id, evidence=[])
        self.assertEqual(self.memory.get(item.id).content, "original")
        self.assertEqual(self.memory.get(item.id).evidence, ["evidence-1"])

    def test_invalid_metadata_does_not_partially_update(self):
        item = self.memory.add("original", source="fixture", kind="claim")
        with self.assertRaises(MemoryError):
            self.memory.update_fields(item.id, kind="event", confidence=float("nan"))
        self.assertEqual(self.memory.get(item.id).kind, "claim")
        self.assertEqual(self.memory.get(item.id).version, 1)
        with self.assertRaises(MemoryError):
            self.memory.add("bad", source="fixture", evidence="not-a-list")
        with self.assertRaises(MemoryError):
            self.memory.add("bad", source="fixture", confidence=True)

    def test_dedupe_does_not_merge_distinct_claim_keys(self):
        a = self.memory.add("same", source="fixture", key="one")
        b = self.memory.add("same", source="fixture", key="two")
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(self.memory.conflicts("two")[0].id, b.id)

    def test_truthy_promotion_flags_and_superseded_item_refused(self):
        item = self.memory.add("original", source="fixture", layer="L3", evidence=["one"])
        with self.assertRaises(MemoryError):
            self.memory.promote(item.id, "L5", tested="yes")
        a = self.memory.add("a", source="fixture", key="key")
        b = self.memory.add("b", source="fixture", key="key")
        self.memory.resolve_conflict("key", b.id)
        with self.assertRaises(MemoryError):
            self.memory.promote(a.id, "L1")

    def test_hash_corruption_refused(self):
        item = self.memory.add("original", source="fixture")
        self.memory.conn.execute("UPDATE memory_items SET content=? WHERE id=?", ("changed",item.id))
        self.memory.conn.commit()
        with self.assertRaises(MemoryError):
            self.memory.get(item.id)


class CalibrationIntegrityTests(unittest.TestCase):
    def test_calibration_rejects_nonfinite_out_of_range_or_nonbool_outcomes(self):
        for bad in ((float("nan"), True), (2, True), (0.8, "false"), (True, True)):
            for fn in (mc.brier_score, mc.expected_calibration_error):
                with self.assertRaises(ValueError):
                    fn([bad])
        with self.assertRaises(ValueError):
            mc.expected_calibration_error([(0.5, True)], bins=True)
        with self.assertRaises(ValueError):
            mc.should_abstain(True)

    def test_reflection_and_active_learning_do_not_coerce_inputs(self):
        log = mc.ReflectionLog()
        with self.assertRaises(ValueError):
            log.add("fixture", 0.8, "false")
        self.assertEqual(log.summary()["count"], 0)
        with self.assertRaises(ValueError):
            mc.select_active_learning([{"id":"a","confidence":float("nan")}])

    def test_reflection_history_cannot_be_replaced_through_public_views(self):
        log=mc.ReflectionLog()
        entry=log.add("fixture",0.9,False)
        log.entries[:]=[mc.Reflection("forged",1.0,True)]
        object.__setattr__(entry,"outcome_correct",True)
        view=log.entries
        object.__setattr__(view[0],"outcome_correct",True)
        report=log.report()
        self.assertEqual(report["summary"]["count"],1)
        self.assertEqual(report["summary"]["accuracy"],0.0)
        self.assertAlmostEqual(report["summary"]["brier"],0.81)
        self.assertEqual(report["summary"]["outcome_basis"],"caller_declared_local_outcomes")
        self.assertFalse(report["summary"]["independent_acceptance"])
        self.assertFalse(report["summary"]["persistent"])
        self.assertTrue(any("overconfidence" in x for x in report["issues"]))
        with self.assertRaises(ValueError):
            log.add("invalid",10**1000,True)
        self.assertEqual(log.summary()["count"],1)

    def test_runtime_reflection_reports_local_declared_scope_and_does_not_claim_persistence(self):
        from genesis_model.runtime import GenesisRuntime
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            result=rt.reflect("benign fixture",0.8,False)
            self.assertFalse(result["summary"]["independent_acceptance"])
            self.assertEqual(result["summary"]["accuracy"],0.0)
            rt.reflections.entries.clear()
            self.assertEqual(rt.snapshot()["reflections"]["count"],1)
            rt.close()
            rt=GenesisRuntime(td)
            try:
                self.assertEqual(rt.snapshot()["reflections"]["count"],0)
                self.assertFalse(rt.snapshot()["reflections"]["persistent"])
            finally:
                rt.close()

    def test_contradiction_rejects_lossy_json_coercion_and_duplicate_claim_identity(self):
        def claim(value,identity="a"):
            return {"subject":"s","predicate":"p","id":identity,"value":value}
        for value in ({1:"x"},("x",),float("nan"),"\ud800"):
            with self.assertRaises(ValueError):
                mc.detect_contradictions([claim(value),claim({"1":"x"},"b")])
        for identity in ("a",True,"",[]):
            with self.assertRaises(ValueError):
                mc.detect_contradictions([claim(1),claim(2,identity)])

    def test_runtime_contradiction_retains_per_claim_value_binding_without_verified_sources(self):
        from genesis_model.runtime import GenesisRuntime
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                claims=[{"subject":"s","predicate":"p","value":{"elements":[1]},"id":"a"},
                        {"subject":"s","predicate":"p","value":{"elements":[2]}}]
                result=rt.contradictions(claims)[0]
                self.assertFalse(result["truth_verified"])
                self.assertFalse(result["source_identity_verified"])
                self.assertEqual(result["claim_references"],[
                    {"input_index":0,"claim_id":"a","value":{"elements":[1]}},
                    {"input_index":1,"claim_id":None,"value":{"elements":[2]}}])
                claims[0]["value"]["elements"].append(3)
                self.assertEqual(result["claim_references"][0]["value"],{"elements":[1]})
            finally:
                rt.close()

    def test_contradiction_preserves_value_types_and_not_truth(self):
        r = mc.detect_contradictions([{"subject":"s","predicate":"p","value":1,"id":"a"},
                                      {"subject":"s","predicate":"p","value":"1","id":"b"}])
        self.assertEqual(len(r), 1)
        self.assertCountEqual(r[0]["values"], [1,"1"])
        self.assertFalse(r[0]["truth_verified"])
