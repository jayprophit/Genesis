"""Tests for the absorbed hive-mind agent communication bridge (stdlib only)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genesis_model import communication_bridge as cb  # noqa: E402


class EnvelopeTests(unittest.TestCase):
    def test_make_and_validate(self):
        env = cb.make_envelope(sender="a", receiver="b", payload={"text": "hi"}, language="atsm")
        self.assertEqual(env["schema"], cb.SCHEMA)
        self.assertEqual(env["content_hash"], cb.content_hash({"text": "hi"}))
        self.assertIs(cb.validate_envelope(env), env)

    def test_tamper_and_missing_fields_rejected(self):
        env = cb.make_envelope(sender="a", receiver="b", payload={"text": "hi"})
        env["payload"]["text"] = "changed"
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(env)
        broken = dict(env)
        broken.pop("message_id")
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(broken)

    def test_canonical_payload_refuses_ambiguous_or_nonfinite_types(self):
        for payload in ({1:"value"}, {"x":(1,2)}, {"x":float("nan")}, {"x":float("inf")}):
            with self.subTest(payload=payload),self.assertRaises(cb.EnvelopeError):
                cb.make_envelope(sender="a", receiver="b", payload=payload)

    def test_malformed_typed_fields_refuse_without_coercion(self):
        for field, value in (("logical_clock", True),("logical_clock", 1.5),
                             ("logical_clock", -1),("message_id", ""),
                             ("timestamp", "not-a-time"),("sender", {"agent_id": 7}),
                             ("evidence_refs", "abc"),("permissions_requested", [7])):
            with self.subTest(field=field,value=value),self.assertRaises(cb.EnvelopeError):
                cb.make_envelope(sender="a",receiver="b",**{field:value}) if field!="sender" else cb.make_envelope(sender=value,receiver="b")
        env=cb.make_envelope(sender="a",receiver="b",permissions_requested=["fixture.read"])
        env["approval"]["required"]=1
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(env)
        env["approval"]=[]
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(env)

    def test_envelope_payload_is_detached_from_caller(self):
        payload={"nested":[1]}
        env=cb.make_envelope(sender="a",receiver="b",payload=payload)
        payload["nested"].append(2)
        self.assertEqual(env["payload"],{"nested":[1]})
        cb.validate_envelope(env)

    def test_runtime_roundtrip_does_not_replace_invalid_falsey_payloads(self):
        import tempfile
        from genesis_model.runtime import GenesisRuntime
        with tempfile.TemporaryDirectory() as td:
            runtime=GenesisRuntime(td)
            try:
                for payload in ([], False, "", 0):
                    with self.subTest(payload=payload),self.assertRaises(cb.EnvelopeError):
                        runtime.protocol_roundtrip(payload)
                self.assertEqual(runtime.protocol_roundtrip({})["content_hash"],cb.content_hash({}))
                self.assertEqual(runtime.protocol_roundtrip(None)["received"],1)
            finally:
                runtime.close()

    def test_unknown_language_and_performative_rejected(self):
        env = cb.make_envelope(sender="a", receiver="b")
        env["language"] = "made-up"
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(env)
        env = cb.make_envelope(sender="a", receiver="b")
        env["performative"] = "raise-privileges"
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(env)

    def test_permissions_require_approval_flag(self):
        env = cb.make_envelope(sender="a", receiver="b", permissions_requested=["fs.write"])
        self.assertTrue(env["approval"]["required"])
        env["approval"]["required"] = False
        with self.assertRaises(cb.EnvelopeError):
            cb.validate_envelope(env)


class AdapterTests(unittest.TestCase):
    def test_language_registry_has_at_least_five_structured_and_gobble_gated(self):
        langs = {x["language"]: x for x in cb.describe_languages()}
        for name in ("atsm", "mcp", "a2a", "fipa-acl", "kqml", "agentspeak"):
            self.assertIn(name, langs)
        self.assertEqual(langs["gobble-unspecified"]["status"], "SPEC_REQUIRED")

    def test_mcp_roundtrip(self):
        ad = cb.MCPAdapter()
        env = ad.to_at_sm({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                           "params": {"name": "search", "arguments": {"q": "x"}}},
                          sender="agent-a", receiver="mcp-1")
        self.assertEqual(env["language"], "mcp")
        self.assertEqual(env["capability"], "mcp:search")
        back = ad.from_at_sm(env)
        self.assertEqual(back["method"], "tools/call")
        self.assertEqual(back["params"]["name"], "search")

    def test_mcp_rejects_malformed_or_lossy_tool_call_shapes(self):
        ad=cb.MCPAdapter()
        valid={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search"}}
        self.assertEqual(ad.from_at_sm(ad.to_at_sm(valid))["params"]["arguments"],{})
        for raw in ({**valid,"id":True},{**valid,"id":None},{**valid,"id":1.5},
                    {**valid,"params":{"name":12}}, {**valid,"params":{"name":"search","arguments":False}},
                    {**valid,"params":{"name":"search","arguments":[]}},
                    {**valid,"params":{"name":"search","arguments":None}},
                    {**valid,"params":{"name":"search","_meta":{}}},
                    {**valid,"extra":True}):
            with self.assertRaises(cb.EnvelopeError):
                ad.to_at_sm(raw)

    def test_mcp_cannot_turn_other_speech_act_or_privileged_envelope_into_bare_request(self):
        ad=cb.MCPAdapter()
        valid={"jsonrpc":"2.0","id":"fixture","method":"tools/call","params":{"name":"search","arguments":{"q":"x"}}}
        env=ad.to_at_sm(valid)
        for change in ({"language":"atsm"},{"performative":"inform"},{"status":"done"},{"status":"rejected"},
                       {"capability":"mcp:different"}):
            with self.assertRaises(cb.EnvelopeError):
                ad.from_at_sm(dict(env,**change))
        privileged=ad.to_at_sm(valid,permissions_requested=["fixture.read"])
        with self.assertRaises(cb.EnvelopeError):
            ad.from_at_sm(privileged)
        privileged["approval"]["decision"]="approved"
        with self.assertRaises(cb.EnvelopeError):
            ad.from_at_sm(privileged)
        returned=ad.from_at_sm(env)
        returned["params"]["arguments"]["q"]="changed"
        self.assertEqual(env["payload"]["arguments"]["q"],"x")
        cb.validate_envelope(env)

    def test_a2a_and_acl_adapters(self):
        a2a = cb.A2AAdapter()
        env = a2a.to_at_sm({"task": {"id": "t1", "state": "request"}, "message": "do it"},
                           sender="a", receiver="b")
        self.assertEqual(env["payload"]["task_id"], "t1")
        self.assertEqual(a2a.from_at_sm(env)["kind"], "task")

        fipa = cb.FIPAACLAdapter()
        env = fipa.to_at_sm({"performative": "request", "sender": "x", "receiver": "y", "payload": {"p": 1}})
        self.assertEqual(env["performative"], "request")
        self.assertEqual(fipa.from_at_sm(env)["payload"], {"p": 1})

        kqml = cb.KQMLAdapter()
        env = kqml.to_at_sm({"performative": "tell", "sender": "x", "receiver": "y", "content": "hello"})
        self.assertEqual(env["performative"], "inform")
        self.assertEqual(env["payload"]["content"], "hello")

    def test_agentspeak_adapter(self):
        ad = cb.AgentSpeakAdapter()
        env = ad.to_at_sm(["send", "tell", "peer", "hello"], sender="bdi-1")
        self.assertEqual(env["language"], "agentspeak")
        self.assertEqual(env["performative"], "inform")
        self.assertEqual(env["payload"]["content"], "hello")
        self.assertEqual(ad.from_at_sm(env)["receiver"], "peer")

    def test_gobble_requires_owner_grammar_and_never_invents(self):
        ad = cb.GobbleAdapter()
        self.assertFalse(ad.spec_available)
        with self.assertRaises(cb.GobbleSpecMissing):
            ad.to_at_sm({"performative": "inform", "payload": {"x": 1}})
        grammar = {"version": "owner-0.1", "performatives": ["inform", "request"]}
        ad2 = cb.GobbleAdapter(grammar)
        self.assertTrue(ad2.spec_available)
        env = ad2.to_at_sm({"performative": "inform", "payload": {"x": 1}}, sender="g1", receiver="g2")
        self.assertEqual(env["language"], "gobble-unspecified")
        self.assertEqual(ad2.from_at_sm(env)["payload"], {"x": 1})


class LoopbackBusTests(unittest.TestCase):
    def setUp(self):
        self.bus = cb.LoopbackBus()
        self.received = []

    def handler(self, env):
        self.received.append(env)
        return {"ok": True}

    def test_delivery_dedupe_queue_and_flush(self):
        self.bus.register("b", self.handler)
        env = cb.make_envelope(sender="a", receiver="b", payload={"n": 1}, message_id="m-1")
        first = self.bus.send(env)
        self.assertEqual(first["status"], "delivered")
        duplicate = self.bus.send(env)
        self.assertEqual(duplicate["status"], "duplicate")
        self.assertEqual(len(self.received), 1)

        queued_env = cb.make_envelope(sender="a", receiver="offline", payload={"n": 2}, message_id="m-2")
        queued = self.bus.send(queued_env)
        self.assertEqual(queued["status"], "queued")
        self.assertEqual(len(self.bus.outbox), 1)
        self.bus.register("offline", self.handler)
        flushed = self.bus.flush("offline")
        self.assertEqual(len(flushed), 1)
        self.assertEqual(flushed[0]["status"], "delivered")
        self.assertEqual(len(self.bus.outbox), 0)

    def test_privilege_request_denied_by_default_and_audited(self):
        self.bus.register("b", self.handler)
        env = cb.make_envelope(sender="a", receiver="b", payload={}, permissions_requested=["shell.exec"])
        res = self.bus.send(env)
        self.assertEqual(res["status"], "rejected")
        self.assertTrue(any(e.event == "rejected" for e in self.bus.audit))
        self.assertEqual(len(self.received), 0)

    def test_queued_privilege_is_rechecked_when_receiver_appears(self):
        state={"allowed":True}
        bus=cb.LoopbackBus(policy_gate=lambda _:cb.PolicyDecision(state["allowed"], "fixture gate"))
        env=cb.make_envelope(sender="a",receiver="offline",permissions_requested=["fixture.read"])
        self.assertEqual(bus.send(env)["status"],"queued")
        state["allowed"]=False
        bus.register("offline",self.handler)
        self.assertEqual(bus.flush()[0]["status"],"rejected")
        self.assertEqual(self.received,[])
        self.assertEqual(bus.outbox,[])

    def test_gate_requires_explicit_boolean_and_cannot_mutate_dispatch(self):
        for value in ("yes", 1, {"allowed":False}, cb.PolicyDecision("no")):
            with self.subTest(value=value):
                bus=cb.LoopbackBus(policy_gate=lambda _:value)
                bus.register("b",self.handler)
                self.assertEqual(bus.send(cb.make_envelope(sender="a",receiver="b"))["status"],"rejected")
        self.assertEqual(self.received,[])
        def gate(msg):
            msg["receiver"]["agent_id"]="other"
            msg["payload"]["x"]="changed"
            return True
        bus=cb.LoopbackBus(policy_gate=gate)
        bus.register("b",self.handler)
        bus.register("other",lambda _:self.fail("mutated policy destination reached"))
        env=cb.make_envelope(sender="a",receiver="b",payload={"x":"original"})
        self.assertEqual(bus.send(env)["status"],"delivered")
        self.assertEqual(self.received[-1]["payload"],{"x":"original"})
        self.assertEqual(self.received[-1]["receiver"]["agent_id"],"b")

    def test_policy_exception_and_reentrant_queue_capacity_fail_closed(self):
        def broken(_):
            raise RuntimeError("synthetic gate failure")
        bus=cb.LoopbackBus(policy_gate=broken)
        bus.register("b", self.handler)
        self.assertEqual(bus.send(cb.make_envelope(sender="a",receiver="b"))["status"],"rejected")
        self.assertEqual(self.received,[])
        bus=cb.LoopbackBus(queue_limit=2)
        first=cb.make_envelope(sender="a",receiver="b",message_id="first")
        second=cb.make_envelope(sender="a",receiver="offline",message_id="second")
        self.assertEqual(bus.send(first)["status"],"queued")
        self.assertEqual(bus.send(second)["status"],"queued")
        self.assertEqual(bus.send(cb.make_envelope(sender="a",receiver="offline",message_id="overflow"))["status"],"rejected")
        def handler(msg):
            self.assertEqual(bus.send(first)["status"],"duplicate")
            self.assertEqual(bus.send(cb.make_envelope(sender="a",receiver="new",message_id="third"))["status"],"queued")
            self.assertEqual(bus.send(cb.make_envelope(sender="a",receiver="new",message_id="overflow2"))["status"],"rejected")
            self.received.append(msg)
            return True
        bus.register("b",handler)
        self.assertEqual(bus.flush()[0]["status"],"delivered")
        self.assertEqual([msg["message_id"] for msg in bus.outbox],["second","third"])
        self.assertEqual(bus.describe()["queued"],2)

    def test_pending_queue_snapshot_and_identity_survive_dedupe_eviction(self):
        bus=cb.LoopbackBus(dedupe_limit=1)
        first=cb.make_envelope(sender="a",receiver="offline",payload={"x":1},message_id="pending")
        self.assertEqual(bus.send(first)["status"],"queued")
        exposed=bus.outbox
        exposed[0]["payload"]["x"]=99
        bus.register("online",self.handler)
        self.assertEqual(bus.send(cb.make_envelope(sender="a",receiver="online",message_id="other"))["status"],"delivered")
        self.assertEqual(bus.send(first)["status"],"duplicate")
        different=cb.make_envelope(sender="a",receiver="offline",payload={"x":2},message_id="pending")
        self.assertEqual(bus.send(different)["status"],"id_conflict")
        bus.register("offline",self.handler)
        self.assertEqual(len(bus.flush()),1)
        self.assertEqual(self.received[-1]["payload"],{"x":1})

    def test_handler_cannot_rewrite_delivery_audit_metadata(self):
        bus=cb.LoopbackBus()
        def handler(msg):
            msg["message_id"]="changed"
            msg["receiver"]["agent_id"]="other"
            return "ok"
        bus.register("b",handler)
        original=cb.make_envelope(sender="a",receiver="b",message_id="original")
        self.assertEqual(bus.send(original)["message_id"],"original")
        self.assertEqual((bus.audit[-1].message_id,bus.audit[-1].detail),("original","b"))

    def test_multi_language_delivery_simulation(self):
        self.bus.register("genesis", self.handler)
        adapters = [cb.MCPAdapter(), cb.A2AAdapter(), cb.FIPAACLAdapter(), cb.KQMLAdapter(), cb.AgentSpeakAdapter()]
        raws = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "echo", "arguments": {"x": 1}}},
            {"task": {"id": "t1", "state": "request"}, "message": "go"},
            {"performative": "inform", "payload": {"k": 1}},
            {"performative": "tell", "content": "done"},
            ["send", "tell", "genesis", "hi"],
        ]
        for i, (ad, raw) in enumerate(zip(adapters, raws)):
            env = ad.to_at_sm(raw, sender="agent-" + str(i), receiver="genesis")
            msg = dict(env)
            msg["message_id"] = "multi-" + str(i)
            msg["content_hash"] = cb.content_hash(msg["payload"])
            res = self.bus.send(msg)
            self.assertEqual(res["status"], "delivered", ad.language)
        self.assertEqual(len(self.received), 5)
        self.assertEqual(self.bus.describe()["registered_agents"], ["genesis"])


if __name__ == "__main__":
    unittest.main()
