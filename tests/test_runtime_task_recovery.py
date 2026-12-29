"""Disposable local runtime task recovery; no external workers or acceptance."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from genesis_model.identity import canonical
from genesis_model.native_hive import Task, HiveError
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError


class RuntimeTaskRecoveryTests(unittest.TestCase):
    def test_completed_runtime_task_survives_close_and_reopen(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                cycle=rt.run_cycle("benign durable fixture")
                completed=rt.hive.tasks.tasks[cycle["task_id"]]
                self.assertEqual(completed.status,"completed")
            finally:
                rt.close()
            reopened=GenesisRuntime(td)
            try:
                retained=reopened.hive.tasks.tasks.get(cycle["task_id"])
                self.assertIsNotNone(retained)
                self.assertEqual(retained,completed)
                self.assertEqual(retained.result["identity_head"],reopened.identity.current.hash)
                with self.assertRaises(HiveError):
                    reopened.hive.tasks.claim(cycle["task_id"],"engineer-1")
            finally:
                reopened.close()

    def test_pending_and_interrupted_tasks_reopen_without_replay(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                board=rt.hive.tasks
                board.add(Task("running","fixture running","engineering"))
                board.claim("running","engineer-1")
                board.add(Task("blocked","fixture dependent","engineering",["running"]))
                board.add(Task("ready","fixture pending","engineering"))
            finally:
                rt.close()
            reopened=GenesisRuntime(td)
            try:
                board=reopened.hive.tasks
                retained=board.tasks.get("running")
                self.assertIsNotNone(retained)
                self.assertEqual(retained.status,"interrupted")
                self.assertTrue(retained.result["reconcile_required"])
                self.assertEqual(retained.assigned_to,"engineer-1")
                self.assertEqual([t.task_id for t in board.ready()],["ready"])
                with self.assertRaises(HiveError):
                    board.complete("running",{},agent="engineer-1")
                with self.assertRaises(HiveError):
                    board.claim("running","engineer-1")
                board.claim("ready","engineer-1")
                board.fail("ready","fixture failure",agent="engineer-1")
            finally:
                reopened.close()
            again=GenesisRuntime(td)
            try:
                self.assertEqual(again.hive.tasks.tasks["running"].status,"interrupted")
                self.assertEqual(again.hive.tasks.tasks["ready"].status,"failed")
            finally:
                again.close()

    def test_failed_task_snapshot_write_never_changes_live_board(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                from genesis_model import runtime as mod
                write=mod._atomic_state
                def failing(path, encoded):
                    if path.name=="runtime_tasks.json":
                        raise RuntimeIntegrationError("fixture task write failure")
                    return write(path,encoded)
                with patch.object(mod,"_atomic_state",side_effect=failing):
                    with self.assertRaises(RuntimeIntegrationError):
                        rt.hive.tasks.add(Task("no-write","fixture","engineering"))
                self.assertEqual(rt.hive.tasks.tasks,{})
            finally:
                rt.close()

    def test_malformed_or_forged_task_state_refuses_without_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                rt.hive.tasks.add(Task("pending","fixture","engineering"))
            finally:
                rt.close()
            file=Path(td)/"runtime_tasks.json"
            self.assertTrue(file.is_file())
            valid=json.loads(file.read_text())
            malformed=json.loads(json.dumps(valid))
            malformed["tasks"]["pending"]["status"]="completed"
            file.write_text(json.dumps(malformed))
            forged_bytes=file.read_bytes()
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(td)
            self.assertEqual(file.read_bytes(),forged_bytes)
            # Even recomputing an unkeyed checksum must not admit a malformed
            # claim (completed state with no assigned actor).
            body={k:v for k,v in malformed.items() if k!="digest"}
            malformed["digest"]="sha256:"+hashlib.sha256(canonical(body).encode()).hexdigest()
            file.write_text(json.dumps(malformed))
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(td)
            file.write_text(json.dumps(valid))
            reopened=GenesisRuntime(td)
            reopened.close()

    def test_foreign_task_state_rejected_even_with_valid_digest(self):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            a,b=GenesisRuntime(left),GenesisRuntime(right)
            try:
                a.hive.tasks.add(Task("foreign","fixture","engineering"))
            finally:
                a.close();b.close()
            source=Path(left)/"runtime_tasks.json"
            destination=Path(right)/"runtime_tasks.json"
            destination.write_bytes(source.read_bytes())
            before=destination.read_bytes()
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(right)
            self.assertEqual(destination.read_bytes(),before)

    def test_external_task_snapshot_change_and_failed_terminal_write_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                rt.hive.tasks.add(Task("task","fixture","engineering"))
                rt.hive.tasks.claim("task","engineer-1")
                from genesis_model import runtime as mod
                write=mod._atomic_state
                def failing(path,encoded):
                    if path.name=="runtime_tasks.json":
                        raise RuntimeIntegrationError("fixture task write failure")
                    return write(path,encoded)
                with patch.object(mod,"_atomic_state",side_effect=failing):
                    with self.assertRaises(RuntimeIntegrationError):
                        rt.hive.tasks.complete("task",{"value":1},agent="engineer-1")
                self.assertEqual(rt.hive.tasks.tasks["task"].status,"running")
                file=Path(td)/"runtime_tasks.json"
                original=file.read_bytes()
                altered=json.loads(original)
                altered["tasks"]["task"]["title"]="changed"
                body={k:v for k,v in altered.items() if k!="digest"}
                altered["digest"]="sha256:"+hashlib.sha256(canonical(body).encode()).hexdigest()
                file.write_text(json.dumps(altered))
                changed=file.read_bytes()
                with self.assertRaises(RuntimeIntegrationError):
                    rt.hive.tasks.complete("task",{"value":1},agent="engineer-1")
                self.assertEqual(file.read_bytes(),changed)
                self.assertEqual(rt.hive.tasks.tasks["task"].status,"running")
                file.write_bytes(original)
                rt.hive.tasks.complete("task",{"value":1},agent="engineer-1")
            finally:
                rt.close()

    def test_changed_task_snapshot_blocks_other_runtime_snapshot_writes(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            rt.hive.tasks.add(Task("pending","fixture","engineering"))
            identity=Path(td)/"identity.json"
            before=identity.read_bytes()
            rt.identity.update({"cycles":2},"fixture updated identity")
            file=Path(td)/"runtime_tasks.json"
            file.write_text("{}")
            with self.assertRaises(RuntimeIntegrationError):
                rt.close()
            self.assertEqual(identity.read_bytes(),before)
            self.assertEqual(file.read_text(),"{}")

    def test_terminal_storage_failure_requires_reconciliation_not_completion(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                from genesis_model import runtime as mod
                write=mod._atomic_state
                def fail_terminal(path, encoded):
                    if path.name=="runtime_tasks.json":
                        data=json.loads(encoded)
                        if data["tasks"]["cycle-1"]["status"] in ("completed","failed","interrupted"):
                            raise RuntimeIntegrationError("fixture terminal write failure")
                    return write(path,encoded)
                with patch.object(mod,"_atomic_state",side_effect=fail_terminal):
                    with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                        rt.run_cycle("benign unrecorded outcome fixture")
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status,"running")
            finally:
                rt.close()
            reopened=GenesisRuntime(td)
            try:
                self.assertEqual(reopened.hive.tasks.tasks["cycle-1"].status,"interrupted")
                self.assertEqual(reopened.snapshot()["tasks"]["reconcile_required"],["cycle-1"])
            finally:
                reopened.close()

    def test_abrupt_process_exit_preserves_claim_without_automatic_replay(self):
        code="""
import os,sys
from genesis_model.runtime import GenesisRuntime
from genesis_model.native_hive import Task
rt=GenesisRuntime(sys.argv[1])
rt.hive.tasks.add(Task("crash-task","fixture process exit","engineering"))
rt.hive.tasks.claim("crash-task","engineer-1")
os._exit(0)
"""
        with tempfile.TemporaryDirectory() as td:
            child=subprocess.run([sys.executable,"-c",code,td],capture_output=True,text=True,timeout=15)
            self.assertEqual(child.returncode,0,child.stderr)
            marker=Path(td)/".genesis-runtime-writer"
            self.assertTrue(marker.is_dir())
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(td)
            # Only in this disposable fixture, the child is confirmed exited;
            # simulate explicit recovery of the orphan claim, not auto-removal.
            marker.rmdir()
            reopened=GenesisRuntime(td)
            try:
                task=reopened.hive.tasks.tasks.get("crash-task")
                self.assertIsNotNone(task)
                self.assertEqual(task.status,"interrupted")
                self.assertTrue(task.result["reconcile_required"])
                self.assertEqual(reopened.hive.tasks.ready(),[])
                self.assertEqual(reopened.snapshot()["tasks"]["reconcile_required"],["crash-task"])
                self.assertEqual(reopened.snapshot()["tasks"]["counts"]["interrupted"],1)
            finally:
                reopened.close()


if __name__=="__main__":
    unittest.main()
