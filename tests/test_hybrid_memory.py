import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.hybrid_memory import HybridGraphMemory, tokenize, embed, cosine


class HybridMemoryTests(unittest.TestCase):
    def test_tokenize_embed_deterministic_and_normalised(self):
        self.assertEqual(tokenize("Hello, Aetherius OS!"), ["hello", "aetherius", "os"])
        a = embed("aetherius memory graph", 16)
        b = embed("aetherius memory graph", 16)
        self.assertEqual(a, b)
        self.assertAlmostEqual(sum(x * x for x in a), 1.0, places=6)
        self.assertAlmostEqual(cosine(a, b), 1.0, places=6)
        with self.assertRaises(ValueError):
            embed("x", 2)

    def test_keyword_and_vector_retrieval(self):
        m = HybridGraphMemory()
        m.add("mem1", "decentralised nostr messaging with encrypted envelopes")
        m.add("mem2", "travel booking itinerary and hotel")
        m.add("mem3", "practice ledger accounting entries")
        res = m.search("nostr encrypted messaging", k=2)
        self.assertEqual(res[0]["id"], "mem1")
        self.assertGreater(res[0]["components"]["lexical"], 0.0)

    def test_graph_expansion_meets_threshold(self):
        m = HybridGraphMemory()
        m.add("hub", "governance kyc payment network identity")
        m.add("linked", "onboarding permit process")
        m.add("unrelated", "gardening tomatoes soil")
        m.link("hub", "linked", "explains")
        res = m.search("governance kyc payment", k=3)
        by_id = {x["id"]: x for x in res}
        self.assertEqual(res[0]["id"], "hub")
        self.assertGreater(by_id["linked"]["components"]["graph"], 0.0)
        self.assertEqual(by_id["unrelated"]["components"]["graph"], 0.0)

    def test_invalid_ops_and_delete_cleans_links(self):
        m = HybridGraphMemory()
        m.add("a", "alpha beta"); m.add("b", "beta gamma")
        m.link("a", "b", "ref")
        self.assertEqual(m.neighbours("a"), ["b"])
        self.assertEqual(m.stats()["edges"], 1)
        with self.assertRaises(ValueError):
            m.add("a", "duplicate")
        with self.assertRaises(ValueError):
            m.link("a", "a", "self")
        with self.assertRaises(ValueError):
            m.link("a", "missing", "ref")
        m.delete("b")
        self.assertEqual(m.stats()["edges"], 0)
        self.assertNotIn("b", [r["id"] for r in m.search("gamma", 5)])

    def test_weight_validation_and_deterministic_tie(self):
        m = HybridGraphMemory()
        m.add("b", "same text"); m.add("a", "same text")
        res = m.search("same text", 2)
        self.assertEqual([r["id"] for r in res], ["a", "b"])
        with self.assertRaises(ValueError):
            m.search("x", 1, 0.5, 0.5, 0.5)


class HybridRecallIntegrityTests(unittest.TestCase):
    def test_add_and_records_are_detached_from_stored_index(self):
        m = HybridGraphMemory()
        original = ["original-tag"]
        a = m.add("a", "authoritative source text", original, 2)
        m.add("b", "linked information")
        m.link("a", "b", "supports")
        before = m.search("authoritative source text")
        original.append("outside")
        a.text = "fabricated replacement"
        a.vector[:] = [100.0] * m.dim
        a.tokens.append("fabricated")
        a.tags.append("modified")
        records = m.records
        records["a"].links["supports"].clear()
        records["a"].importance = 10
        records.clear()
        self.assertEqual(m.search("authoritative source text"), before)
        self.assertEqual(m.records["a"].text, "authoritative source text")
        self.assertEqual(m.records["a"].tags, ["original-tag"])
        self.assertEqual(m.neighbours("a"), ["b"])

    def test_one_hop_snapshot_prevents_score_cascade(self):
        m = HybridGraphMemory()
        m.add("a", "unique query seed", importance=0)
        m.add("b", "orthogonal content", importance=0)
        m.add("c", "unrelated content", importance=0)
        m.link("a", "b", "first")
        m.link("b", "c", "second")
        hits = {r["id"]: r for r in m.search("unique query seed", alpha=0, beta=1, gamma=0)}
        self.assertGreater(hits["b"]["components"]["graph"], 0)
        self.assertEqual(hits["c"]["components"]["graph"], 0)
        self.assertEqual(hits["c"]["score"], 0)

    def test_aggregate_graph_bonus_capped_even_with_many_seed_links(self):
        m = HybridGraphMemory()
        m.add("target", "unrelated", importance=0)
        for i in range(10):
            rid = "seed-%02d" % i
            m.add(rid, "matching query", importance=0)
            m.link(rid, "target", "supports")
            m.link(rid, "target", "also-supports")
        hits = {r["id"]: r for r in m.search("matching query", k=11, alpha=0, beta=1, gamma=0)}
        self.assertLessEqual(hits["target"]["components"]["graph"], 0.2)
        self.assertLessEqual(hits["target"]["score"], 0.2)

    def test_strict_finite_typed_parameters_fail_before_mutation(self):
        m = HybridGraphMemory()
        for dim in (True, 4.5, float("nan"), 0):
            with self.subTest(dim=dim), self.assertRaises(ValueError):
                HybridGraphMemory(dim)
        for importance in (True, float("nan"), float("inf"), "1", 11):
            with self.subTest(importance=importance), self.assertRaises(ValueError):
                m.add("bad", "content", importance=importance)
        for tags in ("tag", {}, ["good", 2], [""]):
            with self.subTest(tags=tags), self.assertRaises(ValueError):
                m.add("bad", "content", tags=tags)
        with self.assertRaises(ValueError):
            m.add("bad", chr(0xD800))
        self.assertEqual(m.stats()["records"], 0)
        m.add("good", "relevant content")
        for k in (True, 1.5, 0):
            with self.subTest(k=k), self.assertRaises(ValueError):
                m.search("relevant", k=k)
        for weights in ((float("nan"), 0, 0), (True, 0, 0), (float("inf"), 0, 0),
                        ("1", 0, 0), (-1, 1, 1)):
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                m.search("relevant", alpha=weights[0], beta=weights[1], gamma=weights[2])


class RuntimeGraphBoundaryTests(unittest.TestCase):
    def test_invalid_graph_metadata_does_not_insert_layered_record(self):
        import tempfile
        from genesis_model.runtime import GenesisRuntime
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            try:
                for tags in (42, ["valid", 2], "unsafe tag", [""]):
                    with self.subTest(tags=tags), self.assertRaises(ValueError):
                        rt.ingest("must not insert", source="fixture", tags=tags)
                self.assertEqual(rt.memory.stats(), {})
                self.assertEqual(rt.graph.stats()["records"], 0)
            finally:
                rt.close()

    def test_generated_ids_advance_and_graph_confidence_matches_durable_record(self):
        import tempfile
        from genesis_model.runtime import GenesisRuntime
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            try:
                for bad_id in ("g-0", "g-0000000000000", "g-1000000000000"):
                    with self.subTest(record_id=bad_id), self.assertRaises(ValueError):
                        rt.ingest("invalid numeric graph id", source="fixture", record_id=bad_id)
                self.assertEqual(rt.memory.stats(), {})
                first = rt.ingest(" padded observation ", source="fixture", confidence=0.2,
                                  record_id="g-0010")
                second = rt.ingest("padded observation", source="fixture", confidence=1.0)
                self.assertEqual(second["graph_id"], "g-0011")
                self.assertEqual(first["memory_id"], second["memory_id"])
                rec = rt.graph.records[second["graph_id"]]
                self.assertEqual(rec.text, rt.memory.get(second["memory_id"]).content)
                self.assertEqual(rec.importance, 2.0)
                rt.graph.delete(second["graph_id"])
                third = rt.ingest("new content", source="fixture")
                self.assertEqual(third["graph_id"], "g-0012")
            finally:
                rt.close()


    def test_graph_sequence_survives_reopen_after_deleted_latest_id(self):
        import tempfile
        from pathlib import Path
        import json
        from genesis_model.runtime import GenesisRuntime
        with tempfile.TemporaryDirectory() as td:
            rt = GenesisRuntime(td)
            first = rt.ingest("original observation", source="fixture")
            rt.graph.delete(first["graph_id"])
            rt.close()
            payload = json.loads((Path(td) / "graph_memory.json").read_text())
            self.assertEqual(payload["highwater"], 1)
            reopened = GenesisRuntime(td)
            try:
                with self.assertRaises(ValueError):
                    reopened.ingest("must not reassign retired id", source="fixture", record_id=first["graph_id"])
                self.assertEqual(reopened.memory.stats(), {"L0":1})
                second = reopened.ingest("new observation", source="fixture")
                self.assertEqual(second["graph_id"], "g-0002")
            finally:
                reopened.close()

    def test_legacy_graph_restores_and_malformed_highwater_refuses(self):
        import tempfile
        from pathlib import Path
        import json
        from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "graph_memory.json"
            payload = {"schema":"genesis.graph_memory/1", "records":[
                {"id":"g-0042","text":"legacy", "tags":[], "importance":1}], "links":[]}
            path.write_text(json.dumps(payload))
            rt = GenesisRuntime(td)
            try:
                self.assertEqual(rt.ingest("new observation", source="fixture")["graph_id"], "g-0043")
            finally:
                rt.close()
            saved = json.loads(path.read_text())
            for bad in (True, -1, 41, 10**12):
                path.write_text(json.dumps({**saved, "highwater":bad}))
                with self.subTest(highwater=bad), self.assertRaises(RuntimeIntegrationError):
                    GenesisRuntime(td)


if __name__ == "__main__":
    unittest.main()
