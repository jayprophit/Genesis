import hashlib, importlib.util, io, json, os, tarfile, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("verify_restoration", os.path.join(HERE, "verify_restoration.py"))
VR = importlib.util.module_from_spec(spec); spec.loader.exec_module(VR)

def make_archive(path, files):
    with tarfile.open(path, "w:gz") as tf:
        for rel, data in files.items():
            info = tarfile.TarInfo(name="Source/" + rel)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))

def write_repo(root, files=None, manifest_override=None, extra=None, symlink=None, make_archive_default=True):
    snap = os.path.join(root, "migrations", "consolidated", "sample")
    os.makedirs(snap, exist_ok=True)
    files = files if files is not None else {"README.md": b"hello"}
    entries = {}
    for rel, data in files.items():
        p = os.path.join(snap, *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh: fh.write(data)
        entries[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    manifest = {"schema": "repository-consolidation/v1", "consolidated_at": "2026-12-25",
                "destination_repository": "jayprophit/Test", "destination_base_revision": "a" * 40,
                "migrations": [{"source_repository": "jayprophit/Source", "source_revision": "b" * 40,
                                "archive_sha256": "c" * 64, "snapshot_path": "migrations/consolidated/sample",
                                "file_count": len(entries), "files": entries}]}
    mp = os.path.join(root, "migrations", "consolidation-2026-12-25"); os.makedirs(mp, exist_ok=True)
    adir = os.path.join(mp, "archives"); os.makedirs(adir, exist_ok=True)
    if make_archive_default and not os.path.exists(os.path.join(adir, "Source.tar.gz")):
        make_archive(os.path.join(adir, "Source.tar.gz"), files)
        with open(os.path.join(adir, "Source.tar.gz"), "rb") as fh:
            manifest["migrations"][0]["archive_sha256"] = hashlib.sha256(fh.read()).hexdigest()
    if manifest_override:
        manifest_override(manifest)
    with open(os.path.join(mp, "MANIFEST.json"), "w") as fh:
        json.dump(manifest, fh)
    if extra:
        p = os.path.join(snap, *extra.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh: fh.write(b"extra")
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
    def test_rejects_missing_archive(self):
        with tempfile.TemporaryDirectory() as d:
            root = write_repo(d); os.remove(os.path.join(root, "migrations/consolidation-2026-12-25/archives/Source.tar.gz"))
            r = VR.verify(root); self.assertFalse(r["ok"]); self.assertTrue(any("archive" in e for e in r["errors"]))
    def test_rejects_archive_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            root = write_repo(d)
            with open(os.path.join(root, "migrations/consolidation-2026-12-25/archives/Source.tar.gz"), "ab") as fh: fh.write(b"x")
            r = VR.verify(root); self.assertFalse(r["ok"]); self.assertTrue(any("digest mismatch" in e for e in r["errors"]))
    def test_rejects_archive_inventory_extra_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = write_repo(d)
            ap = os.path.join(root, "migrations/consolidation-2026-12-25/archives/Source.tar.gz")
            make_archive(ap, {"README.md": b"hello", "extra.txt": b"x"})
            def setsha(m):
                with open(ap, "rb") as fh: m["migrations"][0]["archive_sha256"] = hashlib.sha256(fh.read()).hexdigest()
            # rewrite manifest sha while keeping snapshot file set
            mp = os.path.join(root, "migrations/consolidation-2026-12-25/MANIFEST.json")
            m = json.load(open(mp)); setsha(m); json.dump(m, open(mp, "w"))
            r = VR.verify(root); self.assertFalse(r["ok"]); self.assertTrue(any("unexpected file" in e for e in r["errors"]))
    def test_rejects_archive_content_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            root = write_repo(d)
            ap = os.path.join(root, "migrations/consolidation-2026-12-25/archives/Source.tar.gz")
            make_archive(ap, {"README.md": b"tampered"})
            mp = os.path.join(root, "migrations/consolidation-2026-12-25/MANIFEST.json")
            m = json.load(open(mp))
            with open(ap, "rb") as fh: m["migrations"][0]["archive_sha256"] = hashlib.sha256(fh.read()).hexdigest()
            json.dump(m, open(mp, "w"))
            r = VR.verify(root); self.assertFalse(r["ok"]); self.assertTrue(any("archive hash mismatch" in e for e in r["errors"]))
    def test_malformed_unhashable_fields_do_not_raise(self):
        with tempfile.TemporaryDirectory() as d:
            def bad(m):
                m["migrations"][0]["source_repository"] = ["x"]
                m["migrations"][0]["snapshot_path"] = {"x": 1}
                m["migrations"][0]["files"] = {"bad": ["not-a-dict"]}
            r = VR.verify(write_repo(d, manifest_override=bad))
            self.assertFalse(r["ok"])
    def test_malformed_top_level_types_do_not_raise(self):
        with tempfile.TemporaryDirectory() as d:
            root = write_repo(d)
            mp = os.path.join(root, "migrations/consolidation-2026-12-25/MANIFEST.json")
            with open(mp, "w") as fh: json.dump({"schema": "repository-consolidation/v1", "migrations": "bad", "destination_base_revision": ["x"]}, fh)
            r = VR.verify(root); self.assertFalse(r["ok"])

if __name__ == "__main__":
    unittest.main()
