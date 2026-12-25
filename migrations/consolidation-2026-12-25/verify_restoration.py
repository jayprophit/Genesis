#!/usr/bin/env python3
"""Hardened restoration verifier for repository consolidation snapshots.

Checks migration manifest schema, non-empty authoritative inventory, unique
records, exact source revisions, archive digest declaration (and optional
archive bytes), declared file counts, exact snapshot file set (missing and
unexpected files), SHA-256 digests, path containment and symlink traversal.
It verifies snapshot integrity only; complete Git repository restoration is
handled by history/restore_verify.py against the Git object backup.
"""
import argparse, hashlib, json, os, re, sys

SCHEMA = "repository-consolidation/v1"
SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

def safe_rel(rel):
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
        return False
    parts = rel.split("/")
    return all(p not in ("", ".", "..") for p in parts)

def inside(root, path):
    root_real = os.path.realpath(root)
    path_real = os.path.realpath(path)
    return os.path.commonpath([root_real, path_real]) == root_real

def no_symlink_components(root, rel):
    cur = root
    for part in rel.split("/"):
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            return False
    return True

def validate_manifest(manifest):
    errors = []
    if not isinstance(manifest, dict):
        return ["manifest root must be an object"]
    if manifest.get("schema") != SCHEMA:
        errors.append("invalid manifest schema")
    for key in ("consolidated_at", "destination_repository", "destination_base_revision", "migrations"):
        if key not in manifest:
            errors.append("manifest missing field: " + key)
    if not isinstance(manifest.get("destination_base_revision"), str) or not SHA1_RE.match(manifest.get("destination_base_revision", "")):
        errors.append("invalid destination_base_revision")
    migrations = manifest.get("migrations")
    if not isinstance(migrations, list) or not migrations:
        errors.append("migration inventory must be a non-empty list")
        return errors
    seen_sources = set(); seen_snapshots = set()
    for idx, m in enumerate(migrations):
        label = "migration[%d]" % idx
        if not isinstance(m, dict):
            errors.append(label + " must be an object"); continue
        src = m.get("source_repository")
        if not isinstance(src, str) or not re.match(r"^[^/]+/[^/]+$", src or ""):
            errors.append(label + " invalid source_repository")
        if src in seen_sources:
            errors.append(label + " duplicate source_repository: %s" % src)
        seen_sources.add(src)
        snap = m.get("snapshot_path")
        if not safe_rel(snap) or not snap.startswith("migrations/consolidated/"):
            errors.append(label + " unsafe or invalid snapshot_path")
        if snap in seen_snapshots:
            errors.append(label + " duplicate snapshot_path: %s" % snap)
        seen_snapshots.add(snap)
        rev = m.get("source_revision")
        if not isinstance(rev, str) or not SHA1_RE.match(rev):
            errors.append(label + " invalid source_revision")
        arch = m.get("archive_sha256")
        if not isinstance(arch, str) or not SHA256_RE.match(arch):
            errors.append(label + " invalid archive_sha256")
        files = m.get("files")
        if not isinstance(files, dict) or not files:
            errors.append(label + " files inventory must be a non-empty object")
            continue
        fc = m.get("file_count")
        if not isinstance(fc, int) or isinstance(fc, bool) or fc <= 0 or fc != len(files):
            errors.append(label + " file_count mismatch")
        for rel, meta in files.items():
            if not safe_rel(rel):
                errors.append(label + " unsafe file path: %r" % rel); continue
            if not isinstance(meta, dict):
                errors.append(label + " invalid file record: " + rel); continue
            if not isinstance(meta.get("sha256"), str) or not SHA256_RE.match(meta.get("sha256", "")):
                errors.append(label + " invalid sha256: " + rel)
            if not isinstance(meta.get("bytes"), int) or isinstance(meta.get("bytes"), bool) or meta.get("bytes") < 0:
                errors.append(label + " invalid bytes: " + rel)
    return errors

def verify(root, manifest_path=None, archives_dir=None):
    errors = []
    manifest_path = manifest_path or os.path.join(root, "migrations", "consolidation-2026-12-25", "MANIFEST.json")
    if not inside(root, manifest_path):
        return {"ok": False, "verified_files": 0, "error_count": 1, "errors": ["manifest path escapes repository root"]}
    if not os.path.isfile(manifest_path) or os.path.islink(manifest_path):
        return {"ok": False, "verified_files": 0, "error_count": 1, "errors": ["manifest missing or symlink"]}
    try:
        with open(manifest_path, encoding="utf-8") as fh:
            manifest = json.load(fh)
    except Exception as exc:
        return {"ok": False, "verified_files": 0, "error_count": 1, "errors": ["manifest parse error: %s" % exc]}
    errors.extend(validate_manifest(manifest))
    verified = 0
    if isinstance(manifest, dict) and isinstance(manifest.get("migrations"), list):
        for m in manifest["migrations"]:
            if not isinstance(m, dict) or not safe_rel(m.get("snapshot_path", "")):
                continue
            snap = os.path.join(root, *m["snapshot_path"].split("/"))
            if os.path.islink(snap) or not inside(root, snap) or not os.path.isdir(snap):
                errors.append("missing or unsafe snapshot directory: " + str(m.get("snapshot_path"))); continue
            files = m.get("files") if isinstance(m.get("files"), dict) else {}
            declared = set(files.keys())
            actual = set()
            for d, dirs, fs in os.walk(snap, followlinks=False):
                if os.path.islink(d):
                    errors.append("symlink directory in snapshot: " + os.path.relpath(d, root)); continue
                for name in dirs + fs:
                    p = os.path.join(d, name)
                    if os.path.islink(p):
                        errors.append("symlink in snapshot: " + os.path.relpath(p, root))
                for f in fs:
                    p = os.path.join(d, f)
                    rel = os.path.relpath(p, snap).replace(os.sep, "/")
                    if not safe_rel(rel) or not inside(snap, p):
                        errors.append("unsafe snapshot path: " + rel); continue
                    actual.add(rel)
            for rel in sorted(declared - actual):
                errors.append("missing file: " + str(m.get("source_repository")) + ":" + rel)
            for rel in sorted(actual - declared):
                errors.append("unexpected file: " + str(m.get("source_repository")) + ":" + rel)
            for rel in sorted(declared & actual):
                if not no_symlink_components(snap, rel):
                    errors.append("symlink path component: " + rel); continue
                meta = files[rel] if isinstance(files.get(rel), dict) else {}
                p = os.path.join(snap, *rel.split("/"))
                if not inside(snap, p):
                    errors.append("path escapes snapshot root: " + rel); continue
                with open(p, "rb") as fh:
                    data = fh.read()
                if hashlib.sha256(data).hexdigest() != meta.get("sha256"):
                    errors.append("hash mismatch: " + rel); continue
                if isinstance(meta.get("bytes"), int) and len(data) != meta.get("bytes"):
                    errors.append("byte size mismatch: " + rel); continue
                verified += 1
            if archives_dir and isinstance(m.get("archive_sha256"), str):
                short = str(m.get("source_repository", "")).split("/")[-1]
                ap = os.path.join(archives_dir, short + ".tar.gz")
                if not os.path.isfile(ap):
                    errors.append("backup archive missing: " + short + ".tar.gz")
                elif hashlib.sha256(open(ap, "rb").read()).hexdigest() != m["archive_sha256"]:
                    errors.append("backup archive digest mismatch: " + short + ".tar.gz")
    for e in errors[:50]:
        pass
    return {"ok": not errors, "verified_files": verified, "error_count": len(errors), "errors": errors}

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--manifest")
    ap.add_argument("--archives-dir")
    args = ap.parse_args(argv)
    result = verify(args.root, args.manifest, args.archives_dir)
    print(json.dumps({"ok": result["ok"], "verified_files": result["verified_files"], "error_count": result["error_count"], "errors": result["errors"][:20]}))
    return 0 if result["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
