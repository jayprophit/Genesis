"""Check actual proposed cognitive shard provenance and scoped citation identities."""
import ast
import json
import unittest
from pathlib import Path

from genesis_model.capability_registry import CapabilityRegistry, load_requirement_shards

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {
    51: (22, 7, "224f98a2cbed459ccdb2fbe9403119a2c65bb1d4c1603d5ddb52ce98dd0f282c"),
    52: (24, 12, "34bf7f17cb8d83e015de49d5ae339c0e760f4751346875bb861365d958583ebb"),
    53: (20, 6, "620f85a51a693b522a1dd90baa914eac8426d87e4273f3a2f6c5fdc3459d69d2"),
}


class CognitiveRegistryTests(unittest.TestCase):
    def test_recovered_section_scope_and_source_digest(self):
        reqs = load_requirement_shards()
        for sec, (count, scoped, digest) in SECTIONS.items():
            with self.subTest(section=sec):
                matching = [r for r in reqs if r["source_section"] == sec]
                self.assertEqual([r["req_id"] for r in matching],
                                 [f"GEN-REQ-{sec:04d}-{i:02d}" for i in range(1, count+1)])
                self.assertEqual(sum(r["impl_status"] == "PARTIAL" for r in matching), scoped)
                self.assertEqual(len({r["acceptance"] for r in matching}), count)
                path = ROOT / "registry/requirements" / f"shard-{sec-48:04d}.json"
                source = json.loads(path.read_text())["source"]
                self.assertEqual(source["content_digest"], "sha256:" + digest)
                self.assertIn("not republished", source["digest_note"])

    def test_scoped_citations_are_actual_named_tests_not_acceptance(self):
        reqs = [r for r in load_requirement_shards() if r["source_section"] in SECTIONS]
        for r in reqs:
            with self.subTest(req=r["req_id"]):
                self.assertFalse(r.get("audited"))
                if r["impl_status"] == "PARTIAL":
                    self.assertEqual(r["ladder_state"], "TESTED")
                    proof = r["scoped_evidence"]
                    self.assertEqual(proof["classification"], "LOCAL_COGNITIVE_FIXTURE_ONLY")
                    self.assertIs(proof["independent_acceptance"], False)
                    self.assertTrue(proof["limitations"])
                    self.assertTrue((ROOT / proof["implementation"]).is_file())
                    self.assertTrue(proof["tests"])
                    for ref in proof["tests"]:
                        path, qual = ref.split(":")
                        cls, method = qual.split(".")
                        code = ast.parse((ROOT / path).read_text())
                        names = [n.name for c in code.body if isinstance(c, ast.ClassDef) and c.name == cls
                                 for n in c.body if isinstance(n, ast.FunctionDef)]
                        self.assertIn(method, names)
                else:
                    self.assertEqual((r["impl_status"], r["ladder_state"]), ("UNKNOWN_UNAUDITED", "MAPPED"))
                    self.assertNotIn("scoped_evidence", r)
        cov = CapabilityRegistry.load().coverage(reqs)
        self.assertEqual(cov["verified_implementation_count"], 0)
        self.assertIsNone(cov["verified_implementation_fraction"])
