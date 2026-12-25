import importlib.util, json, os, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("verify_restoration", os.path.join(HERE, "verify_restoration.py"))
VR = importlib.util.module_from_spec(spec); spec.loader.exec_module(VR)

def write_repo(root, files=None, manifest_override=None, extra=None, symlink=None):
    snap = os.path.join(root, "migrations", "consolidated", "sample")
    os.makedirs(snap, exist_ok=True)
    files = files if files is not None else {"README.md": b"hello"}
    entries = {}
    for rel, data in files.items():
        p = os.path.join(snap, *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)
        import hashlib
        entries[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    manifest = {"schema": "repository-consolidation/v1", "consolidated_at": "2026-12-25",
                "destination_repository": "jayprophit/Test", "destination_base_revision": "a" * 40,
                "migrations": [{"source_repository": "jayprophit/Source", "source_revision": "b" * 40,
                                "archive_sha256": "c" * 64, "snapshot_path": "migrations/consolidated/sample",
                                "file_count": len(entries), "files": entries}]}
    if manifest_override:
        manifest_override(manifest)
    mp = os.path.join(root, "migrations", "consolidation-2026-12-25"); os.makedirs(mp, exist_ok=True)
    open(os.path.join(mp, "MANIFEST.json"), "w").write(json.dumps(manifest))
    if extra:
        p = os.path.join(snap, *extra.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b"extra")
    if symlink:
        p = os.path.join(snap, *symlink.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); os.symlink("/etc/hosts", p)
    return root

class TestVerifier(unittest.TestCase):
    def test_positive(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(VR.verify(write_repo(d))["ok"])
    def test_rejects_empty_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            r = VR.verify(write_repo(d, manifest_override=lambda m: m.update({"migrations": []})))
            self.assertFalse(r["ok"])
    def test_rejects_duplicate_source(self):
        with tempfile.TemporaryDirectory() as d:
            def dup(m): m["migrations"].append(json.loads(json.dumps(m["migrations"][0])))
            self.assertFalse(VR.verify(write_repo(d, manifest_override=dup))["ok"])
    def test_rejects_bad_revision(self):
        with tempfile.TemporaryDirectory() as d:
            def bad(m): m["migrations"][0]["source_revision"] = "not-a-sha"
            self.assertFalse(VR.verify(write_repo(d, manifest_override=bad))["ok"])
    def test_rejects_wrong_file_count(self):
        with tempfile.TemporaryDirectory() as d:
            def bad(m): m["migrations"][0]["file_count"] = 2
            self.assertFalse(VR.verify(write_repo(d, manifest_override=bad))["ok"])
    def test_rejects_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = write_repo(d); os.remove(os.path.join(root, "migrations/consolidated/sample/README.md"))
            self.assertFalse(VR.verify(root)["ok"])
    def test_rejects_unexpected_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(VR.verify(write_repo(d, extra="unexpected.txt"))["ok"])
    def test_rejects_unsafe_path(self):
        with tempfile.TemporaryDirectory() as d:
            def bad(m): m["migrations"][0]["files"]["../escape"] = {"sha256": "d" * 64, "bytes": 1}
            self.assertFalse(VR.verify(write_repo(d, manifest_override=bad))["ok"])
    def test_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(VR.verify(write_repo(d, symlink="link.txt"))["ok"])
    def test_rejects_archive_mismatch(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as a:
            open(os.path.join(a, "Source.tar.gz"), "wb").write(b"not-matching")
            self.assertFalse(VR.verify(write_repo(d), archives_dir=a)["ok"])

if __name__ == "__main__":
    unittest.main()
