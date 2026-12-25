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
