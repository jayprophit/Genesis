import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from genesis_model.crosswalk import Crosswalk, CrosswalkError, Entry, main  # noqa: E402

FIELDS = ("bio_id", "layer", "human_component", "biological_function", "genesis_counterpart",
          "ai_technology", "fidelity_target", "mapping_class", "implementation_status",
          "evidence_level", "source")


def entry(bio_id, layer, human, counterpart, tech, fidelity="L1", cls="Functional equivalent",
          status="NOT_IMPLEMENTED", evidence="E6"):
    return dict(zip(FIELDS, (bio_id, layer, human, human, counterpart, tech, fidelity, cls, status, evidence,
                             "Chinese Robotics Platforms conversation, 2026-12-28")))


def registry(entries):
    return {
        "schema": "genesis.neurocognitive-crosswalk/v1",
        "status": "PROPOSAL_ONLY_NOT_IMPLEMENTATION_EVIDENCE",
        "evidence_levels": {"E3": "Testable scientific hypothesis", "E6": "Demonstrated technological capability",
                            "E7": "Genesis prototype implemented"},
        "mapping_classes": ["Functional equivalent", "Research equivalent", "Unmapped"],
        "fidelity_levels": {"brain": ["L0 Functional cognitive equivalents", "L1 Artificial brain-region organisation"],
                            "body": ["L0 Functional software analogues", "L2 Organ-system functional simulation"]},
        "entries": entries,
    }


SAMPLE = [
    entry("GEN-BIO-BR-CORTEX-FRONTAL-LOBE", "brain.cortex", "Frontal lobe", "Executive Intelligence Engine",
          "LLM, planning, symbolic AI"),
    entry("GEN-BIO-BR-SUBCORTICAL-HIPPOCAMPUS", "brain.subcortical", "Hippocampus", "Experiential Memory Engine",
          "Episodic store, replay"),
    entry("GEN-BIO-BR-CORTEX-OCCIPITAL-LOBE", "brain.cortex", "Occipital lobe", "Visual Cortex Engine",
          "JEPA, CNN, ViT"),
    entry("GEN-BIO-BD-HIERARCHY-DNA", "body.hierarchy", "DNA", "Versioned architectural specifications",
          "Version control", fidelity="L0"),
    entry("GEN-BIO-BR-NEURO-OPEN-QUESTION", "brain.neurochemistry", "Unknown mechanism", "No counterpart yet",
          "Research only", cls="Unmapped", status="UNMAPPED", evidence="E3"),
]


class CrosswalkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "crosswalk.json"
        self.path.write_text(json.dumps(registry(SAMPLE)))
        self.cw = Crosswalk.load(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_and_fields(self):
        self.assertEqual(self.cw.schema, "genesis.neurocognitive-crosswalk/v1")
        self.assertEqual(self.cw.status, "PROPOSAL_ONLY_NOT_IMPLEMENTATION_EVIDENCE")
        self.assertEqual(len(self.cw.entries), 5)
        self.assertIsInstance(self.cw.entries[0], Entry)
        self.assertEqual(self.cw.get("GEN-BIO-BR-CORTEX-FRONTAL-LOBE").genesis_counterpart,
                         "Executive Intelligence Engine")
        self.assertEqual(self.cw.entries[0].as_dict()["bio_id"], "GEN-BIO-BR-CORTEX-FRONTAL-LOBE")

    def test_lookup_search_layers(self):
        self.assertEqual(self.cw.layers(), ["body.hierarchy", "brain.cortex", "brain.neurochemistry",
                                            "brain.subcortical"])
        self.assertEqual(len(self.cw.by_layer("brain.cortex")), 2)
        self.assertEqual([e.human_component for e in self.cw.find("hippocampus")], ["Hippocampus"])
        self.assertEqual(self.cw.find("jepa")[0].human_component, "Occipital lobe")
        self.assertEqual(len(self.cw.by_counterpart(" hepatic ")), 0)
        self.assertEqual(self.cw.by_counterpart("Visual Cortex Engine")[0].bio_id, "GEN-BIO-BR-CORTEX-OCCIPITAL-LOBE")
        self.assertEqual(self.cw.find("   "), [])

    def test_coverage_counts_are_honest(self):
        cov = self.cw.coverage()
        self.assertEqual(cov["total"], 5)
        self.assertEqual(cov["implemented_entries"], 0)
        self.assertEqual(cov["implemented_fraction"], 0.0)
        self.assertEqual(cov["mapped_fraction"], 1.0)
        self.assertIn("proposal", cov["note"])
        self.assertEqual(cov["classes"], {"Functional equivalent": 4, "Unmapped": 1})
        self.assertEqual(len(self.cw.unmapped()), 1)

    def test_validation_rejects_bad_registries(self):
        with self.assertRaises(CrosswalkError):
            Crosswalk({"schema": "wrong"})
        bad = registry([dict(SAMPLE[0])])
        del bad["entries"][0]["genesis_counterpart"]
        with self.assertRaises(CrosswalkError):
            Crosswalk(bad)
        dup = registry([dict(SAMPLE[0]), dict(SAMPLE[0])])
        with self.assertRaises(CrosswalkError):
            Crosswalk(dup)
        badclass = registry([dict(SAMPLE[0], mapping_class="Magic")])
        with self.assertRaises(CrosswalkError):
            Crosswalk(badclass)
        badevidence = registry([dict(SAMPLE[0], evidence_level="E99")])
        with self.assertRaises(CrosswalkError):
            Crosswalk(badevidence)
        badfidelity = registry([dict(SAMPLE[0], fidelity_target="L77")])
        with self.assertRaises(CrosswalkError):
            Crosswalk(badfidelity)
        empty = registry([])
        with self.assertRaises(CrosswalkError):
            Crosswalk(empty)
        with self.assertRaises(CrosswalkError):
            Crosswalk.load(Path(self.tmp.name) / "missing.json")
        (Path(self.tmp.name) / "broken.json").write_text("{not json")
        with self.assertRaises(CrosswalkError):
            Crosswalk.load(Path(self.tmp.name) / "broken.json")

    def test_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--registry", str(self.path), "stats"])
        self.assertEqual(code, 0)
        self.assertIn("entries: 5", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--registry", str(self.path), "find", "hippocampus"])
        self.assertEqual(code, 0)
        self.assertIn("Experiential Memory Engine", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--registry", str(self.path), "layer", "brain.cortex"])
        self.assertEqual(code, 0)
        self.assertIn("Visual Cortex Engine", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--registry", str(self.path), "validate"])
        self.assertEqual(code, 0)
        self.assertIn("valid: 5 entries", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--registry", str(self.path), "layer", "nope"])
        self.assertEqual(code, 1)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--registry", str(Path(self.tmp.name) / "missing.json"), "stats"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
