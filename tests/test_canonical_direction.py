"""TASK-GEN-001/TASK-GEN-002: canonical direction and migrated package smoke checks."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CanonicalDirectionTests(unittest.TestCase):
    def test_readme_states_genesis_is_canonical(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Genesis is the canonical AI project", text)
        self.assertIn("docs/historical/README_SUPERSEDED_2026-12-23.md", text)

    def test_todo_is_corrected_and_superseded_notice_preserved(self):
        todo = (ROOT / "TODO_AI_HANDOFF.md").read_text(encoding="utf-8")
        self.assertIn("Genesis is the canonical AI project", todo)
        self.assertNotIn("canonical repo is **Genesis-Model**", todo)
        self.assertNotIn("Do not add new development here", todo)
        hist = (ROOT / "docs/historical/TODO_AI_HANDOFF_SUPERSEDED_2026-12-23.md").read_text(encoding="utf-8")
        self.assertIn("canonical repo is **Genesis-Model**", hist)

    def test_migrated_package_imports_and_runtime_smoke(self):
        import genesis_model
        from genesis_model.runtime import GenesisRuntime, demo
        self.assertEqual(genesis_model.__version__, "0.1.0")
        self.assertTrue(callable(GenesisRuntime))
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            out = demo(td)
            self.assertTrue(out["snapshot"]["identity_verified"])
            self.assertTrue(out["evidence_digest"].startswith("sha256:"))


if __name__ == "__main__":
    unittest.main()
