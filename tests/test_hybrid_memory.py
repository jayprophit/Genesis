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


if __name__ == "__main__":
    unittest.main()
