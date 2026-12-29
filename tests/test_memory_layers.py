import sys, tempfile, unittest
import sqlite3
import threading
from unittest.mock import patch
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

    def test_failed_audit_does_not_leave_pending_memory_mutations(self):
        self.store.conn.execute("""CREATE TRIGGER reject_added_audit BEFORE INSERT ON memory_audit
            WHEN NEW.action='added' BEGIN SELECT RAISE(ABORT,'synthetic audit failure'); END""")
        self.store.conn.commit()
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.add("failed synthetic item", source="fixture", item_id="failed")
        self.assertFalse(self.store.conn.in_transaction)
        self.assertEqual(self.store.stats(), {})
        self.store.conn.execute("DROP TRIGGER reject_added_audit")
        self.store.conn.commit()
        self.store.add("succeed", source="fixture", item_id="good")
        other = LayeredMemoryStore(self.tmp.name)
        try:
            self.assertEqual(other.stats(), {"L0": 1})
            with self.assertRaises(MemoryError):
                other.get("failed")
        finally:
            other.close()

    def test_audited_promotion_rollback_preserves_previous_version(self):
        item = self.store.add("claim", source="fixture", layer="L3")
        with patch.object(self.store, "_audit", side_effect=RuntimeError("synthetic audit failure")):
            with self.assertRaises(RuntimeError):
                self.store.promote(item.id, "L4", evidence=["receipt"])
        self.assertFalse(self.store.conn.in_transaction)
        kept = self.store.get(item.id)
        self.assertEqual((kept.layer, kept.version, kept.evidence), ("L3", 1, []))

    def test_conflict_and_delete_audit_failure_rolls_back(self):
        first = self.store.add("first", source="fixture", key="k")
        second = self.store.add("second", source="fixture", key="k")
        with patch.object(self.store, "_audit", side_effect=RuntimeError("synthetic audit failure")):
            with self.assertRaises(RuntimeError):
                self.store.resolve_conflict("k", first.id)
            self.assertFalse(self.store.conn.in_transaction)
            self.assertIsNone(self.store.get(second.id).superseded_by)
            with self.assertRaises(RuntimeError):
                self.store.delete_item(first.id)
            self.assertFalse(self.store.conn.in_transaction)
            self.assertEqual(self.store.get(first.id).version, 1)
        self.assertEqual({item.id for item in self.store.conflicts("k")}, {first.id, second.id})

    def test_caller_owned_raw_transaction_is_not_committed_or_rolled_back(self):
        self.store.conn.execute("BEGIN")
        self.store.conn.execute("INSERT INTO memory_audit(item_id,action,detail,at) VALUES(?,?,?,?)",
                                ("fixture", "raw", "fixture", "2026-01-01"))
        try:
            with self.assertRaises(MemoryError):
                self.store.add("should not commit", source="fixture")
            self.assertTrue(self.store.conn.in_transaction)
            self.assertEqual(len(self.store.audit_log()), 1)
        finally:
            self.store.conn.rollback()
        self.assertEqual(self.store.audit_log(), [])
        self.assertEqual(self.store.stats(), {})

    def test_cross_connection_edit_cannot_overwrite_promoted_evidence(self):
        item = self.store.add("claim", source="fixture", layer="L3", evidence=["initial"])
        first_read = threading.Event()
        second_started = threading.Event()
        second_done = threading.Event()
        errors = []
        def edit():
            local = LayeredMemoryStore(self.tmp.name)
            try:
                original = local.get
                def pause_read(iid):
                    result = original(iid)
                    if not first_read.is_set():
                        first_read.set()
                        if not second_started.wait(2):
                            raise RuntimeError("other writer failed to start")
                        second_done.wait(0.25)
                    return result
                with patch.object(local, "get", side_effect=pause_read):
                    local.update_fields(item.id, evidence=["edited"])
            except BaseException as exc:
                errors.append(exc)
            finally:
                local.close()
        def promote():
            local = LayeredMemoryStore(self.tmp.name)
            try:
                if not first_read.wait(2):
                    raise RuntimeError("first writer failed to read")
                second_started.set()
                local.promote(item.id, "L4", evidence=["promotion-proof"])
            except BaseException as exc:
                errors.append(exc)
            finally:
                second_done.set()
                local.close()
        left = threading.Thread(target=edit)
        right = threading.Thread(target=promote)
        left.start(); right.start()
        left.join(7); right.join(7)
        self.assertFalse(left.is_alive() or right.is_alive())
        self.assertEqual(errors, [])
        retained = self.store.get(item.id)
        self.assertEqual((retained.layer, retained.version), ("L4", 3))
        self.assertEqual(retained.evidence, ["edited", "promotion-proof"])

    def test_valid_time_rejects_invalid_dates_and_empty_boundaries(self):
        for value in ("2026-02-30", "2026-1-02", "2026-01-01T25:00:00Z",
                      "2026-01-01T00:00:00+00:00", "", True):
            with self.subTest(value=value), self.assertRaises(MemoryError):
                self.store.add("invalid", source="fixture", valid_from=value)
            with self.subTest(query=value), self.assertRaises(MemoryError):
                self.store.bitemporal_at(value)
        with self.assertRaises(MemoryError):
            self.store.add("zero duration", source="fixture", valid_from="2026-01-01",
                           valid_to="2026-01-01T00:00:00Z")
        self.assertEqual(self.store.stats(), {})

    def test_date_only_and_utc_midnight_are_same_event_time(self):
        a = self.store.add("start", source="fixture", valid_from="2026-01-01T00:00:00Z")
        b = self.store.add("end", source="fixture", valid_to="2026-01-01T00:00:00Z")
        self.assertEqual({x.id for x in self.store.bitemporal_at("2026-01-01")}, {a.id})
        self.assertEqual({x.id for x in self.store.bitemporal_at("2026-01-01T00:00:00Z")}, {a.id})
        with self.assertRaises(MemoryError):
            self.store.update_fields(b.id, valid_from="2026-01-01")
        self.assertIsNone(self.store.get(b.id).valid_from)

    def test_invalid_persisted_date_refused_even_if_query_would_filter_it(self):
        item = self.store.add("claim", source="fixture")
        self.store.conn.execute("UPDATE memory_items SET valid_from=? WHERE id=?", ("zz-invalid", item.id))
        self.store.conn.commit()
        with self.assertRaises(MemoryError):
            self.store.get(item.id)
        with self.assertRaises(MemoryError):
            self.store.bitemporal_at("2026-01-01")

    def test_user_delete_and_audit(self):
        item = self.store.add("private", source="camera", layer="L0", kind="sensory")
        self.store.delete_item(item.id)
        with self.assertRaises(MemoryError):
            self.store.get(item.id)
        self.assertTrue(any(x["action"] == "deleted_user_request" for x in self.store.audit_log(item.id)))


if __name__ == "__main__":
    unittest.main()
