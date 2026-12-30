"""Benign disposable local admission and workspace confinement fixtures."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from genesis_model.native_hive import HiveError, Preflight
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError
from genesis_model.tools import ToolContext, ToolError, ToolRegistry, ToolSpec, default_registry


class RuntimeAdmissionTests(unittest.TestCase):
    def test_invalid_cycle_metadata_does_not_allocate_or_persist_work(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                head=rt.identity.current.hash
                audit=rt.memory.audit_log()
                for options in ({"confidence": True}, {"confidence": float("nan")},
                                {"confidence": -1}, {"correct": "false"}, {"correct": 1},
                                {"actuator_force": "bad"}, {"actuator_force": [float("nan"),0]},
                                {"actuator_force": [True,0]}):
                    with self.subTest(options=options), self.assertRaises(RuntimeIntegrationError):
                        rt.run_cycle("benign rejected input",**options)
                    self.assertEqual(rt.identity.current.hash,head)
                    self.assertEqual(rt.hive.tasks.tasks,{})
                    self.assertEqual(rt.memory.stats(),{})
                    self.assertEqual(rt.memory.audit_log(),audit)
                    self.assertEqual(rt.graph.stats()["records"],0)
                    self.assertEqual(rt.hive.blackboard.facts,[])
                    self.assertFalse((Path(td)/"runtime_tasks.json").exists())
                result=rt.run_cycle("benign accepted input",confidence=0.4,correct=False)
                self.assertEqual(result["task_id"],"cycle-1")
                self.assertEqual(result["reflection"]["summary"]["accuracy"],0.0)
                self.assertEqual(result["preflight"]["model_inference"],"not_executed")
                self.assertEqual(result["preflight"]["capability_scope"],"stdlib_scripted_runtime")
            finally:
                rt.close()

    def test_runtime_refuses_replaced_workspace_before_tool_or_cycle(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"runtime"
            outside=Path(td)/"outside"
            outside.mkdir()
            (outside/"fixture.txt").write_text("outside fixture")
            rt=GenesisRuntime(root)
            try:
                head=rt.identity.current.hash
                rt.workspace.rename(root/"original-workspace")
                try:
                    rt.workspace.symlink_to(outside,target_is_directory=True)
                except (OSError,NotImplementedError):
                    self.skipTest("symlink fixture unavailable")
                with self.assertRaises(RuntimeIntegrationError):
                    rt.execute_tool("read_file",{"path":"fixture.txt"})
                with self.assertRaises(RuntimeIntegrationError):
                    rt.run_cycle("benign rejected workspace")
                with self.assertRaises(RuntimeIntegrationError):
                    rt.run_agent("local fixture", ["hello"])
                self.assertEqual(rt.identity.current.hash,head)
                self.assertEqual(rt.hive.tasks.tasks,{})
                self.assertEqual(rt.memory.stats(),{})
                self.assertEqual((outside/"fixture.txt").read_text(),"outside fixture")
            finally:
                rt.close()

    def test_runtime_refuses_ordinary_replacement_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            rt=GenesisRuntime(root)
            try:
                rt.workspace.rename(root/"original-workspace")
                rt.workspace.mkdir()
                (rt.workspace/"fixture.txt").write_text("replacement fixture")
                with self.assertRaises(RuntimeIntegrationError):
                    rt.execute_tool("read_file",{"path":"fixture.txt"})
                self.assertEqual(rt.hive.tasks.tasks,{})
            finally:
                rt.close()

    def test_preflight_refuses_truthy_nonboolean_availability(self):
        gate=Preflight(required=["workspace"],optional=["model"])
        for available in ({"workspace":"false"},{"workspace":1},{"workspace":True,"model":{}},[]):
            with self.subTest(available=available),self.assertRaises(HiveError):
                gate.run(available)
        result=gate.run({"workspace":True,"model":False})
        self.assertTrue(result["ok"])
        self.assertTrue(result["degraded"])
        self.assertEqual(result["warnings"],["model"])


class ToolWorkspaceTests(unittest.TestCase):
    def test_tool_context_cannot_reanchor_to_replaced_directory(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"workspace"
            root.mkdir()
            context=ToolContext(root)
            root.rename(Path(td)/"original")
            root.mkdir()
            (root/"replacement.txt").write_text("replacement fixture")
            result=default_registry().call("read_file",{"path":"replacement.txt"},context)
            self.assertFalse(result.ok)
            self.assertEqual(result.error_code,"workspace_changed")

    def test_path_escape_and_missing_approval_remain_denied(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            registry=default_registry()
            ctx=ToolContext(root)
            result=registry.call("read_file",{"path":"../fixture.txt"},ctx)
            self.assertFalse(result.ok)
            self.assertEqual(result.error_code,"path_outside_workspace")
            denied=registry.call("write_file",{"path":"local.txt","content":"fixture"},ctx)
            self.assertFalse(denied.ok)
            self.assertEqual(denied.error_code,"approval_required")
            self.assertFalse((root/"local.txt").exists())

    def test_context_refuses_initial_symlink_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            real=base/"real";real.mkdir()
            link=base/"link"
            try:
                link.symlink_to(real,target_is_directory=True)
            except (OSError,NotImplementedError):
                self.skipTest("symlink fixture unavailable")
            with self.assertRaises(ToolError):
                ToolContext(link)

    def test_high_risk_tool_requires_explicit_boolean_approval_and_detached_proposal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            registry=default_registry()
            for decision in ("yes",1,{"approved":True}):
                ctx=ToolContext(root,approver=lambda *args: decision)
                outcome=registry.call("write_file",{"path":"denied.txt","content":"fixture"},ctx)
                with self.subTest(decision=decision):
                    self.assertFalse(outcome.ok)
                    self.assertEqual(outcome.error_code,"approval_required")
                    self.assertFalse((root/"denied.txt").exists())
            def approve(call,spec):
                call.arguments["path"]="mutated.txt"
                call.arguments["content"]="mutated"
                return True
            arguments={"path":"approved.txt","content":"original fixture"}
            outcome=registry.call("write_file",arguments,ToolContext(root,approver=approve))
            self.assertFalse(outcome.ok)
            self.assertEqual(outcome.error_code,"approval_scope_changed")
            self.assertFalse((root/"approved.txt").exists())
            self.assertFalse((root/"mutated.txt").exists())
            self.assertEqual(arguments,{"path":"approved.txt","content":"original fixture"})
            accepted=registry.call("write_file",arguments,ToolContext(root,approver=lambda *args: True))
            self.assertTrue(accepted.ok)
            self.assertEqual((root/"approved.txt").read_text(),"original fixture")

    def test_public_tool_views_cannot_downgrade_actual_registry_approval(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            registry=default_registry()
            view=registry.get("write_file")
            view.risk="low";view.requires_approval=False
            view.parameters["required"].clear()
            schema=next(x for x in registry.schemas() if x["name"]=="write_file")
            schema["risk"]="low";schema["requires_approval"]=False
            schema["parameters"]["required"].clear()
            actual=registry.get("write_file")
            self.assertEqual(actual.risk,"high")
            self.assertTrue(actual.requires_approval)
            self.assertEqual(actual.parameters["required"],["path","content"])
            result=registry.call("write_file",{"path":"fixture.txt","content":"benign"},ToolContext(root))
            self.assertFalse(result.ok)
            self.assertEqual(result.error_code,"approval_required")
            self.assertFalse((root/"fixture.txt").exists())

    def test_registered_spec_source_and_disabled_view_cannot_alter_authority(self):
        registry=ToolRegistry()
        calls=[]
        spec=ToolSpec("fixture","bounded fixture",{"type":"object","properties":{}},
                      lambda args,ctx:calls.append(args),risk="high",requires_approval=True)
        registry.register(spec)
        spec.risk="low";spec.requires_approval=False;spec.handler=lambda *args:"replacement"
        registry.get("fixture").handler=lambda *args:"replacement again"
        with tempfile.TemporaryDirectory() as td:
            ctx=ToolContext(Path(td))
            self.assertEqual(registry.call("fixture",{},ctx).error_code,"approval_required")
            self.assertEqual(calls,[])
            result=registry.call("fixture",{},ToolContext(Path(td),approver=lambda *args:True))
            self.assertTrue(result.ok)
            self.assertEqual(calls,[{}])
        for kwargs in ({"risk":"unknown"},{"enabled":1},{"requires_approval":"false"}):
            with self.assertRaises(ValueError):
                registry.register(ToolSpec("invalid","fixture",{},lambda *args:None,**kwargs))

    def test_path_tools_do_not_expose_linked_outside_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            workspace=base/"workspace";workspace.mkdir()
            outside=base/"outside.txt";outside.write_text("outside fixture")
            good=workspace/"good.txt";good.write_text("inside fixture")
            try:
                os.link(outside,workspace/"hard.txt")
                (workspace/"soft.txt").symlink_to(outside)
            except (OSError,NotImplementedError):
                self.skipTest("link fixtures unavailable")
            registry=default_registry()
            context=ToolContext(workspace,approver=lambda call,tool: True)
            for path in ("hard.txt","soft.txt"):
                with self.subTest(path=path):
                    self.assertFalse(registry.call("read_file",{"path":path},context).ok)
                    self.assertFalse(registry.call("write_file",{"path":path,"content":"changed"},context).ok)
            entries=registry.call("list_dir",{},context)
            self.assertTrue(entries.ok)
            self.assertEqual([entry["name"] for entry in entries.output["entries"]],["good.txt"])
            matches=registry.call("search_files",{"pattern":"*.txt"},context)
            self.assertTrue(matches.ok)
            self.assertEqual(matches.output["matches"],["good.txt"])
            self.assertEqual(outside.read_text(),"outside fixture")
            self.assertEqual(registry.call("read_file",{"path":"good.txt"},context).output["content"],"inside fixture")
            self.assertTrue(registry.call("write_file",{"path":"nested/new.txt","content":"safe"},context).ok)

if __name__=="__main__":
    unittest.main()
