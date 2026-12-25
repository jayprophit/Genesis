#!/usr/bin/env python3
"""Verify migrated snapshot files against MANIFEST.json SHA-256 records."""
import hashlib, json, os, sys
def main(root):
    base = os.path.join(root, "migrations", "consolidation-2026-12-25")
    with open(os.path.join(base, "MANIFEST.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    errors = []; verified = 0
    for m in manifest.get("migrations", []):
        snap = os.path.join(root, m["snapshot_path"])
        for rel, meta in m["files"].items():
            p = os.path.join(snap, rel)
            if not os.path.isfile(p):
                errors.append("missing " + m["source_repository"] + ":" + rel); continue
            with open(p, "rb") as fh: got = hashlib.sha256(fh.read()).hexdigest()
            if got != meta["sha256"]: errors.append("hash mismatch " + rel); continue
            verified += 1
    print(json.dumps({"ok": not errors, "verified_files": verified, "errors": errors[:20], "error_count": len(errors)}))
    return 0 if not errors else 1
if __name__ == "__main__": sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
