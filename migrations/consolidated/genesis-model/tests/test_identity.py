import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.identity import PersistentIdentity, IdentityError


class IdentityTests(unittest.TestCase):
    def test_create_update_verify_and_export(self):
        ident = PersistentIdentity.create("owner-1", {"name": "Genesis", "openness": 0.6, "protected_fields": ["owner_bond"]}, timestamp="2026-12-23T00:00:00Z")
        ident.update({"openness": 0.7}, "experience", timestamp="2026-12-23T00:01:00Z")
        self.assertEqual(ident.current.version, 2)
        self.assertTrue(ident.verify())
        loaded = PersistentIdentity.load(ident.export())
        self.assertTrue(loaded.verify())
        self.assertEqual(loaded.current.state["openness"], 0.7)

    def test_tamper_rejected(self):
        ident = PersistentIdentity.create("owner-1", {"x": 1}, timestamp="2026-12-23T00:00:00Z")
        data = ident.export()
        data["versions"][0]["state"]["x"] = 2
        with self.assertRaises(IdentityError):
            PersistentIdentity.load(data)

    def test_protected_fields_and_approval(self):
        ident = PersistentIdentity.create("owner-1", {"owner_bond": "primary", "protected_fields": ["owner_bond"]})
        with self.assertRaises(IdentityError):
            ident.update({"owner_bond": "other"}, "unapproved")
        ident.update({"owner_bond": "primary-2"}, "owner approved", approved=True)
        self.assertEqual(ident.current.state["owner_bond"], "primary-2")

    def test_migration_and_restore(self):
        ident = PersistentIdentity.create("owner-1", {"x": 1}, timestamp="2026-12-23T00:00:00Z")
        bundle = ident.migration_bundle()
        restored = PersistentIdentity.restore_from_migration(bundle, expected_head=ident.current.hash)
        self.assertEqual(restored.identity_id, ident.identity_id)
        bundle["head_hash"] = "0" * 64
        with self.assertRaises(IdentityError):
            PersistentIdentity.restore_from_migration(bundle)

    def test_personality_regression_detects_drift(self):
        baseline = {"openness": 0.6, "core_values": "original", "protected_fields": ["core_values"]}
        ident = PersistentIdentity.create("owner-1", {"openness": 0.9, "core_values": "changed", "protected_fields": ["core_values"]}, timestamp="2026-12-23T00:00:00Z")
        problems = ident.check_personality_regression(baseline, max_trait_drift=0.25)
        self.assertTrue(any("openness" in p for p in problems))
        self.assertTrue(any("core_values" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
