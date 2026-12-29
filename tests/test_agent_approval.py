import sys, unittest
from dataclasses import FrozenInstanceError
from concurrent.futures import ThreadPoolExecutor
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

    def test_declared_capability_is_required_at_every_risk(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis", ["memory.read"])
        for risk in ("low", "medium", "high", "critical"):
            req = h.request("genesis", "draft_note", risk, "memory.write")
            tok = h.approve("owner1", req.request_id)
            self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "missing_capability")
            self.assertFalse(tok.used)
        self.assertTrue(h.verify_audit())

    def test_padded_or_noncanonical_action_cannot_evade_policy(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        for action in (" real_payment ", "REAL_PAYMENT", "disable_hard_invariants "):
            with self.subTest(action=action):
                with self.assertRaises(ValueError):
                    h.request("genesis", action, "low")

    def test_capability_revocation_before_token_use_blocks_execution(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis", ["memory.write"])
        req = h.request("genesis", "memory_edit", "high", "memory.write")
        tok = h.approve("owner1", req.request_id)
        h.revoke_capability("owner1", "genesis", "memory.write")
        self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "missing_capability")
        self.assertFalse(tok.used)

    def test_request_fields_cannot_be_mutated_after_approval(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        req = h.request("genesis", "draft_note", "high")
        tok = h.approve("owner1", req.request_id)
        with self.assertRaises(FrozenInstanceError):
            req.risk = "low"
        with self.assertRaises(FrozenInstanceError):
            req.action = "another_action"
        self.assertTrue(h.evaluate(req.request_id, tok.token_id)["allowed"])

    def test_token_receipt_cannot_reset_use_or_extend_scope(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        first = h.request("genesis", "review_fixture", "high")
        second = h.request("genesis", "review_fixture", "high")
        def edit(receipt, key, value):
            try:
                setattr(receipt, key, value)
            except FrozenInstanceError:
                pass
        with self.subTest("request scope"):
            tok = h.approve("owner1", first.request_id)
            edit(tok, "request_id", second.request_id)
            self.assertEqual(h.evaluate(second.request_id, tok.token_id)["reason"], "token_scope_mismatch")
        with self.subTest("replay"):
            tok = h.approve("owner1", first.request_id)
            self.assertTrue(h.evaluate(first.request_id, tok.token_id)["allowed"])
            edit(tok, "used", False)
            self.assertEqual(h.evaluate(first.request_id, tok.token_id)["reason"], "token_replayed")
        with self.subTest("expiry"):
            tok = h.approve("owner1", first.request_id, ttl=3)
            edit(h.tokens[tok.token_id], "expires_at", 1000)
            h.tick = 3
            self.assertEqual(h.evaluate(first.request_id, tok.token_id)["reason"], "token_expired")

    def test_public_policy_maps_cannot_replace_requests_or_grant_owner(self):
        from dataclasses import replace
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        req = h.request("genesis", "review_fixture", "high", "review.read")
        # Detached snapshots may be edited by callers without changing policy,
        # or rejected as immutable.
        for edit in (
            lambda: h.owner_ids.add("other"),
            lambda: h.requests.__setitem__(req.request_id, replace(req, risk="low", capability=None)),
            lambda: h.agents["genesis"].capabilities.add("review.read"),
        ):
            try:
                edit()
            except (AttributeError, TypeError):
                pass
        with self.assertRaises(PermissionError):
            h.approve("other", req.request_id)
        self.assertEqual(h.evaluate(req.request_id)["reason"], "missing_capability")
        tok = h.approve("owner1", req.request_id)
        self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "missing_capability")
        with self.assertRaises(PermissionError):
            h.grant_capability("genesis", "genesis", "review.read")
        h.grant_capability("owner1", "genesis", "review.read")
        with self.assertRaises(PermissionError):
            h.revoke_capability("genesis", "genesis", "review.read")
        self.assertTrue(h.evaluate(req.request_id, tok.token_id)["allowed"])
        self.assertTrue(h.verify_audit())

    def test_clock_and_ttl_require_monotonic_nonboolean_integers(self):
        for clock in (-1, True, 0.5, "1"):
            with self.subTest(clock=clock), self.assertRaises(ValueError):
                AgentApprovalHook({"owner1"}, clock=clock)
        h = AgentApprovalHook({"owner1"}, clock=5)
        h.register_agent("genesis")
        req = h.request("genesis", "review_fixture", "high")
        for ttl in (True, 1.5, float("inf"), float("nan"), "3"):
            with self.subTest(ttl=ttl), self.assertRaises(ValueError):
                h.approve("owner1", req.request_id, ttl=ttl)
        tok = h.approve("owner1", req.request_id, ttl=3)
        h.tick = 8
        self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "token_expired")
        with self.assertRaises(ValueError):
            h.tick = 6
        self.assertEqual(h.evaluate(req.request_id, tok.token_id)["reason"], "token_expired")

    def test_one_token_concurrent_calls_allow_at_most_once(self):
        h = AgentApprovalHook({"owner1"})
        h.register_agent("genesis")
        req = h.request("genesis", "review_fixture", "high")
        tok = h.approve("owner1", req.request_id)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: h.evaluate(req.request_id, tok.token_id), range(40)))
        self.assertEqual(sum(r["allowed"] for r in results), 1)
        self.assertTrue(h.verify_audit())
        self.assertTrue(h.tokens[tok.token_id].used)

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
