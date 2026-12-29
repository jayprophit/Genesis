"""Local explicit recovery disposition, not authenticated approval or replay."""
import json
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from genesis_model.native_hive import HiveError, Task
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError


class RuntimeRecoveryAbandonTests(unittest.TestCase):
    def test_unresolved_interrupted_cycle_blocks_new_cycle_before_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.hive.tasks.add(Task("cycle-1","fixture prior attempt","engineering"))
            rt.hive.tasks.claim("cycle-1","engineer-1")
            rt.identity.update({"cycles":1},"fixture attempted cycle")
            rt.close()
            reopened=GenesisRuntime(td)
            try:
                self.assertEqual(reopened.hive.tasks.tasks["cycle-1"].status,"interrupted")
                head=reopened.identity.current.hash
                before=reopened.memory.stats()
                with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                    reopened.run_cycle("fixture must not run")
                self.assertEqual(reopened.identity.current.hash,head)
                self.assertEqual(reopened.memory.stats(),before)
                self.assertEqual(set(reopened.hive.tasks.tasks),{"cycle-1"})
            finally:
                reopened.close()

    def test_explicit_owner_abandon_preserves_interrupted_outcome_and_unblocks_new_id(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td,owner="fixture-owner")
            rt.hive.tasks.add(Task("cycle-1","fixture prior attempt","engineering"))
            rt.hive.tasks.claim("cycle-1","engineer-1")
            rt.hive.tasks.add(Task("dependent","fixture blocked","engineering",["cycle-1"]))
            rt.close()
            reopened=GenesisRuntime(td)
            try:
                with self.assertRaises(PermissionError):
                    reopened.abandon_recovery_task("cycle-1","fixture no replay",owner="other")
                self.assertEqual(reopened.hive.tasks.tasks["cycle-1"].status,"interrupted")
                prior=reopened.hive.tasks.tasks["cycle-1"].result
                outcome=reopened.abandon_recovery_task("cycle-1","fixture no replay",owner="fixture-owner")
                self.assertEqual(outcome["status"],"abandoned")
                self.assertFalse(outcome["result"]["outcome_verified"])
                self.assertEqual(outcome["result"]["prior_result"],prior)
                self.assertEqual(outcome["assigned_to"],"engineer-1")
                self.assertEqual(reopened.identity.current.state["cycles"],0)
                self.assertEqual(reopened.hive.tasks.ready(),[])
                with self.assertRaises(HiveError):
                    reopened.hive.tasks.complete("cycle-1",{},agent="engineer-1")
                with self.assertRaises(HiveError):
                    reopened.abandon_recovery_task("cycle-1","changed reason",owner="fixture-owner")
                cycle=reopened.run_cycle("benign new attempt")
                self.assertEqual(cycle["task_id"],"cycle-2")
                self.assertEqual(cycle["cycle"],2)
                self.assertEqual(reopened.hive.tasks.tasks["cycle-1"].status,"abandoned")
            finally:
                reopened.close()
            final=GenesisRuntime(td)
            try:
                self.assertEqual(final.hive.tasks.tasks["cycle-1"].status,"abandoned")
                self.assertEqual(final.hive.tasks.tasks["cycle-2"].status,"completed")
                self.assertEqual(final.snapshot()["tasks"]["counts"]["abandoned"],1)
            finally:
                final.close()

    def test_pending_runtime_cycle_can_be_abandoned_only_explicitly(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.hive.tasks.add(Task("cycle-1","fixture pending attempt","engineering"))
            head=rt.identity.current.hash
            with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                rt.run_cycle("must not overwrite pending")
            with self.assertRaises(HiveError):
                rt.abandon_recovery_task("cycle-1","",owner="owner")
            self.assertEqual(rt.identity.current.hash,head)
            result=rt.abandon_recovery_task("cycle-1","cancel before claim",owner="owner")
            self.assertEqual(result["status"],"abandoned")
            self.assertIsNone(result["assigned_to"])
            self.assertEqual(result["result"]["prior_status"],"pending")
            self.assertIsNone(result["result"]["prior_result"])
            rt.close()
            reopened=GenesisRuntime(td)
            try:
                self.assertEqual(reopened.hive.tasks.tasks["cycle-1"].status,"abandoned")
                self.assertEqual(reopened.run_cycle("fixture new attempt")["task_id"],"cycle-2")
            finally:
                reopened.close()

    def test_actual_cycle_exception_after_ingest_retains_uncertainty_until_explicit_abandon(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td, owner="fixture-owner")
            with patch.object(rt, "reflect", side_effect=OSError("fixture failure after ingest")):
                with self.assertRaises(OSError):
                    rt.run_cycle("benign partial-effect fixture")
            pending=rt.hive.tasks.tasks["cycle-1"]
            self.assertEqual(pending.status,"interrupted")
            self.assertEqual(pending.result,{"error":"runtime cycle interrupted: OSError",
                                             "reconcile_required":True})
            self.assertEqual(rt.identity.current.state["cycles"],1)
            self.assertEqual(rt.memory.stats(),{"L0":1})
            before=rt.identity.current.hash
            with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                rt.run_cycle("must not run")
            self.assertEqual(rt.identity.current.hash,before)
            self.assertEqual(rt.memory.stats(),{"L0":1})
            rt.close()
            files={p.name:p.read_bytes() for p in Path(td).iterdir() if p.is_file()}
            command=[sys.executable,"-m","genesis_model.runtime","--root",td]
            report=subprocess.run(command+["--inspect-recovery"],capture_output=True,text=True,timeout=20)
            self.assertEqual(report.returncode,0,report.stderr)
            data=json.loads(report.stdout)
            self.assertEqual(data["reconcile_required"],["cycle-1"])
            self.assertEqual(data["tasks"][0]["current_evidence"],"uncertain_partial_effects")
            self.assertFalse(data["tasks"][0]["outcome_verified"])
            self.assertEqual(files,{p.name:p.read_bytes() for p in Path(td).iterdir() if p.is_file()})
            rt=GenesisRuntime(td)
            self.assertEqual(rt.hive.tasks.tasks["cycle-1"].result,pending.result)
            with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                rt.run_cycle("must not run after restart")
            rt.close()
            result=subprocess.run(command+["--abandon-recovery","cycle-1","--owner","fixture-owner",
                                           "--reason","explicit local no replay"],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)["result"]["prior_result"],pending.result)
            rt=GenesisRuntime(td)
            try:
                self.assertEqual(rt.run_cycle("new benign fixture")["task_id"],"cycle-2")
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status,"abandoned")
            finally:
                rt.close()

    def test_interruption_requires_claimant_and_cannot_be_rewritten(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                rt.hive.tasks.add(Task("fixture","fixture","engineering"))
                rt.hive.tasks.claim("fixture","engineer-1")
                with self.assertRaises(HiveError):
                    rt.hive.tasks.interrupt("fixture","fixture uncertainty",agent="critic-1")
                first=rt.hive.tasks.interrupt("fixture","fixture uncertainty",agent="engineer-1")
                self.assertEqual(rt.hive.tasks.interrupt("fixture","fixture uncertainty",agent="engineer-1"),first)
                with self.assertRaises(HiveError):
                    rt.hive.tasks.interrupt("fixture","different reason",agent="engineer-1")
                with self.assertRaises(HiveError):
                    rt.hive.tasks.fail("fixture","known failure",agent="engineer-1")
                with self.assertRaises(HiveError):
                    rt.hive.tasks.complete("fixture",{},agent="engineer-1")
            finally:
                rt.close()

    def test_failed_known_attempt_id_is_not_reused_after_counter_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                rt.hive.tasks.add(Task("cycle-1","fixture failed before identity update","engineering"))
                rt.hive.tasks.claim("cycle-1","engineer-1")
                rt.hive.tasks.fail("cycle-1","fixture failure",agent="engineer-1")
                self.assertEqual(rt.identity.current.state["cycles"],0)
                result=rt.run_cycle("new fixture")
                self.assertEqual(result["task_id"],"cycle-2")
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status,"failed")
            finally:
                rt.close()

    def test_abandon_persistence_failure_never_releases_unresolved_state(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.hive.tasks.add(Task("cycle-1","fixture pending","engineering"))
            rt.close()
            rt=GenesisRuntime(td)
            try:
                from genesis_model import runtime as mod
                original=mod._atomic_state
                def fail_task(path, encoded):
                    if path.name=="runtime_tasks.json":
                        raise RuntimeIntegrationError("fixture write failure")
                    return original(path,encoded)
                before=(Path(td)/"runtime_tasks.json").read_bytes()
                with patch.object(mod,"_atomic_state",side_effect=fail_task):
                    with self.assertRaises(RuntimeIntegrationError):
                        rt.abandon_recovery_task("cycle-1","fixture no replay",owner="owner")
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status,"pending")
                self.assertEqual((Path(td)/"runtime_tasks.json").read_bytes(),before)
                with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                    rt.run_cycle("must still block")
            finally:
                rt.close()

    def test_abandon_cannot_change_known_terminal_or_running_task(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                rt.hive.tasks.add(Task("running","fixture","engineering"))
                rt.hive.tasks.claim("running","engineer-1")
                with self.assertRaises(HiveError):
                    rt.abandon_recovery_task("running","not permitted",owner="owner")
                rt.hive.tasks.complete("running",{"fixture":True},agent="engineer-1")
                with self.assertRaises(HiveError):
                    rt.abandon_recovery_task("running","not permitted",owner="owner")
                rt.hive.tasks.add(Task("failed","fixture","engineering"))
                rt.hive.tasks.claim("failed","engineer-1")
                rt.hive.tasks.fail("failed","fixture known failure",agent="engineer-1")
                with self.assertRaises(HiveError):
                    rt.abandon_recovery_task("failed","not permitted",owner="owner")
            finally:
                rt.close()

    def test_forged_persisted_abandonment_owner_is_not_accepted(self):
        from genesis_model.identity import canonical
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.hive.tasks.add(Task("cycle-1","fixture pending","engineering"))
            rt.abandon_recovery_task("cycle-1","fixture abandon",owner="owner")
            rt.close()
            file=Path(td)/"runtime_tasks.json"
            body=json.loads(file.read_text())
            body["tasks"]["cycle-1"]["result"]["owner"]="other"
            body["digest"]="sha256:"+hashlib.sha256(canonical({k:v for k,v in body.items() if k!="digest"}).encode()).hexdigest()
            file.write_text(json.dumps(body))
            before=file.read_bytes()
            with self.assertRaisesRegex(RuntimeIntegrationError,"owner mismatch"):
                GenesisRuntime(td)
            self.assertEqual(file.read_bytes(),before)
            result=subprocess.run([sys.executable,"-m","genesis_model.runtime","--root",td,"--inspect-recovery"],
                                  capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            report=json.loads(result.stdout)
            self.assertEqual(report["tasks"][0]["current_evidence"],"abandonment_owner_mismatch")
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(file.read_bytes(),before)

    def test_cli_requires_explicit_owner_reason_and_inspection_reports_abandon(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td,owner="fixture-owner")
            rt.hive.tasks.add(Task("cycle-1","fixture pending","engineering"))
            rt.close()
            command=[sys.executable,"-m","genesis_model.runtime","--root",td]
            for options in (["--abandon-recovery","cycle-1","--reason","fixture"],
                            ["--abandon-recovery","cycle-1","--owner","fixture-owner"]):
                result=subprocess.run(command+options,capture_output=True,text=True,timeout=20)
                self.assertNotEqual(result.returncode,0)
            result=subprocess.run(command+["--abandon-recovery","cycle-1","--owner","fixture-owner",
                                           "--reason","fixture explicit no replay"],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            outcome=json.loads(result.stdout)
            self.assertEqual(outcome["status"],"abandoned")
            inspect=subprocess.run(command+["--inspect-recovery"],capture_output=True,text=True,timeout=20)
            self.assertEqual(inspect.returncode,0,inspect.stderr)
            report=json.loads(inspect.stdout)
            self.assertEqual(report["tasks"][0]["recorded_status"],"abandoned")
            self.assertEqual(report["tasks"][0]["current_evidence"],"abandoned_without_replay")
            self.assertFalse(report["tasks"][0]["outcome_verified"])
            self.assertNotIn("cycle-1",report["reconcile_required"])

if __name__=="__main__":
    unittest.main()
