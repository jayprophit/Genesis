"""Tests for scripts/shard_integrity.py (stdlib, offline)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import shard_integrity as si  # noqa: E402


def req(rid, deps=(), section=47):
    return {
        "req_id": rid, "name": "n " + rid, "description": "d", "req_type": "capability",
        "source_part": "PART-III", "source_section": section, "parent": "GEN-SYS-MOVEMENT",
        "engine": "ENG-05", "project": "Genesis", "stream": "P1",
        "evidence_class": "functional analogue", "mapping_class": "Functional equivalent",
        "ladder_state": "MAPPED", "impl_status": "UNKNOWN_UNAUDITED",
        "acceptance": "observable trace", "dependencies": list(deps),
    }


def write_shard(d: Path, n: int, reqs: list[dict]) -> Path:
    p = d / ("shard-%04d.json" % n)
    p.write_text(json.dumps({"schema": "genesis.requirement-shard/v1", "shard": "shard-%04d" % n,
                             "batch": "BATCH-03", "requirements": reqs}, indent=1), encoding="utf-8")
    return p


class ShardIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_clean_shards_pass(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01"), req("GEN-REQ-0047-02", ["GEN-REQ-0047-01"])])
        errors, per_file = si.check(self.dir)
        self.assertEqual(errors, [])
        self.assertEqual(per_file["shard-0001.json"]["count"], 2)

    def test_missing_requirement_dependency(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01", ["GEN-REQ-0099-01"])])
        errors, _ = si.check(self.dir)
        self.assertTrue(any("not found in any shard" in e for e in errors), errors)

    def test_external_parent_dependency_allowed(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01", ["GEN-SYS-MOVEMENT"])])
        errors, _ = si.check(self.dir)
        self.assertEqual(errors, [])

    def test_unknown_dependency_shape_rejected(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01", ["something-random"])])
        errors, _ = si.check(self.dir)
        self.assertTrue(any("known external parent" in e for e in errors), errors)

    def test_self_and_cycle(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01", ["GEN-REQ-0047-01"])])
        errors, _ = si.check(self.dir)
        self.assertTrue(any("depends on itself" in e for e in errors))
        self.td.cleanup()
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01", ["GEN-REQ-0047-02"])])
        write_shard(self.dir, 2, [req("GEN-REQ-0047-02", ["GEN-REQ-0047-01"])])
        errors, _ = si.check(self.dir)
        self.assertTrue(any("dependency cycle" in e for e in errors), errors)

    def test_duplicate_id_across_shards(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01")])
        write_shard(self.dir, 2, [req("GEN-REQ-0047-01")])
        errors, _ = si.check(self.dir)
        self.assertTrue(any("duplicate requirement id" in e for e in errors), errors)

    def test_manifest_digest_and_determinism(self):
        p = write_shard(self.dir, 1, [req("GEN-REQ-0047-01")])
        m1 = si.build_manifest(self.dir)
        m2 = si.build_manifest(self.dir)
        self.assertEqual(m1, m2)
        self.assertEqual(m1["schema"], si.SCHEMA)
        self.assertEqual(m1["totals"], {"shards": 1, "requirements": 1})
        self.assertEqual(m1["shards"][0]["sha256"], si.sha256_bytes(p.read_bytes()))

    def test_atomic_write_and_leftover_detection(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01")])
        si.write_manifest(self.dir)
        self.assertTrue((self.dir / "manifest.json").exists())
        self.assertFalse((self.dir / "manifest.json.tmp").exists())
        (self.dir / "shard-0002.json.tmp").write_text("{}", encoding="utf-8")
        errors, _ = si.check(self.dir)
        self.assertTrue(any("unexpected file" in e for e in errors), errors)
        self.assertIn("shard-0002.json.tmp", si.build_manifest(self.dir)["ignored_unexpected_files"])

    def test_repository_manifest_matches_current_shards(self):
        stored = json.loads((si.DEFAULT_DIR / si.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(stored, si.build_manifest(si.DEFAULT_DIR, strict=True),
                         "Regenerate with python scripts/shard_integrity.py manifest --write")

    def test_invalid_snapshot_preserves_last_good_manifest(self):
        shard = write_shard(self.dir, 1, [req("GEN-REQ-0047-01")])
        manifest = si.write_manifest(self.dir)
        original = manifest.read_bytes()
        for rows in ([None], [dict(req("A"), dependencies=[{}])],
                     [req("A", ["GEN-REQ-MISSING"])], [req("A", ["B"]), req("B", ["A"])]):
            with self.subTest(rows=rows):
                write_shard(self.dir, 1, rows)
                with self.assertRaises(ValueError):
                    si.write_manifest(self.dir)
                self.assertEqual(manifest.read_bytes(), original)
        shard.unlink()
        self.assertEqual(si.main(["manifest", str(self.dir), "--write"]), 3)
        self.assertEqual(manifest.read_bytes(), original)

    def test_cli_exit_codes(self):
        write_shard(self.dir, 1, [req("GEN-REQ-0047-01")])
        self.assertEqual(si.main(["check", str(self.dir)]), 0)
        write_shard(self.dir, 2, [req("GEN-REQ-0047-02", ["GEN-REQ-0099-01"])])
        self.assertEqual(si.main(["check", str(self.dir)]), 3)


if __name__ == "__main__":
    unittest.main()
