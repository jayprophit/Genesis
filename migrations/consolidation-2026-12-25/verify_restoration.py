#!/usr/bin/env python3
"""Hardened restoration verifier for repository consolidation snapshots.

Checks migration manifest schema, non-empty authoritative inventory, unique
records, exact source revisions, mandatory backup archive digests and exact
archive inventory (MIG-018/MIG-019), declared file counts, exact snapshot file
set (missing and unexpected files), SHA-256 digests, path containment and
symlink traversal. Verifies snapshot integrity only; complete Git repository
restoration is handled separately.
"""
import argparse, hashlib, json, os, re, sys, tarfile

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
    base = manifest.get("destination_base_revision")
    if not isinstance(base, str) or not SHA1_RE.match(base):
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
        if not isinstance(src, str) or not re.match(r"^[^/]+/[^/]+$", src):
            errors.append(label + " invalid source_repository")
        else:
            if src in seen_sources:
                errors.append(label + " duplicate source_repository: %s" % src)
            seen_sources.add(src)
        snap = m.get("snapshot_path")
        if not isinstance(snap, str) or not safe_rel(snap) or not snap.startswith("migrations/consolidated/"):
            errors.append(label + " unsafe or invalid snapshot_path")
        else:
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
            if not isinstance(rel, str) or not safe_rel(rel):
                errors.append(label + " unsafe file path: %r" % rel); continue
            if not isinstance(meta, dict):
                errors.append(label + " invalid file record: " + rel); continue
            if not isinstance(meta.get("sha256"), str) or not SHA256_RE.match(meta.get("sha256", "")):
                errors.append(label + " invalid sha256: " + rel)
            if not isinstance(meta.get("bytes"), int) or isinstance(meta.get("bytes"), bool) or meta.get("bytes") < 0:
                errors.append(label + " invalid bytes: " + rel)
    return errors

def verify_archive(archive_path, m, errors):
    """Verify mandatory archive digest and exact member inventory (MIG-018/019)."""
    if not os.path.isfile(archive_path) or os.path.islink(archive_path):
        errors.append("backup archive missing or symlink: " + archive_path); return
    try:
        with open(archive_path, "rb") as fh:
            got = hashlib.sha256(fh.read()).hexdigest()
    except Exception as exc:
        errors.append("backup archive unreadable: %s" % exc); return
    if got != m.get("archive_sha256"):
        errors.append("backup archive digest mismatch: " + archive_path)
    files = m.get("files") if isinstance(m.get("files"), dict) else {}
    try:
        with tarfile.open(archive_path, "r:gz") as tf:
            members = {}
            for member in tf.getmembers():
                name = member.name
                while name.startswith("./"):
                    name = name[2:]
                parts = name.split("/")
                # Strip a single top-level source directory if present.
                rel = "/".join(parts[1:]) if len(parts) > 1 else ""
                if member.isdir():
                    continue
                if not member.isfile():
                    errors.append("unsupported archive member type: " + name); continue
                if not safe_rel(rel):
                    errors.append("unsafe archive path: " + name); continue
                if rel in members:
                    errors.append("duplicate archive member: " + rel); continue
                fh = tf.extractfile(member)
                data = fh.read() if fh is not None else b""
                members[rel] = (hashlib.sha256(data).hexdigest(), len(data))
    except Exception as exc:
        errors.append("archive parse error: %s" % exc); return
    if set(members) != set(files):
        for rel in sorted(set(files) - set(members)):
            errors.append("archive missing file: " + rel)
        for rel in sorted(set(members) - set(files)):
            errors.append("archive unexpected file: " + rel)
    for rel in sorted(set(members) & set(files)):
        meta = files.get(rel) if isinstance(files.get(rel), dict) else {}
        if members[rel][0] != meta.get("sha256"):
            errors.append("archive hash mismatch: " + rel)
        if isinstance(meta.get("bytes"), int) and members[rel][1] != meta.get("bytes"):
            errors.append("archive byte size mismatch: " + rel)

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
    validated = validate_manifest(manifest)
    errors.extend(validated)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("migrations"), list):
        return {"ok": False, "verified_files": 0, "error_count": len(errors), "errors": errors[:20]}
    archives_dir = archives_dir or os.path.join(root, "migrations", "consolidation-2026-12-25", "archives")
    verified = 0
    for m in manifest["migrations"]:
        if not isinstance(m, dict):
            continue
        snap_val = m.get("snapshot_path")
        if not isinstance(snap_val, str) or not safe_rel(snap_val):
            continue
        snap = os.path.join(root, *snap_val.split("/"))
        if os.path.islink(snap) or not inside(root, snap) or not os.path.isdir(snap):
            errors.append("missing or unsafe snapshot directory: " + snap_val); continue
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
            if not isinstance(rel, str) or not safe_rel(rel):
                errors.append("unsafe declared path: %r" % rel); continue
            if not no_symlink_components(snap, rel):
                errors.append("symlink path component: " + rel); continue
            meta = files.get(rel) if isinstance(files.get(rel), dict) else {}
            p = os.path.join(snap, *rel.split("/"))
            if not inside(snap, p):
                errors.append("path escapes snapshot root: " + rel); continue
            try:
                with open(p, "rb") as fh:
                    data = fh.read()
            except Exception as exc:
                errors.append("unreadable file %s: %s" % (rel, exc)); continue
            if hashlib.sha256(data).hexdigest() != meta.get("sha256"):
                errors.append("hash mismatch: " + rel); continue
            if isinstance(meta.get("bytes"), int) and len(data) != meta.get("bytes"):
                errors.append("byte size mismatch: " + rel); continue
            verified += 1
        short = str(m.get("source_repository", "")).split("/")[-1]
        archive_override = os.path.join(archives_dir, short + ".tar.gz") if archives_dir else None
        if archive_override is None:
            errors.append("archive verification directory missing")
        else:
            verify_archive(archive_override, m, errors)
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
