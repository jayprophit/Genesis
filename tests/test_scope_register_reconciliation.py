"""Reconciliation of the historical SCOPE-REC-001 blocker (Stage 40).

Verifies that registry/SCOPE_REGISTER.json records the recovered source bytes while the
historical blocked status is preserved (not erased), that the linked source digests match
the files on disk, and that exhaustive conversation coverage is still recorded as unverified.
"""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENESIS_PUBLISHED_COMMIT = "9ff0b2316be513303b1a02f58269b8c18c03c9a4"


def read(p):
    return json.loads((ROOT / p).read_text())


class ScopeRegisterReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.reg = read("registry/SCOPE_REGISTER.json")
        self.blocker = self.reg["recovery_blockers"][0]

    def test_blocker_reconciled_with_history_preserved(self):
        b = self.blocker
        self.assertEqual(b["id"], "SCOPE-REC-001")
        self.assertEqual(b["status"], "source_bytes_recovered_canonical_published_candidate_mapped")
        self.assertEqual(b["previous_status"], "blocked_missing_artifact")
        self.assertEqual(b["history"][0]["status"], "blocked_missing_artifact")
        self.assertNotEqual([x["status"] for x in b["history"]], [b["status"]])
        self.assertFalse(b["independent_acceptance"])

    def test_existing_reconciliation_fields_preserved(self):
        b = self.blocker
        self.assertIn(GENESIS_PUBLISHED_COMMIT, b["evidence"])
        self.assertEqual(b["remaining_task"], "TASK-SCOPE-ATOMIC")
        hsr = self.reg["historical_scope_recovery"]
        self.assertEqual(hsr["status"], "source_bytes_recovered_canonical_published_candidate_mapped")
        self.assertEqual(hsr["sections_total"], 145)

    def test_linked_source_digests_match_files_on_disk(self):
        refs = self.blocker["evidence_refs"]
        for key in ("master_handoff", "low_bit_handoff", "section_index"):
            raw = (ROOT / refs[key]["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), refs[key]["sha256"], key)
            if "bytes" in refs[key]:
                self.assertEqual(len(raw), refs[key]["bytes"], key)

    def test_section_index_still_covers_145_sections(self):
        idx = read("docs/historical/HANDOFF_SECTION_INDEX.v1.json")
        self.assertEqual(idx["section_count"], 145)
        self.assertEqual(self.blocker["evidence_refs"]["section_index"]["locators"], 145)

    def test_exhaustive_chat_coverage_remains_unverified(self):
        self.assertIn("unverified", self.blocker["remaining_scope"].lower())
        self.assertIn("conversation", self.blocker["remaining_scope"].lower())

    def test_atomic_task_state_recorded_without_acceptance_claim(self):
        st = self.blocker["remaining_task_status"]
        self.assertEqual(st["task_id"], "TASK-SCOPE-ATOMIC")
        self.assertIn("not_independent_acceptance", st["state"])
        raw = (ROOT / "registry/SCOPE_REGISTER.json").read_text()
        self.assertNotIn('"independent_acceptance": true', raw)


if __name__ == "__main__":
    unittest.main()
