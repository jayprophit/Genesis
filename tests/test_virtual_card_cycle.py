"""Bounded digital-card analogues for GEN-REQ-0046-01/-02/-03/-06."""
import unittest
from dataclasses import FrozenInstanceError, replace

from genesis_model.agent_approval import AgentApprovalHook
from genesis_model.virtual_card_cycle import (CAPABILITY, EVENT_ORDER, VirtualCardCycle,
                                               compare_card_feedback)


def fixture(*, selected=(), max_ticks=20, granted=True):
    hook = AgentApprovalHook({"owner"})
    hook.register_agent("agent", [CAPABILITY] if granted else [])
    return hook, VirtualCardCycle(hook, "agent", "card-panel", selected, max_ticks=max_ticks)


class VirtualCardCycleTests(unittest.TestCase):
    def test_twelve_ordered_recurrent_ticks_and_replay(self):
        sequence = [("toggle_red", None), ("toggle_blue", "green"),
                    ("noop", "red"), ("toggle_green", None)] * 3
        hook, left = fixture()
        _, right = fixture()
        for i, (action, external) in enumerate(sequence, 1):
            record = left.step(action, external_card=external)
            self.assertEqual(record.event_order, EVENT_ORDER)
            self.assertEqual(record.observation.step_id, i)
            for entry in (record.command_copy, record.prediction, record.observation_after, record.feedback):
                self.assertEqual((entry.step_id, entry.body_id), (i, "card-panel"))
            if i > 1:
                self.assertEqual(record.observation.selected, left.history[-2].observation_after.selected)
            self.assertEqual(record, right.step(action, external_card=external))
            self.assertEqual(hook.requests[record.command_copy.approval_request_id].capability, CAPABILITY)
        self.assertEqual(left.history, right.history)
        self.assertTrue(hook.verify_audit())

    def test_command_copy_frozen_and_distinct_from_observation(self):
        _, cycle = fixture()
        first = cycle.step("toggle_blue", external_card="blue")
        self.assertEqual(first.command_copy.action, "toggle_blue")
        self.assertEqual(first.applied_selected, ("blue",))
        self.assertEqual(first.observation_after.selected, ())
        self.assertEqual(first.external_card, "blue")
        with self.assertRaises(FrozenInstanceError):
            first.command_copy.action = "noop"
        cycle.step("toggle_red")
        self.assertEqual(first.observation_after.selected, ())
        self.assertEqual(first.command_copy.step_id, 1)

    def test_prediction_and_external_effect_separate(self):
        _, cycle = fixture()
        first = cycle.step("toggle_red", external_card="blue")
        self.assertEqual(first.prediction.origin, "predicted_self_generated")
        self.assertEqual(first.prediction.predicted_selected, ("red",))
        self.assertEqual(first.observation_after.selected, ("blue", "red"))
        self.assertEqual(first.feedback.signed_count_error, 1)
        second = cycle.step("noop", external_card="red")
        self.assertEqual(second.feedback.signed_count_error, -1)
        self.assertEqual(second.feedback.units, "selected_cards")
        third = cycle.step("noop")
        self.assertEqual(third.feedback.signed_count_error, 0)

    def test_reject_missing_stale_wrong_body_or_wrong_phase_feedback(self):
        _, cycle = fixture()
        record = cycle.step("toggle_blue")
        p, o = record.prediction, record.observation_after
        for bad in (None, replace(o, step_id=2), replace(o, body_id="other"),
                    replace(o, phase="before"), replace(o, source="untrusted"),
                    replace(o, selected=("blue", "blue"))):
            with self.subTest(observation=bad):
                with self.assertRaises(ValueError):
                    compare_card_feedback(p, bad)
        with self.assertRaises(ValueError):
            compare_card_feedback(replace(p, origin="observed"), o)

    def test_missing_revoked_permission_and_unrecognized_actions_no_state_change(self):
        hook, cycle = fixture(granted=False)
        with self.assertRaises(PermissionError):
            cycle.step("toggle_blue")
        self.assertEqual(cycle.history, ())
        self.assertEqual(cycle.selected, ())
        hook.grant_capability("owner", "agent", CAPABILITY)
        cycle.step("toggle_blue")
        hook.revoke_capability("owner", "agent", CAPABILITY)
        with self.assertRaises(PermissionError):
            cycle.step("toggle_red")
        for action in ("robotics_actuation", "external_request", None):
            with self.assertRaises(ValueError):
                cycle.step(action)
        self.assertEqual(len(cycle.history), 1)
        self.assertEqual(cycle.selected, ("blue",))

    def test_bound_and_invalid_fixture_inputs(self):
        _, cycle = fixture(max_ticks=1)
        with self.assertRaises(ValueError):
            cycle.step("noop", external_card="unknown")
        self.assertEqual(cycle.history, ())
        cycle.step("noop")
        with self.assertRaises(ValueError):
            cycle.step("noop")
        for opts in ({"max_ticks": 0}, {"max_ticks": 257}, {"max_ticks": True},
                     {"selected": ("blue", "blue")}, {"selected": ("unknown",)}):
            with self.assertRaises(ValueError):
                fixture(**opts)


if __name__ == "__main__":
    unittest.main()
