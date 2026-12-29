"""Trusted-local worker lifecycle fixtures; no external execution or acceptance."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from genesis_model.native_hive import (
    HiveError, NativeHiveMind, RoleRegistry, Role, Specialist, Task, TaskBoard,
)
from genesis_model.runtime import GenesisRuntime


def hive_fixture():
    roles = RoleRegistry()
    roles.register(Role("engineering", {"engineering"}, "engineer"))
    roles.register(Role("review", {"review"}, "critic"))
    hive = NativeHiveMind(roles)
    hive.register_specialist(Specialist("worker", "engineering", "local", {"engineering"}, {"workspace"}))
    hive.register_specialist(Specialist("critic", "review", "local", {"review"}, {"review"}))
    return hive


class NativeTaskIntegrityTests(unittest.TestCase):
    def test_terminal_transition_needs_claim_and_dependencies(self):
        board = TaskBoard()
        board.add(Task("a", "first", "engineering"))
        board.add(Task("b", "second", "engineering", ["a"]))
        with self.assertRaises(HiveError):
            board.complete("a", {"premature": True})
        with self.assertRaises(HiveError):
            board.fail("a", "premature")
        with self.assertRaises(HiveError):
            board.claim("b", "worker")
        with self.assertRaises(HiveError):
            board.add(Task("c", "injected state", "engineering", status="completed"))
        board.claim("a", "worker")
        board.complete("a", {"result": 1}, agent="worker")
        self.assertEqual([row.task_id for row in board.ready()], ["b"])
        self.assertEqual(board.claim("b", "worker").status, "running")

    def test_only_claimant_can_finish_and_terminal_result_is_immutable(self):
        board = TaskBoard()
        board.add(Task("a", "first", "engineering"))
        board.claim("a", "worker")
        with self.assertRaises(HiveError):
            board.complete("a", {"result": 0}, agent="other")
        with self.assertRaises(HiveError):
            board.fail("a", "wrong actor", agent="other")
        result = {"nested": [1]}
        receipt = board.complete("a", result, agent="worker")
        result["nested"].append(2)
        receipt.result["nested"].append(3)
        self.assertEqual(board.tasks["a"].result, {"nested": [1]})
        self.assertEqual(board.complete("a", {"nested": [1]}, agent="worker").status, "completed")
        with self.assertRaises(HiveError):
            board.complete("a", {"replacement": True}, agent="worker")
        with self.assertRaises(HiveError):
            board.fail("a", "late", agent="worker")

    def test_task_input_and_observation_snapshots_cannot_change_board(self):
        board = TaskBoard()
        supplied = Task("a", "first", "engineering")
        returned = board.add(supplied)
        supplied.status = "completed"
        returned.capability = "other"
        board.ready()[0].status = "failed"
        board.tasks["a"].dependencies.append("missing")
        authoritative = board.tasks["a"]
        self.assertEqual((authoritative.status, authoritative.capability, authoritative.dependencies),
                         ("pending", "engineering", []))

    def test_native_claim_checks_registered_specialist_capability_and_review_role(self):
        hive = hive_fixture()
        hive.tasks.add(Task("a", "first", "engineering"))
        for agent in ("unknown", "critic"):
            with self.subTest(agent=agent), self.assertRaises(HiveError):
                hive.tasks.claim("a", agent)
        self.assertEqual(hive.tasks.claim("a", "worker").assigned_to, "worker")
        for pair in (("unknown", "critic"), ("critic", "worker"), ("worker", "worker")):
            with self.subTest(pair=pair), self.assertRaises(HiveError):
                hive.independent_review(*pair, {"fixture": True})
        review = hive.independent_review("worker", "critic", {"fixture": True})
        self.assertTrue(review["independent"])
        self.assertEqual(review["review_status"], "assigned_not_performed")
        self.assertFalse(review["independent_acceptance"])

    def test_native_task_division_preserves_eligible_dependency_outputs(self):
        hive = hive_fixture()
        hive.tasks.add(Task("build", "local fixture", "engineering"))
        hive.tasks.add(Task("review", "dependent fixture", "review", ["build"]))
        with self.assertRaises(HiveError):
            hive.tasks.claim("review", "critic")
        hive.tasks.claim("build", "worker")
        for malformed in ({"value": float("nan")}, {1: "ambiguous"}, {"x": (1, 2)}):
            with self.subTest(malformed=malformed), self.assertRaises(HiveError):
                hive.tasks.complete("build", malformed, agent="worker")
        self.assertEqual(hive.tasks.tasks["build"].status, "running")
        first = hive.tasks.complete("build", {"value": 42}, agent="worker")
        hive.tasks.claim("review", "critic")
        second = hive.tasks.complete("review", {"input": first.result, "reviewed": True}, agent="critic")
        self.assertEqual(second.result["input"], hive.tasks.tasks["build"].result)
        self.assertEqual({hive.tasks.tasks[t].assigned_to for t in ("build", "review")}, {"worker", "critic"})

    def test_concurrent_claims_allow_one_running_task(self):
        board = TaskBoard()
        board.add(Task("a", "first", "engineering"))
        def claim(i):
            try:
                return board.claim("a", "worker-%d" % i).assigned_to
            except HiveError:
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            winners = [agent for agent in pool.map(claim, range(30)) if agent]
        self.assertEqual(len(winners), 1)
        self.assertEqual(board.tasks["a"].assigned_to, winners[0])

    def test_role_and_specialist_snapshots_do_not_grant_review_or_work(self):
        roles = RoleRegistry()
        role = Role("engineering", {"engineering"}, "engineer")
        roles.register(role)
        role.capabilities.add("review")
        roles.roles["engineering"].kind = "critic"
        self.assertEqual(roles.roles["engineering"].capabilities, {"engineering"})
        self.assertEqual(roles.roles["engineering"].kind, "engineer")
        hive = NativeHiveMind(roles)
        with self.assertRaises(HiveError):
            hive.register_specialist(Specialist("bad", "engineering", "local", {"review"}, {"review"}))
        original = Specialist("worker", "engineering", "local", {"engineering"}, {"workspace"})
        hive.register_specialist(original)
        original.capabilities.add("review")
        hive.specialists["worker"].permissions.add("review")
        self.assertEqual(hive.specialists["worker"].capabilities, {"engineering"})
        self.assertEqual(hive.specialists["worker"].permissions, {"workspace"})

    def test_checkpoint_snapshot_does_not_rewind_newer_task_and_result(self):
        hive = hive_fixture()
        hive.tasks.add(Task("a", "first", "engineering"))
        cp = hive.checkpoint("fixture", {"nested": [1]})
        cp["state"]["nested"].append(2)
        cp["tasks"]["a"]["status"] = "completed"
        restored = hive.resume(cp["id"])
        self.assertEqual(restored["state"], {"nested": [1]})
        self.assertEqual(hive.tasks.tasks["a"].status, "pending")
        hive.tasks.claim("a", "worker")
        hive.tasks.complete("a", {"value": 1}, agent="worker")
        with self.assertRaises(HiveError):
            hive.resume(cp["id"])
        self.assertEqual(hive.tasks.tasks["a"].status, "completed")
        self.assertEqual(hive.tasks.tasks["a"].result, {"value": 1})

    def test_runtime_failed_cycle_not_marked_completed_before_ingest(self):
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            try:
                with patch.object(rt, "ingest", side_effect=RuntimeError("synthetic ingestion failure")):
                    with self.assertRaises(RuntimeError):
                        rt.run_cycle("benign fixture")
                outcome = rt.hive.tasks.tasks["cycle-1"]
                self.assertEqual(outcome.status, "failed")
                self.assertEqual(outcome.assigned_to, "engineer-1")
                self.assertNotIn("goal", outcome.result)
            finally:
                rt.close()

    def test_runtime_save_failure_does_not_claim_completion_and_lease_released(self):
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            try:
                with patch.object(rt, "_save", side_effect=RuntimeError("synthetic save failure")):
                    with self.assertRaises(RuntimeError):
                        rt.run_cycle("benign save fixture")
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status, "failed")
                self.assertEqual(rt.smart_mesh.leases, {})
                completed = rt.run_cycle("benign completion fixture")
                self.assertEqual(completed["task_status"], "completed")
                self.assertEqual(rt.hive.tasks.tasks["cycle-2"].status, "completed")
                self.assertFalse(completed["review"]["independent_acceptance"])
            finally:
                rt.close()

    def test_closed_runtime_cannot_start_optional_agent(self):
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            rt.close()
            with self.assertRaisesRegex(ValueError, "writer claim lost or already closed"):
                rt.run_agent("local fixture", ["hello"])


if __name__ == "__main__":
    unittest.main()
