"""Benign local identity/chronology fixtures; no consciousness or owner proof."""
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis_model.identity import PersistentIdentity, IdentityError
from genesis_model.ghost import Ghost, GhostError
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError


T0="2026-12-23T00:00:00Z"
T1="2026-12-23T00:01:00Z"


class IdentityContinuityTests(unittest.TestCase):
    def test_nested_state_and_export_are_detached_from_history(self):
        state={"nested":{"list":[1]}}
        ident=PersistentIdentity.create("fixture",state,timestamp=T0)
        state["nested"]["list"].append(2)
        ident.current.state["nested"]["list"].append(3)
        exported=ident.export()
        exported["versions"][0]["state"]["nested"]["list"].append(4)
        self.assertEqual(ident.current.state,{"nested":{"list":[1]}})
        self.assertTrue(ident.verify())

    def test_protected_field_policy_cannot_be_removed_or_truthy_approved(self):
        ident=PersistentIdentity.create("fixture",{"core":"original","protected_fields":["core"]},timestamp=T0)
        head=ident.current.hash
        for changes,approved in [({"protected_fields":[]},False),({"protected_fields":None},False),
                                 ({"core":"changed"},"yes"),({"core":"changed"},1)]:
            with self.subTest(changes=changes,approved=approved),self.assertRaises(IdentityError):
                ident.update(changes,"fixture",timestamp=T1,approved=approved)
        self.assertEqual(ident.current.hash,head)
        self.assertEqual(ident.current.state["core"],"original")

    def test_finite_json_timestamp_and_typed_metadata_refuse(self):
        for state in ({"x":float("nan")},{"x":{"y":float("inf")}},{"protected_fields":"core"},{"protected_fields":["core","core"]},{1:"x"}):
            with self.subTest(state=state),self.assertRaises(IdentityError):
                PersistentIdentity.create("fixture",state,timestamp=T0)
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        for ts in ("not-time","2026-13-01T00:00:00Z","2026-12-22T00:00:00Z"):
            with self.subTest(ts=ts),self.assertRaises(IdentityError):ident.update({"x":2},"fixture",timestamp=ts)
        self.assertEqual(ident.current.version,1)
        with self.assertRaises(IdentityError):ident.update({"x":2},"",timestamp=T1)

    def test_migration_requires_external_expected_head_and_detects_branches(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        base=ident.migration_bundle()
        with self.assertRaises(IdentityError):PersistentIdentity.restore_from_migration(base)
        a=PersistentIdentity.restore_from_migration(base,expected_head=ident.current.hash)
        b=PersistentIdentity.restore_from_migration(base,expected_head=ident.current.hash)
        a.update({"x":2},"branch-a",timestamp=T1)
        b.update({"x":3},"branch-b",timestamp=T1)
        self.assertEqual(a.compare_history(b),"diverged")
        self.assertEqual(ident.compare_history(a),"ancestor")
        self.assertEqual(a.compare_history(ident),"descendant")

    def test_missing_protected_traits_and_bool_type_drift_detected(self):
        ident=PersistentIdentity.create("fixture",{"trait":True,"protected_fields":["trait"]},timestamp=T0)
        problems=ident.check_personality_regression({"trait":1,"removed":5,"protected_fields":["trait","removed"]})
        self.assertTrue(any("trait" in v for v in problems))
        self.assertTrue(any("removed" in v for v in problems))
        with self.assertRaises(IdentityError):ident.check_personality_regression({},max_trait_drift=float("nan"))

    def test_malformed_restore_is_structured_and_identity_fields_readonly(self):
        for data in (None,{},{"schema":"genesis.identity/1","versions":[{}]}):
            with self.subTest(data=data),self.assertRaises(IdentityError):PersistentIdentity.load(data)
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        with self.assertRaises(AttributeError):ident.owner="different"
        with self.assertRaises(AttributeError):ident.identity_id="other"

    def test_single_runtime_claim_prevents_same_root_snapshot_loss(self):
        with tempfile.TemporaryDirectory() as td:
            first=GenesisRuntime(td,owner="fixture")
            try:
                a=first.ingest("first observation",source="fixture")
                with self.assertRaises(RuntimeIntegrationError):
                    GenesisRuntime(td)
                b=first.ingest("second observation",source="fixture")
                self.assertNotEqual(a["graph_id"],b["graph_id"])
            finally:
                first.close()
            second=GenesisRuntime(td)
            try:
                self.assertEqual(second.graph.stats()["records"],2)
                self.assertEqual(second.memory.stats(),{"L0":2})
                second.ingest("third observation",source="fixture")
                # A previously closed runtime may not overwrite this writer.
                first.close()
            finally:
                second.close()
            final=GenesisRuntime(td)
            try:
                self.assertEqual(final.graph.stats()["records"],3)
            finally:
                final.close()

    def test_runtime_claim_refuses_a_second_process(self):
        code = """
import sys
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError
try:
    other = GenesisRuntime(sys.argv[1])
except RuntimeIntegrationError:
    raise SystemExit(17)
else:
    other.close()
    raise SystemExit(0)
"""
        with tempfile.TemporaryDirectory() as td:
            owner=GenesisRuntime(td)
            try:
                result=subprocess.run([sys.executable,"-c",code,td],capture_output=True,text=True,timeout=15)
                self.assertEqual(result.returncode,17,result.stderr)
            finally:
                owner.close()
            result=subprocess.run([sys.executable,"-c",code,td],capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_runtime_abandoned_claim_refuses_open_and_failed_init_releases(self):
        with tempfile.TemporaryDirectory() as td:
            marker=Path(td)/".genesis-runtime-writer"
            marker.mkdir()
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(td)
            self.assertTrue(marker.is_dir())
            marker.rmdir()
            original=GenesisRuntime(td,owner="fixture")
            original.close()
            self.assertFalse(marker.exists())
            with self.assertRaises(RuntimeIntegrationError):
                GenesisRuntime(td,owner="wrong")
            self.assertFalse(marker.exists())
            reopened=GenesisRuntime(td)
            reopened.close()

    def test_runtime_refuses_lost_claim_before_any_new_durable_ingest(self):
        with tempfile.TemporaryDirectory() as td:
            runtime=GenesisRuntime(td)
            marker=Path(td)/".genesis-runtime-writer"
            self.assertTrue(marker.is_dir())
            old=Path(td)/"old-claim"
            marker.rename(old)
            marker.mkdir()
            before=runtime.memory.stats()
            with self.assertRaises(RuntimeIntegrationError):
                runtime.ingest("must not write",source="fixture")
            self.assertEqual(runtime.memory.stats(),before)
            with self.assertRaises(RuntimeIntegrationError):
                runtime.close()
            self.assertTrue(marker.is_dir())
            self.assertFalse((Path(td)/"identity.json").exists())

    def test_runtime_explicit_owner_and_identity_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as td:
            original=GenesisRuntime(td,owner="fixture")
            original.close()
            original_bytes=(Path(td)/"identity.json").read_bytes()
            with self.assertRaises(RuntimeIntegrationError):GenesisRuntime(td,owner="different")
            different=PersistentIdentity.create("fixture",{"x":1})
            with self.assertRaises(RuntimeIntegrationError):GenesisRuntime(td,identity=different)
            self.assertEqual((Path(td)/"identity.json").read_bytes(),original_bytes)
            reopened=GenesisRuntime(td)
            self.assertEqual(reopened.identity.owner,"fixture")
            reopened.close()


    def test_runtime_duplicate_keys_and_linked_identity_are_refused(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td);rt.close()
            identity=Path(td)/"identity.json"
            raw=identity.read_text()
            identity.write_text(raw.replace('"schema": "genesis.identity/1"','"schema": "genesis.identity/1", "schema": "genesis.identity/1"'))
            with self.assertRaises(RuntimeIntegrationError):GenesisRuntime(td)
            identity.write_text(raw)
            outside=Path(td)/"identity-copy.json";outside.write_text(raw)
            identity.unlink();identity.symlink_to(outside)
            with self.assertRaises(RuntimeIntegrationError):GenesisRuntime(td)
            self.assertEqual(outside.read_text(),raw)

    def test_runtime_reopen_and_append_preserves_existing_graph_records(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            first=rt.ingest("first fixture",source="fixture")
            rt.close()
            reopened=GenesisRuntime(td)
            second=reopened.ingest("second fixture",source="fixture")
            self.assertNotEqual(first["graph_id"],second["graph_id"])
            self.assertEqual(reopened.graph.stats()["records"],2)
            before=reopened.memory.stats()
            with self.assertRaises(RuntimeIntegrationError):
                reopened.ingest("should not persist",source="fixture",record_id=first["graph_id"])
            self.assertEqual(reopened.memory.stats(),before)
            reopened.close()


    def test_runtime_save_refuses_linked_output_before_writing_any_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td);rt.close()
            reopened=GenesisRuntime(td)
            identity=Path(td)/"identity.json"
            before=identity.read_bytes()
            reopened.identity.update({"cycles":2},"fixture")
            graph=Path(td)/"graph_memory.json"
            outside=Path(td)/"protected-copy.json"
            outside.write_bytes(graph.read_bytes());graph.unlink();graph.symlink_to(outside)
            saved=outside.read_bytes()
            with self.assertRaises(RuntimeIntegrationError):reopened.close()
            self.assertEqual(identity.read_bytes(),before)
            self.assertEqual(outside.read_bytes(),saved)


class GhostContinuityTests(unittest.TestCase):
    def test_rehashed_trace_with_unknown_identity_head_refused(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        ghost=Ghost(ident);ghost.observe(ident,memory_state={},interoception={},world_state={})
        data=ghost.export()
        row=data["traces"][0];row["identity_head"]="f"*64
        raw={k:v for k,v in row.items() if k!="trace_hash"}
        row["trace_hash"]="sha256:"+hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        data["head_hash"]=row["trace_hash"]
        with self.assertRaises(GhostError):Ghost.restore(data,ident)

    def test_ghost_snapshot_and_finite_observation_validation(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        ghost=Ghost(ident)
        trace=ghost.observe(ident,memory_state={},interoception={},world_state={})
        with self.assertRaises((AttributeError,TypeError)):trace.identity_head="f"*64
        with self.assertRaises(GhostError):ghost.observe(ident,memory_state={"bad":float("nan")},interoception={},world_state={})
        self.assertTrue(ghost.verify(ident))
        self.assertEqual(len(ghost.traces),1)

    def test_ghost_refuses_ambiguous_or_unbounded_observation_encoding(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        ghost=Ghost(ident)
        nested=[]
        for _ in range(70):
            nested=[nested]
        for value in ({1:"same as string key"}, {"x":(1,2)},
                      {"x":nested},{"x":"x"*(4*1024*1024)},
                      {True:"same as string key"}):
            with self.subTest(kind=type(next(iter(value))), length=len(str(value))),self.assertRaises(GhostError):
                ghost.observe(ident,memory_state=value,interoception={},world_state={})
        self.assertEqual(len(ghost.traces),0)
        trace=ghost.observe(ident,memory_state={"x":[1,2]},interoception={},world_state={})
        expected="sha256:"+hashlib.sha256(b'{"x":[1,2]}').hexdigest()
        self.assertEqual(trace.memory_digest,expected)
        self.assertTrue(ghost.verify(ident))

    def test_ghost_restore_can_require_external_head_and_refuse_truncation(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        ghost=Ghost(ident)
        old=ghost.export()
        trace=ghost.observe(ident,memory_state={},interoception={},world_state={})
        current=ghost.export()
        self.assertTrue(Ghost.restore(current,ident,expected_head=trace.trace_hash).verify(ident))
        for pin in (trace.trace_hash,"sha256:"+"a"*64,"malformed"):
            with self.subTest(pin=pin),self.assertRaises(GhostError):
                Ghost.restore(old,ident,expected_head=pin)
        self.assertTrue(Ghost.restore(old,ident,expected_head=Ghost.GENESIS_HASH).verify(ident))
        self.assertTrue(Ghost.restore(old,ident).verify(ident))

    def test_runtime_observation_refuses_falsey_nonobject_extras(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            try:
                before=len(rt.ghost.traces)
                for value in ([],False,0,""):
                    with self.subTest(value=value),self.assertRaises(GhostError):
                        rt.observe_ghost(value)
                self.assertEqual(len(rt.ghost.traces),before)
                rt.observe_ghost(None)
                self.assertEqual(len(rt.ghost.traces),before+1)
            finally:
                rt.close()

    def test_ghost_clock_regression_refuses_append(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        ghost=Ghost(ident)
        with patch("genesis_model.ghost.time.strftime",return_value=T1):ghost.observe(ident,memory_state={},interoception={},world_state={})
        with patch("genesis_model.ghost.time.strftime",return_value=T0):
            with self.assertRaises(GhostError):ghost.observe(ident,memory_state={},interoception={},world_state={})
        self.assertEqual(len(ghost.traces),1)

    def test_known_but_regressed_identity_version_cannot_extend_trace(self):
        ident=PersistentIdentity.create("fixture",{"x":1},timestamp=T0)
        old=ident.current.hash
        ident.update({"x":2},"fixture",timestamp=T1)
        ghost=Ghost(ident)
        ghost.observe(ident,memory_state={},interoception={},world_state={})
        ghost.observe(ident,memory_state={},interoception={},world_state={})
        data=ghost.export()
        row=data["traces"][1];row["identity_head"]=old
        raw={k:v for k,v in row.items() if k!="trace_hash"}
        row["trace_hash"]="sha256:"+hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        data["head_hash"]=row["trace_hash"]
        with self.assertRaises(GhostError):Ghost.restore(data,ident)
        with self.assertRaises(GhostError):ghost.observe(None,memory_state={},interoception={},world_state={})
