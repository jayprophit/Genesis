import io, json, sys, unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from genesis_model.capability_registry import (CapabilityRegistry, RegistryError, LADDER, main)  # noqa: E402

REG_PATH = ROOT / "registry" / "CAPABILITY_REGISTRY.json"


def fixture():
    base = {"schema": "genesis.capability-registry/v1", "status": "PROPOSAL_ONLY_NOT_IMPLEMENTATION_EVIDENCE",
            "conceptual_sections_reported": 378, "ladder": list(LADDER)}
    base.update({
        "parts": [{"id": "PART-III", "title": "Agency", "sections": "45-68", "status": "DRAFTED"},
                   {"id": "PART-XII", "title": "Readiness", "sections": "355-378", "status": "DRAFTED"}],
        "engines": [{"id": "ENG-01", "responsibility": "State engine", "status": "PROPOSED"}],
        "streams": [{"id": "P0", "stream": "Registry"}],
        "batches": [{"id": "BATCH-01", "objective": "x", "state": "PUBLISHED"},
                    {"id": "BATCH-03", "objective": "extract", "state": "READY"}],
    })
    return base


class CapabilityRegistryTests(unittest.TestCase):
    def test_repo_registry_loads_and_validates(self):
        reg = CapabilityRegistry.load(REG_PATH)
        self.assertEqual(len(reg.parts), 12)
        self.assertEqual(len(reg.engines), 17)
        self.assertEqual(len(reg.streams), 10)
        self.assertEqual(reg.ladder, LADDER)
        self.assertEqual(len(reg.information_categories), 14)
        self.assertEqual(reg.reported_sections, 378)
        self.assertEqual(reg.part("PART-IV")["sections"], "69-97")
        self.assertEqual(reg.engines_by_status("PARTIAL"), [])
        self.assertEqual(reg.next_batch()["id"], "BATCH-03")
        self.assertEqual(len(reg.batches_by_state("PUBLISHED")), 2)

    def test_coverage_is_honest(self):
        cov = CapabilityRegistry.load(REG_PATH).coverage()
        self.assertEqual(cov["parts_drafted"], 12)
        self.assertEqual(cov["conceptual_drafted_fraction"], 1.0)
        self.assertEqual(cov["conceptual_sections_reported"], 378)
        self.assertEqual(cov["implemented_fraction"], 0.0)
        self.assertEqual(cov["engines_total"], 17)
        self.assertIn("no entry has audited implementation evidence", cov["note"])

    def test_find_and_link_to_crosswalk(self):
        reg = CapabilityRegistry.load(REG_PATH)
        self.assertTrue(reg.find("acupuncture")["parts"])
        self.assertTrue(reg.find("unknown mechanism")["engines"])
        rep = reg.link_report()
        self.assertEqual(rep["layers_unknown"], [])
        self.assertGreaterEqual(rep["linked_count"], 5)
        partial = reg.link_report(["cognitive.memory"])
        self.assertTrue(partial["layers_unknown"])
        self.assertIn("cognitive.memory", rep["layers_referenced"])

    def test_validation_rejects_bad_registries(self):
        with self.assertRaises(RegistryError):
            CapabilityRegistry({"schema": "nope"})
        bad = fixture(); del bad["engines"]
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        bad = fixture(); bad["ladder"] = LADDER[:-1]
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        bad = fixture(); bad["parts"][1]["id"] = "PART-III"
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        bad = fixture(); bad["parts"][0]["status"] = "DONE"
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        bad = fixture(); bad["engines"][0]["status"] = "DONE"
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        bad = fixture(); bad["engines"][0]["stream"] = "P9"
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        bad = fixture(); bad["batches"][0]["state"] = "FINISHED"
        with self.assertRaises(RegistryError):
            CapabilityRegistry(bad)
        with self.assertRaises(RegistryError):
            CapabilityRegistry.load(ROOT / "registry" / "missing.json")

    def test_cli(self):
        for args, expect in ((["stats"], "implemented: 0.0%"), (["validate"], "valid: 12 parts"),
                             (["parts"], "PART-XI"), (["engines"], "ENG-17"),
                             (["streams"], "P9"), (["batches"], "BATCH-03"),
                             (["next"], "BATCH-03"), (["find", "acupuncture"], "hit(s)")):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["--registry", str(REG_PATH)] + args)
            self.assertEqual(code, 0, args)
            self.assertIn(expect, buf.getvalue(), args)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--registry", str(ROOT / "nope.json"), "stats"]), 2)


if __name__ == "__main__":
    unittest.main()
