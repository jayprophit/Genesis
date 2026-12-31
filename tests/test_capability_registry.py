import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from genesis_model.capability_registry import (CapabilityRegistry, RegistryError, LADDER, main,  # noqa: E402
                                               load_requirement_shards, validate_shard)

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
        self.assertEqual([b["id"] for b in reg.batches_by_state("PUBLISHED")], ["BATCH-02"])
        self.assertEqual([b["id"] for b in reg.batches_by_state("COMPLETE")], ["BATCH-01"])
        ids = [b["id"] for b in reg.queue]
        self.assertIn("BATCH-02A", ids)
        self.assertIn("BATCH-09", ids)

    def test_coverage_is_honest(self):
        cov = CapabilityRegistry.load(REG_PATH).coverage()
        self.assertEqual(cov["parts_drafted"], 12)
        self.assertEqual(cov["conceptual_drafted_fraction"], 1.0)
        self.assertEqual(cov["conceptual_sections_reported"], 378)
        self.assertIsNone(cov["verified_implementation_fraction"])
        self.assertEqual(cov["actual_implementation_coverage"], "UNKNOWN_UNAUDITED")
        self.assertEqual(cov["parts_drafted"], 12)
        self.assertEqual(cov["engines_total"], 17)
        self.assertIn("0 verified does not mean 0 implemented", cov["note"])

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

    def test_coverage_does_not_promote_unaudited_or_research_claims(self):
        reqs = [
            {"req_type": "capability", "audited": True, "impl_status": "IMPLEMENTED",
             "ladder_state": "INDEPENDENTLY_VERIFIED"},
            {"req_type": "capability", "audited": False, "impl_status": "IMPLEMENTED",
             "ladder_state": "PRODUCTION_QUALIFIED"},
            {"req_type": "capability", "audited": True, "impl_status": "PARTIAL",
             "ladder_state": "INDEPENDENTLY_VERIFIED"},
            {"req_type": "research", "audited": True, "impl_status": "IMPLEMENTED",
             "ladder_state": "INDEPENDENTLY_VERIFIED"},
        ]
        cov = CapabilityRegistry(fixture()).coverage(reqs)
        self.assertEqual(cov["audited_requirements"], 3)
        self.assertEqual(cov["audited_engineering_requirements"], 2)
        self.assertEqual(cov["verified_implementation_count"], 1)
        self.assertEqual(cov["verified_implementation_fraction"], 0.5)
        self.assertEqual(cov["verification_basis"], "REGISTRY_STATUS_ONLY_NOT_INDEPENDENT_PROOF")
        self.assertEqual(cov["actual_implementation_coverage"], "UNKNOWN_UNAUDITED")

    def test_validate_cli_checks_selected_shards_not_only_catalogue(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "catalogue.json"
            path.write_text(json.dumps(fixture()))
            shards = path.parent / "requirements"
            shards.mkdir()
            (shards / "shard-0001.json").write_text("{bad json")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--registry", str(path), "validate"]), 2)

    def test_cli(self):
        for args, expect in ((["stats"], "actual implementation coverage: UNKNOWN_UNAUDITED"), (["validate"], "valid: 12 parts"),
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

    def test_section46_recovered_requirements_are_proposals_with_valid_dependencies(self):
        reqs = load_requirement_shards()
        sec46 = [r for r in reqs if r["source_section"] == 46]
        self.assertEqual([r["req_id"] for r in sec46],
                         ["GEN-REQ-0046-%02d" % i for i in range(1, 10)])
        scoped = {"GEN-REQ-0046-%02d" % i for i in (1, 2, 3, 6)}
        for r in sec46:
            self.assertFalse(r.get("audited"))
            if r["req_id"] in scoped:
                self.assertEqual((r["impl_status"], r["ladder_state"]), ("PARTIAL", "TESTED"))
                self.assertEqual(r["scoped_evidence"]["classification"], "BENIGN_VIRTUAL_CARD_FIXTURE_ONLY")
                self.assertFalse(r["scoped_evidence"]["independent_acceptance"])
                self.assertTrue(r["scoped_evidence"]["limitations"])
            else:
                self.assertEqual((r["impl_status"], r["ladder_state"]), ("UNKNOWN_UNAUDITED", "MAPPED"))
        ids = {r["req_id"] for r in reqs}
        self.assertTrue(all(d in ids and d != r["req_id"] for r in sec46 for d in r["dependencies"]))
        # More than presence: the whole dependency graph must be acyclic.
        graph = {r["req_id"]: r["dependencies"] for r in reqs}
        visited, active = set(), set()
        def visit(rid):
            self.assertNotIn(rid, active)
            if rid in visited:
                return
            active.add(rid)
            for dep in graph[rid]:
                visit(dep)
            active.remove(rid)
            visited.add(rid)
        for rid in graph:
            visit(rid)
        self.assertEqual(CapabilityRegistry.load(REG_PATH).coverage(sec46)["verified_implementation_count"], 0)

    def test_section50_behaviour_mappings_keep_interpretation_constraint(self):
        rows = {r["req_id"]: r for r in load_requirement_shards() if r["source_section"] == 50}
        guard = "GEN-REQ-0050-24"
        self.assertEqual(rows[guard]["req_type"], "constraint")
        for number in range(1, 24):
            row = rows[f"GEN-REQ-0050-{number:02d}"]
            self.assertEqual(row["req_type"], "capability")
            self.assertIn(guard, row["dependencies"], row["name"])
        self.assertEqual(len({r["acceptance"] for r in rows.values()}), len(rows))

    def test_shards_load_cross_validate_and_count(self):
        reqs = load_requirement_shards()
        self.assertGreaterEqual(len(reqs), 21)
        ids = [r["req_id"] for r in reqs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(r["acceptance"] for r in reqs))
        reg = CapabilityRegistry.load(REG_PATH)
        cov = reg.coverage(reqs)
        self.assertEqual(cov["known_atomic_requirements"], len(reqs))
        audited = [r for r in reqs if r.get("audited") is True and r["req_type"] != "research"]
        verified = sum(r["impl_status"] == "IMPLEMENTED" and
                       r["ladder_state"] in {"INDEPENDENTLY_VERIFIED", "PRODUCTION_QUALIFIED"}
                       for r in audited)
        self.assertEqual(cov["audited_engineering_requirements"], len(audited))
        self.assertIs(type(cov["verified_implementation_count"]), int)
        self.assertEqual(cov["verified_implementation_count"], verified)
        self.assertEqual(cov["verified_implementation_fraction"],
                         round(verified / len(audited), 4) if audited else None)
        sec45 = [r for r in reqs if r["source_section"] == 45]
        self.assertEqual(len(sec45), 21)
        with self.assertRaises(RegistryError):
            validate_shard({"schema": "genesis.requirement-shard/v1", "requirements": []})
        with self.assertRaises(RegistryError):
            validate_shard({"schema": "genesis.requirement-shard/v1",
                            "requirements": [dict(reqs[0], acceptance="")]})
        with self.assertRaises(RegistryError):
            validate_shard({"schema": "genesis.requirement-shard/v1", "requirements": [reqs[0], reqs[0]]})
        with self.assertRaises(RegistryError):
            validate_shard({"schema": "genesis.requirement-shard/v1", "requirements": [reqs[0]]}, known_ids={reqs[0]["req_id"]})
        with self.assertRaises(RegistryError):
            validate_shard({"schema": "genesis.requirement-shard/v1",
                            "requirements": [dict(reqs[0], ladder_state="DONE")]})


if __name__ == "__main__":
    unittest.main()
