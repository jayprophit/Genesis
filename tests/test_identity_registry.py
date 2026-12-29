"""Check source-backed identity/temporal requirement scope, not completeness."""
import ast
import json
import unittest
from pathlib import Path
from genesis_model.capability_registry import CapabilityRegistry,load_requirement_shards

ROOT=Path(__file__).resolve().parents[1]
SECTIONS={58:(18,3,"77533ce521ce7fa2a28404b2378da977989d5175b30154e03f2f79cf94b417ff",6),
          62:(9,6,"8bab9cf18be478d83da207a20a00f5d760943fbd4d0778e9f5b78544c1f7e37b",7)}


class IdentityRegistryTests(unittest.TestCase):
    def test_sections_preserve_exact_counts_and_source_hashes(self):
        reqs=load_requirement_shards()
        for sec,(count,partial,digest,shard) in SECTIONS.items():
            with self.subTest(section=sec):
                rows=[r for r in reqs if r["source_section"]==sec]
                self.assertEqual([r["req_id"] for r in rows],[f"GEN-REQ-{sec:04d}-{i:02d}" for i in range(1,count+1)])
                self.assertEqual(sum(r["impl_status"]=="PARTIAL" for r in rows),partial)
                self.assertEqual(len({r["acceptance"] for r in rows}),count)
                source=json.loads((ROOT/"registry/requirements"/f"shard-{shard:04d}.json").read_text())["source"]
                self.assertEqual(source["content_digest"],"sha256:"+digest)

    def test_partial_citations_exist_and_never_confer_independent_acceptance(self):
        rows=[r for r in load_requirement_shards() if r["source_section"] in SECTIONS]
        for r in rows:
            self.assertFalse(r.get("audited"))
            if r["impl_status"]=="PARTIAL":
                self.assertEqual(r["ladder_state"],"TESTED")
                proof=r["scoped_evidence"]
                self.assertEqual(proof["classification"],"LOCAL_IDENTITY_CONTINUITY_FIXTURE_ONLY")
                self.assertIs(proof["independent_acceptance"],False)
                self.assertTrue(proof["limitations"])
                self.assertTrue((ROOT/proof["implementation"]).is_file())
                for ref in proof["tests"]:
                    path,qual=ref.split(":");cls,method=qual.split(".")
                    source=ast.parse((ROOT/path).read_text())
                    self.assertIn(method,[n.name for c in source.body if isinstance(c,ast.ClassDef) and c.name==cls for n in c.body if isinstance(n,ast.FunctionDef)])
            else:
                self.assertEqual((r["impl_status"],r["ladder_state"]),("UNKNOWN_UNAUDITED","MAPPED"))
                self.assertNotIn("scoped_evidence",r)
        cov=CapabilityRegistry.load().coverage(rows)
        self.assertEqual(cov["verified_implementation_count"],0)
        self.assertIsNone(cov["verified_implementation_fraction"])
