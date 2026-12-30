"""Trusted-local worker lifecycle fixtures; no external execution or acceptance."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from genesis_model.native_hive import (
    HiveError, NativeHiveMind, RoleRegistry, Role, Specialist, Task, TaskBoard,
    Fact, SharedBlackboard, IdempotentActivityLog, WorktreeLeases,
    ModelOption, HardwareProfile, select_model_stack,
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


class NativeConsensusIntegrityTests(unittest.TestCase):
    def test_invalid_weights_and_evidence_leave_history_unchanged(self):
        hive=NativeHiveMind()
        for bad in (True,-1,"2",float("nan"),float("inf"),10**1000):
            with self.assertRaises(HiveError):
                hive.consensus({"a":{"votes":1},"b":{"votes":bad}})
            self.assertEqual(hive.minority_opinions,[])
        for proposal in ({"a":{}},{"a":{"votes":1,"evidence":object()}},{"a":{"votes":1,"extra":True}}):
            with self.assertRaises(HiveError):
                hive.consensus(proposal)
            self.assertEqual(hive.minority_opinions,[])

    def test_majority_is_claimed_aggregate_only_and_dissent_is_detached(self):
        hive=NativeHiveMind()
        source={"a":{"votes":2,"evidence":{"claim":"unverified"}},
                "b":{"votes":1,"evidence":{"nested":[1]}}}
        result=hive.consensus(source)
        self.assertEqual(result["decision"],"a")
        self.assertFalse(result["truth_verified"])
        self.assertFalse(result["independent_acceptance"])
        self.assertEqual(result["trust_basis"],"caller_declared_aggregate_weights")
        source["b"]["evidence"]["nested"].append(2)
        result["minority"][0]["evidence"]["nested"].append(3)
        hive.minority_opinions[0]["evidence"]["nested"].append(4)
        self.assertEqual(hive.minority_opinions[0]["evidence"],{"nested":[1]})

    def test_tie_and_no_support_preserve_every_proposal_deterministically(self):
        for weights,status in (([1,1],"unresolved_disagreement"),([0,0],"no_support")):
            hive=NativeHiveMind()
            result=hive.consensus({"b":{"votes":weights[0]},"a":{"votes":weights[1]}})
            self.assertIsNone(result["decision"])
            self.assertEqual(result["status"],status)
            self.assertEqual([x["proposal"] for x in result["minority"]],["a","b"])
            self.assertEqual(hive.minority_opinions,result["minority"])


class ModelSelectionIntegrityTests(unittest.TestCase):
    def test_local_option_precedes_remote_even_without_tools(self):
        profile=HardwareProfile(4)
        local=ModelOption("local","offline",2,True,False)
        remote=ModelOption("remote","fixture",1,False,True)
        answer=select_model_stack(profile,[remote,local],True)
        self.assertEqual(answer["selected"],"local")
        self.assertEqual(answer["fallbacks"],["remote"])
        self.assertTrue(answer["degraded"])
        self.assertTrue(answer["local"])
        self.assertFalse(answer["inference_executed"])
        self.assertFalse(answer["external_execution_authorized"])
        self.assertFalse(answer["provider_availability_verified"])

    def test_explicit_cloud_fallback_only_when_no_local_fits(self):
        models=[ModelOption("oversize","offline",8),ModelOption("remote","fixture",0,False,True)]
        no=select_model_stack(HardwareProfile(4),models)
        self.assertFalse(no["ok"])
        yes=select_model_stack(HardwareProfile(4),models,True)
        self.assertEqual(yes["selected"],"remote")
        self.assertFalse(yes["local"])
        self.assertFalse(yes["external_execution_authorized"])
        for flag in ("false",1,None,[],{}):
            with self.assertRaises(HiveError):
                select_model_stack(HardwareProfile(4),models,flag)

    def test_invalid_metadata_rejected_before_ranking(self):
        profile=HardwareProfile(4)
        good=ModelOption("local","offline",2)
        for ram in (-1,0,True,float("nan"),float("inf"),10**1000):
            with self.assertRaises(HiveError):
                select_model_stack(profile,[ModelOption("bad","offline",ram)])
        for bad in (ModelOption("bad","offline",2,"false"),ModelOption("bad","offline",2,True,1),
                    ModelOption("bad","",2), ModelOption("local","other",1)):
            with self.assertRaises(HiveError):
                select_model_stack(profile,[good,bad])
        for bad in (HardwareProfile(True),HardwareProfile(4,0),HardwareProfile(4,2,-1),HardwareProfile(4,2,1,"false")):
            with self.assertRaises(HiveError):
                select_model_stack(bad,[good])

    def test_deterministic_local_ranking_and_policy_filtered_fallbacks(self):
        models=[ModelOption("c","offline",1),ModelOption("b","offline",2,True,True),
                ModelOption("a","offline",2,True,True),ModelOption("remote","fixture",0,False,True)]
        result=select_model_stack(HardwareProfile(4),models)
        self.assertEqual(result["selected"],"a")
        self.assertEqual(result["fallbacks"],["b","c"])
        self.assertEqual(result,select_model_stack(HardwareProfile(4),list(reversed(models))))


class WorktreeLeaseIntegrityTests(unittest.TestCase):
    def test_same_agent_cannot_replace_or_release_newer_grant(self):
        board=WorktreeLeases()
        first=board.acquire("workspace/cycle","worker","lease-1")
        self.assertEqual(board.acquire("workspace/cycle","worker","lease-1"),first)
        with self.assertRaises(HiveError):
            board.acquire("workspace/cycle","worker","lease-2")
        view=board.leases
        view["workspace/cycle"]["agent"]="other"
        first["lease_id"]="forged"
        self.assertEqual(board.leases["workspace/cycle"]["lease_id"],"lease-1")
        board.release("workspace/cycle","worker","lease-1")
        current=board.acquire("workspace/cycle","worker","lease-2")
        with self.assertRaises(HiveError):
            board.release("workspace/cycle","worker","lease-1")
        with self.assertRaises(HiveError):
            board.acquire("workspace/other","worker","lease-1")
        self.assertEqual(board.leases["workspace/cycle"],current)
        board.release("workspace/cycle","worker","lease-2")
        self.assertEqual(board.leases,{})

    def test_expired_grant_remains_conflict_and_retry_does_not_extend_deadline(self):
        now=[100.0]
        board=WorktreeLeases(clock=lambda:now[0])
        first=board.acquire("work/tree","worker","lease-1",ttl=2)
        now[0]=101.0
        self.assertEqual(board.acquire("work/tree","worker","lease-1",ttl=2),first)
        now[0]=102.0
        self.assertTrue(board.leases["work/tree"]["expired"])
        for args in (("work/tree","worker","lease-1",2),("work/tree","other","lease-2",2),
                     ("work","other","lease-3",2),("work/tree/child","other","lease-4",2)):
            with self.assertRaises(HiveError):
                board.acquire(*args)
        board.release("work/tree","worker","lease-1")
        self.assertFalse(board.acquire("work/tree","other","lease-2",ttl=2)["expired"])

    def test_concurrent_overlapping_grants_and_invalid_path_aliases(self):
        board=WorktreeLeases()
        def take(i):
            try:
                return board.acquire("workspace/tree","worker-%d"%i,"lease-%d"%i)
            except HiveError:
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(take,range(16)))
        self.assertEqual(len([x for x in results if x is not None]),1)
        for bad in ("/workspace/tree","workspace//tree","workspace/./tree","workspace/x/../tree",
                    "workspace\\tree","workspace/tree/",""):
            with self.assertRaises(HiveError):
                board.acquire(bad,"worker","invalid")
        for ttl in (True,0,-1,1.5,86401):
            with self.assertRaises(HiveError):
                board.acquire("workspace/other","worker","invalid",ttl=ttl)
        self.assertEqual(len(board.leases),1)
        self.assertIsNotNone(board.acquire("workspace/tree-neighbor","worker","neighbor"))

    def test_runtime_releases_exact_grant_on_actual_cycle_review_failure(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                with patch.object(rt.smart_mesh,"release",wraps=rt.smart_mesh.release) as release:
                    with patch.object(rt.hive,"independent_review",side_effect=OSError("fixture review unavailable")):
                        with self.assertRaises(OSError):
                            rt.run_cycle("benign coordination fixture")
                    release.assert_called_once_with("workspace/cycle","engineer-1","lease-1")
                self.assertEqual(rt.smart_mesh.leases,{})
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status,"interrupted")
                rt.abandon_recovery_task("cycle-1","explicit fixture no replay",owner="owner")
                outcome=rt.run_cycle("benign new coordination fixture")
                self.assertEqual(outcome["lease"]["lease_id"],"lease-2")
                self.assertFalse(outcome["lease"]["expired"])
                self.assertEqual(rt.smart_mesh.leases,{})
            finally:
                rt.close()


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
                self.assertEqual(outcome.status, "interrupted")
                self.assertTrue(outcome.result["reconcile_required"])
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
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status, "interrupted")
                self.assertEqual(rt.smart_mesh.leases, {})
                with self.assertRaisesRegex(ValueError, "reconciliation required"):
                    rt.run_cycle("must not run without reconciliation")
                rt.abandon_recovery_task("cycle-1", "explicit fixture no replay", owner="owner")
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


class NativeEvidenceIntegrityTests(unittest.TestCase):
    def test_blackboard_provenance_and_fact_snapshots_detached(self):
        board=SharedBlackboard()
        first=Fact("key",{"nested":[1]},"source","worker","task","revision")
        board.publish(first)
        first.value["nested"].append(2)
        board.current("key")[0].value["nested"].append(3)
        board.facts[0].source="changed"
        self.assertEqual(board.current("key")[0].value,{"nested":[1]})
        self.assertEqual(board.current("key")[0].source,"source")
        with self.assertRaises(HiveError):
            board.publish(Fact("key",{"nested":[9]},"source","worker","task","revision"))
        self.assertEqual(len(board.facts),1)

    def test_blackboard_typed_disagreement_and_duplicate_provenance(self):
        board=SharedBlackboard()
        first=Fact("key",True,"first","worker","task","v1")
        board.publish(first)
        self.assertFalse(board.publish(first)["stored"])
        outcome=board.publish(Fact("key",1,"second","critic","task","v2"))
        self.assertEqual(len(board.facts),2)
        disagreement=outcome["contradictions"][0]
        self.assertFalse(disagreement["truth_verified"])
        self.assertEqual(disagreement["sources"],["first","second"])
        self.assertEqual(disagreement["revisions"],["v1","v2"])
        disagreement["sources"].append("mutated")
        self.assertEqual(board.contradictions[0]["sources"],["first","second"])

    def test_blackboard_refuses_invalid_provenance_and_metadata(self):
        board=SharedBlackboard()
        for fact in (Fact("","value","s","a","t","r"), Fact("k","value","s","","t","r"),
                     Fact("k",{"x":float("nan")},"s","a","t","r"),
                     Fact("k",1,"s","a","t","r",True)):
            with self.subTest(fact=fact),self.assertRaises(HiveError):
                board.publish(fact)
        self.assertEqual(board.facts,[])

    def test_checkpoint_refuses_stale_fact_history_and_runtime_fact_is_detached(self):
        hive=hive_fixture()
        cp=hive.checkpoint("empty fixture", {})
        hive.blackboard.publish(Fact("key",1,"source","worker","task","v1"))
        with self.assertRaises(HiveError):
            hive.resume(cp["id"])
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                outcome=rt.run_cycle("benign evidence fixture")
                recorded=rt.hive.blackboard.current("last_goal")[0]
                self.assertEqual(recorded.task_id,outcome["task_id"])
                self.assertEqual(recorded.revision,rt.identity.current.hash)
                recorded.source="changed"
                self.assertEqual(rt.hive.blackboard.current("last_goal")[0].source,"runtime")
            finally:
                rt.close()

    def test_activity_identity_and_terminal_outcome_are_not_rewriteable(self):
        log=IdempotentActivityLog()
        rec,created=log.start("req","worker","fixture")
        self.assertTrue(created)
        rec.actor="mutated"
        with self.assertRaises(HiveError):
            log.start("req","other","fixture")
        with self.assertRaises(HiveError):
            log.start("req","worker","other")
        with self.assertRaises(HiveError):
            log.finish("req","completed",{},actor="other")
        with self.assertRaises(HiveError):
            log.finish("req","running",{},actor="worker")
        result={"nested":[1]}
        receipt=log.finish("req","failed",result,actor="worker")
        result["nested"].append(2)
        receipt.result["nested"].append(3)
        self.assertEqual(log.records["req"].result,{"nested":[1]})
        with self.assertRaises(HiveError):
            log.finish("req","completed",{},actor="worker")
        self.assertEqual(log.finish("req","failed",{"nested":[1]},actor="worker").status,"failed")
        self.assertFalse(log.start("req","worker","fixture")[1])


if __name__ == "__main__":
    unittest.main()
