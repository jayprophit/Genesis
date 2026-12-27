import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.agent_approval import AgentApprovalHook


class AgentApprovalTests(unittest.TestCase):
    def test_low_medium_capability(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis", ["memory.read"])
        low = h.request("genesis", "draft_note", "low")
        self.assertTrue(h.evaluate(low.request_id)["allowed"])
        med_ok = h.request("genesis", "memory_edit", "medium", "memory.read")
        self.assertTrue(h.evaluate(med_ok.request_id)["allowed"])
        med_no = h.request("genesis", "memory_edit", "medium", "memory.write")
        self.assertEqual(h.evaluate(med_no.request_id)["reason"], "missing_capability")

    def test_high_risk_requires_owner_token_and_one_time(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        req = h.request("genesis", "real_payment", "low")  # cannot downgrade
        self.assertEqual(req.risk, "high")
        self.assertEqual(h.evaluate(req.request_id)["reason"], "owner_token_required")
        tok = h.approve("owner1", req.request_id)
        self.assertTrue(h.evaluate(req.request_id, tok.token_id)["allowed"])
        self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "token_replayed")

    def test_non_owner_scope_and_expiry(self):
        h = AgentApprovalHook({"owner1"}, clock=5)
        h.register_agent("genesis")
        req = h.request("genesis", "custody", "high")
        with self.assertRaises(PermissionError):
            h.approve("genesis", req.request_id)
        tok = h.approve("owner1", req.request_id, ttl=3)
        other = h.request("genesis", "custody", "high")
        self.assertEqual(h.evaluate(other.request_id, tok.token_id)["reason"], "token_scope_mismatch")
        h.tick = 8
        self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "token_expired")

    def test_hard_invariants_never_allowed(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis", ["admin"])
        req = h.request("genesis", "disable_hard_invariants", "low")
        tok = h.approve("owner1", req.request_id)
        self.assertEqual(h.evaluate(req.request_id, tok.token_id), {"allowed": False, "reason": "hard_invariant"})

    def test_audit_chain_detects_tamper(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        r = h.request("genesis", "draft", "low")
        h.evaluate(r.request_id)
        self.assertTrue(h.verify_audit())
        h.audit[1]["event"] = "tampered"
        self.assertFalse(h.verify_audit())


if __name__ == "__main__":
    unittest.main()
