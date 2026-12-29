import sys, unittest, tempfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.hive_knowledge import KnowledgeGraphStore, stable_node_id, stable_edge_id


class HiveKnowledgeTests(unittest.TestCase):
    def test_stable_ids_and_idempotent_upsert(self):
        self.assertEqual(stable_node_id("note", "a.md"), stable_node_id("note", "a.md"))
        self.assertNotEqual(stable_node_id("note", "a.md"), stable_node_id("symbol", "a.md"))
        s = KnowledgeGraphStore()
        n1 = s.upsert_node("note", "a.md", "First", {"v": 1})
        n2 = s.upsert_node("note", "a.md", "Updated", {"v": 2})
        self.assertEqual(n1, n2)
        self.assertEqual(s.stats()["nodes"], 1)
        self.assertEqual(s.node(n1)["label"], "Updated")
        self.assertEqual(s.node(n1)["properties"], {"v": 2})
        with self.assertRaises(ValueError):
            stable_node_id("", "x")

    def test_build_trace_tracks_build_stage_outputs_and_evidence(self):
        s = KnowledgeGraphStore()
        r = s.record_build_trace("build-42", "train", artifacts=[{"id": "model.bin", "bytes": 100}],
                                 model_outputs=[{"id": "out-1", "digest": "abc"}],
                                 evidence=[{"id": "test-log", "path": "tests.log"}])
        self.assertEqual(s.stats()["trace_events"], 1)
        outs = s.neighbors(r["stage_node"], "generated")
        self.assertEqual(len(outs), 1)
        derived = s.neighbors(outs[0]["dst"], "derived_from")
        self.assertEqual(len(derived), 1)
        self.assertEqual(derived[0]["neighbor_key"], "model.bin")
        sup = s.neighbors(r["stage_node"], "supported_by")
        self.assertEqual(sup[0]["neighbor_key"], "test-log")

    def test_obsidian_vault_ingest_links_and_tags(self):
        with tempfile.TemporaryDirectory() as td:
            v = Path(td)
            (v / "Daily").mkdir()
            (v / "Alpha.md").write_text("---\ntitle: Alpha Note\ntags: [genesis, memory]\n---\nSee [[Beta]] and [[Missing]].\n")
            (v / "Daily" / "Beta.md").write_text("Links back to [[Alpha]].\n")
            s = KnowledgeGraphStore()
            res = s.ingest_obsidian_vault(v)
            self.assertEqual(res["notes"], 2)
            alpha = s.find_node("note", "Alpha.md")
            self.assertEqual(alpha["label"], "Alpha Note")
            links = {e["neighbor_key"] for e in s.neighbors(alpha["id"], "links_to")}
            self.assertEqual(links, {"Daily/Beta.md", "unresolved:Missing"})
            self.assertEqual(len(s.neighbors(alpha["id"], "tagged")), 2)
            before = s.stats()
            s.ingest_obsidian_vault(v)
            self.assertEqual(s.stats(), before)

    def test_graphify_ingest_creates_symbols_and_typed_edges(self):
        with tempfile.TemporaryDirectory() as td:
            gp = Path(td) / "graph.json"
            gp.write_text(json.dumps({
                "nodes": [{"id": "n1", "label": "Alpha", "source_file": "a.py"}, {"id": "n2", "label": "Beta"}],
                "links": [{"source": "n1", "target": "n2", "relation": "calls", "weight": 2.0},
                          {"source": "n2", "target": "n3", "relation": "contains"}],
            }))
            s = KnowledgeGraphStore()
            res = s.ingest_graphify(gp)
            self.assertEqual(res["nodes_seen"], 2)
            self.assertEqual(res["links_seen"], 2)
            n1 = s.find_node("symbol", "n1")
            calls = s.neighbors(n1["id"], "calls")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["weight"], 2.0)
            self.assertIsNotNone(s.find_node("symbol", "n3"))

    def test_trace_failure_leaves_no_partial_graph(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "knowledge.db"
            s = KnowledgeGraphStore(path)
            old = s.record_build_trace("old", "stage", artifacts=[{"id": "artifact", "v": 1}])
            before = s.stats()
            with self.assertRaises(ValueError):
                s.record_build_trace("new", "stage", artifacts=[{"id": "artifact", "v": 2}, {}])
            self.assertEqual(s.stats(), before)
            self.assertEqual(s.node(old["artifacts"][0])["properties"]["v"], 1)
            s.close()
            with self.subTest("persisted rollback"):
                s = KnowledgeGraphStore(path)
                self.assertEqual(s.stats(), before)
                self.assertEqual(s.node(old["artifacts"][0])["properties"]["v"], 1)
                s.close()

    def test_legacy_delimiter_collisions_cannot_overwrite(self):
        s = KnowledgeGraphStore()
        self.addCleanup(s.close)
        n = s.upsert_node("kind|key", "value", properties={"original": True})
        with self.assertRaises(ValueError):
            s.upsert_node("kind", "key|value", properties={"original": False})
        self.assertEqual(s.node(n)["properties"], {"original": True})
        s.record_build_trace("build:stage", "other")
        before = s.stats()
        with self.assertRaises(ValueError):
            s.record_build_trace("build", "stage:other")
        self.assertEqual(s.stats(), before)

    def test_graphify_does_not_erase_explicit_symbols_or_zero_weight(self):
        with tempfile.TemporaryDirectory() as td:
            gp = Path(td) / "graph.json"
            gp.write_text(json.dumps({"nodes": [{"id": "a", "label": "Alpha", "source_file": "a.py"}],
                                      "links": [{"source": "a", "target": "missing", "weight": 0}]}))
            s = KnowledgeGraphStore()
            self.addCleanup(s.close)
            s.ingest_graphify(gp)
            a = s.find_node("symbol", "a")
            self.assertEqual(a["label"], "Alpha")
            self.assertEqual(a["properties"]["source_file"], "a.py")
            self.assertEqual(s.neighbors(a["id"])[0]["weight"], 0)
            self.assertEqual(s.find_node("symbol", "missing")["properties"], {"auto_created": True})

    def test_invalid_graphify_rolls_back_and_rejects_nonfinite_weights(self):
        with tempfile.TemporaryDirectory() as td:
            gp = Path(td) / "graph.json"
            s = KnowledgeGraphStore()
            self.addCleanup(s.close)
            a = s.upsert_node("symbol", "a", "Original")
            before = s.stats()
            for weight in (-1, float("inf"), float("nan"), True, "2"):
                gp.write_text(json.dumps({"nodes": [{"id": "a", "label": "Changed"}],
                                          "links": [{"source": "a", "target": "b", "weight": weight}]}))
                with self.subTest(weight=weight):
                    with self.assertRaises(ValueError):
                        s.ingest_graphify(gp)
                    self.assertEqual(s.stats(), before)
                    self.assertEqual(s.node(a)["label"], "Original")

    def test_neighbors_validation_and_file_backed_store(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "sub" / "knowledge.db"
            s = KnowledgeGraphStore(db); a = s.upsert_node("note", "a"); b = s.upsert_node("note", "b"); s.close()
            s2 = KnowledgeGraphStore(db)
            self.assertEqual(s2.node(a)["key"], "a")
            self.assertEqual(s2.neighbors(a), [])
            with self.assertRaises(ValueError):
                s2.add_edge(a, "gn_missing", "links_to")
            with self.assertRaises(ValueError):
                s2.add_edge(a, b, "links_to", weight=-1)
            with self.assertRaises(ValueError):
                s2.record_build_trace("", "stage")
            s2.close()
            with self.assertRaises(ValueError):
                KnowledgeGraphStore().ingest_obsidian_vault("/nonexistent/vault/path")
            with self.assertRaises(ValueError):
                s2.ingest_obsidian_vault("/nonexistent/vault/path")


if __name__ == "__main__":
    unittest.main()
