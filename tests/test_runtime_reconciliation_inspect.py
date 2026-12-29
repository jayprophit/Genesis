"""Read-only local recovery diagnostics and completion evidence binding."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError
from genesis_model.native_hive import Task


def inspect_cli(root):
    result=subprocess.run([sys.executable,"-m","genesis_model.runtime","--root",str(root),"--inspect-recovery"],
                          capture_output=True,text=True,timeout=20)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def file_snapshot(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in Path(root).rglob("*") if p.is_file()}


class RuntimeReconciliationTests(unittest.TestCase):
    def test_identity_rollback_cannot_leave_completed_runtime_cycle_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            first=GenesisRuntime(root);first.close()
            old_identity=(root/"identity.json").read_bytes()
            old_ghost=(root/"ghost.json").read_bytes()
            rt=GenesisRuntime(root)
            rt.run_cycle("benign completion fixture")
            rt.close()
            (root/"identity.json").write_bytes(old_identity)
            (root/"ghost.json").write_bytes(old_ghost)
            before=file_snapshot(root)
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(root)
            self.assertEqual(file_snapshot(root),before)
            report=inspect_cli(root)
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(report["tasks"][0]["recorded_status"],"completed")
            self.assertFalse(report["tasks"][0]["checks"]["identity_head_retained"])
            self.assertEqual(file_snapshot(root),before)

    def test_completed_cycle_receipt_binds_current_local_memory_graph_and_ghost(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            result=rt.run_cycle("benign evidence fixture")
            stored=rt.hive.tasks.tasks[result["task_id"]].result
            self.assertEqual(stored["evidence"]["memory_id"],result["ingest"]["memory_id"])
            self.assertEqual(stored["evidence"]["graph_id"],result["ingest"]["graph_id"])
            rt.close()
            before=file_snapshot(td)
            report=inspect_cli(td)
            self.assertEqual(file_snapshot(td),before)
            self.assertEqual(report["observation"],"quiescent_local_observation")
            row=report["tasks"][0]
            self.assertEqual(row["recorded_status"],"completed")
            self.assertEqual(row["receipt_scope"],"explicit_runtime_receipt")
            self.assertEqual(row["current_evidence"],"matched_local_receipt")
            self.assertTrue(all(row["checks"].values()))
            self.assertFalse(report["independent_acceptance"])
            self.assertEqual(report["reconcile_required"],[])

    def test_removed_graph_evidence_reported_without_rewriting_historical_outcome(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            result=rt.run_cycle("benign deleted graph fixture")
            rt.graph.delete(result["ingest"]["graph_id"])
            rt.close()
            before=file_snapshot(td)
            report=inspect_cli(td)
            row=report["tasks"][0]
            self.assertEqual(row["recorded_status"],"completed")
            self.assertFalse(row["checks"]["graph_receipt_matches"])
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(file_snapshot(td),before)

    def test_missing_ledger_evidence_cannot_be_inferred_from_graph(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            outcome=rt.run_cycle("benign ledger fixture")
            rt.memory.delete_item(outcome["ingest"]["memory_id"])
            rt.close()
            before=file_snapshot(td)
            report=inspect_cli(td)
            row=report["tasks"][0]
            self.assertTrue(row["checks"]["graph_receipt_matches"])
            self.assertFalse(row["checks"]["memory_receipt_matches"])
            self.assertEqual(row["recorded_status"],"completed")
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(file_snapshot(td),before)

    def test_sqlite_sidecars_prevent_unverified_immutable_read(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td);rt.run_cycle("benign sidecar fixture");rt.close()
            (Path(td)/"memory.sqlite3-wal").write_bytes(b"fixture, deliberately not SQLite WAL")
            before=file_snapshot(td)
            report=inspect_cli(td)
            self.assertEqual(report["observation"],"sqlite_sidecars_present")
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(report["tasks"][0]["current_evidence"],"not_checked_sqlite_sidecars_present")
            self.assertEqual(file_snapshot(td),before)

    def test_wrong_ghost_trace_same_identity_is_not_cycle_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.run_cycle("benign ghost receipt fixture")
            wrong=rt.observe_ghost({"unrelated":True})["trace_hash"]
            rt.close()
            file=Path(td)/"runtime_tasks.json"
            data=json.loads(file.read_text())
            data["tasks"]["cycle-1"]["result"]["evidence"]["ghost_head"]=wrong
            from genesis_model.identity import canonical
            data["digest"]="sha256:"+hashlib.sha256(canonical({k:v for k,v in data.items() if k!="digest"}).encode()).hexdigest()
            file.write_text(json.dumps(data))
            before=file_snapshot(td)
            report=inspect_cli(td)
            row=report["tasks"][0]
            self.assertTrue(row["checks"]["identity_head_retained"])
            self.assertFalse(row["checks"]["ghost_receipt_matches"])
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(file_snapshot(td),before)

    def test_inspection_does_not_claim_or_reclassify_running_task(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                rt.hive.tasks.add(Task("running","fixture","engineering"))
                rt.hive.tasks.claim("running","engineer-1")
                before=file_snapshot(td)
                report=inspect_cli(td)
                self.assertEqual(report["observation"],"writer_claim_present")
                self.assertEqual(report["tasks"][0]["recorded_status"],"running")
                self.assertIn("running",report["reconcile_required"])
                self.assertEqual(file_snapshot(td),before)
                self.assertEqual(rt.hive.tasks.tasks["running"].status,"running")
            finally:
                rt.close()

    def test_legacy_cycle_receipt_is_distinguished_not_upgraded_by_inference(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.run_cycle("benign legacy fixture")
            rt.close()
            file=Path(td)/"runtime_tasks.json"
            data=json.loads(file.read_text())
            data["tasks"]["cycle-1"]["result"].pop("evidence")
            from genesis_model.identity import canonical
            data["digest"]="sha256:"+hashlib.sha256(canonical({k:v for k,v in data.items() if k!="digest"}).encode()).hexdigest()
            file.write_text(json.dumps(data))
            before=file_snapshot(td)
            report=inspect_cli(td)
            row=report["tasks"][0]
            self.assertEqual(row["receipt_scope"],"legacy_identity_only")
            self.assertEqual(row["current_evidence"],"legacy_identity_retained_not_full_receipt")
            self.assertTrue(row["checks"]["identity_head_retained"])
            self.assertIn("cycle-1",report["reconcile_required"])
            self.assertEqual(file_snapshot(td),before)


if __name__=="__main__":
    unittest.main()
