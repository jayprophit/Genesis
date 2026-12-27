import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.memory_layers import LayeredMemoryStore, MemoryError


class MemoryLayerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.store = LayeredMemoryStore(self.tmp.name)

    def tearDown(self):
        self.store.close()
        Path(self.tmp.name).unlink(missing_ok=True)

    def test_add_dedupe_and_durability(self):
        a = self.store.add("Water boils at 100 C at 1 atm", source="handbook", kind="fact", confidence=0.9, layer="L0")
        b = self.store.add("Water boils at 100 C at 1 atm", source="handbook", kind="fact", layer="L0")
        self.assertEqual(a.id, b.id)
        self.store.close()
        reopened = LayeredMemoryStore(self.tmp.name)
        self.assertEqual(reopened.get(a.id).content, a.content)
        self.assertTrue(any(x["action"] == "duplicate_ignored" for x in reopened.audit_log(a.id)))
        reopened.close()
        self.store = LayeredMemoryStore(self.tmp.name)

    def test_gated_transitions(self):
        item = self.store.add("observed event", source="sensor", kind="event", confidence=0.8)
        with self.assertRaises(MemoryError):
            self.store.promote(item.id, "L4")  # L0->L4 not allowed
        item = self.store.promote(item.id, "L1")
        item = self.store.promote(item.id, "L3")
        with self.assertRaises(MemoryError):
            self.store.promote(item.id, "L4")  # event without evidence/kind fact
        item = self.store.promote(item.id, "L4", evidence=["exp-1"])
        self.assertEqual(item.layer, "L4")
        with self.assertRaises(MemoryError):
            self.store.promote(item.id, "L5", tested=False)
        item = self.store.promote(item.id, "L5", tested=True)
        with self.assertRaises(MemoryError):
            self.store.promote(item.id, "L6", approved=False)
        item = self.store.promote(item.id, "L6", approved=True)
        item = self.store.promote(item.id, "L7")
        self.assertEqual(item.layer, "L7")

    def test_conflict_resolution_and_bitemporal(self):
        a = self.store.add("claim A", source="doc1", key="k1", confidence=0.7, valid_from="2025-01-01", valid_to="2026-01-01")
        b = self.store.add("claim B", source="doc2", key="k1", confidence=0.9, valid_from="2026-01-01")
        self.assertEqual(len(self.store.conflicts("k1")), 2)
        self.assertEqual([x.id for x in self.store.bitemporal_at("2025-06-01")], [a.id])
        losers = self.store.resolve_conflict("k1", b.id)
        self.assertEqual(losers, [a.id])
        self.assertEqual([x.id for x in self.store.conflicts("k1")], [b.id])

    def test_user_delete_and_audit(self):
        item = self.store.add("private", source="camera", layer="L0", kind="sensory")
        self.store.delete_item(item.id)
        with self.assertRaises(MemoryError):
            self.store.get(item.id)
        self.assertTrue(any(x["action"] == "deleted_user_request" for x in self.store.audit_log(item.id)))


if __name__ == "__main__":
    unittest.main()
