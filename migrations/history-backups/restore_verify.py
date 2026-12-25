#!/usr/bin/env python3
"""Verify a Git object-store backup and restore every branch into an isolated directory.

Inputs: backup directory (repository-metadata.json, refs.json, branches.json,
commits.json, trees.json, blobs.json, releases/issues/pulls metadata) and an
isolated restore directory. Rejects empty manifests, missing objects, unsafe
paths, symlink traversal and digest mismatches.
"""
import base64, hashlib, json, os, sys

def sha1_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

def safe_join(root, rel):
    if rel.startswith("/") or "\\" in rel or any(part in ("", ".", "..") for part in rel.split("/")):
        raise ValueError("unsafe path: %r" % rel)
    p = os.path.realpath(os.path.join(root, *rel.split("/")))
    r = os.path.realpath(root)
    if os.path.commonpath([p, r]) != r:
        raise ValueError("path escapes restore root: %r" % rel)
    return p

def load(d, name):
    with open(os.path.join(d, name), encoding="utf-8") as fh:
        return json.load(fh)

def main(backup, restore):
    errors = []
    for req in ("repository-metadata.json", "refs.json", "branches.json", "commits.json", "trees.json", "blobs.json", "integrity.json"):
        if not os.path.isfile(os.path.join(backup, req)):
            errors.append("missing backup file " + req)
    if errors:
        print(json.dumps({"ok": False, "errors": errors})); return 1
    commits = load(backup, "commits.json"); trees = load(backup, "trees.json"); blobs = load(backup, "blobs.json")
    refs = load(backup, "refs.json"); branches = load(backup, "branches.json"); meta = load(backup, "repository-metadata.json")
    if not commits or not trees or not blobs or not branches or not refs:
        errors.append("empty backup inventory")
    # Validate blob integrity
    blob_bytes = {}
    for sha, rec in blobs.items():
        if "content" not in rec:
            errors.append("blob error/missing content " + sha); continue
        raw = base64.b64decode(rec["content"], validate=True)
        if sha1_blob(raw) != sha:
            errors.append("blob digest mismatch " + sha)
        blob_bytes[sha] = raw
    # Validate commit graph and tree references
    for sha, c in commits.items():
        if "error" in c or not c.get("tree") or not c["tree"].get("sha"):
            errors.append("invalid commit " + sha); continue
        if c["tree"]["sha"] not in trees:
            errors.append("missing tree for commit " + sha)
        for p in c.get("parents", []):
            if p.get("sha") not in commits:
                errors.append("missing parent %s for %s" % (p.get("sha"), sha))
    def tree_sha(entries):
        raw = b""
        for e in sorted(entries, key=lambda x: (x["name"] + ("/" if x["mode"] == "40000" else "")).encode("utf-8")):
            raw += ("%s %s\0" % (e["mode"], e["name"])).encode("utf-8") + bytes.fromhex(e["sha"])
        return hashlib.sha1(b"tree %d\0" % len(raw) + raw).hexdigest()

    def node():
        return {"files": {}, "trees": {}, "declared": None}

    verified_tree_objects = 0
    for tsha, t in trees.items():
        if "error" in t:
            errors.append("tree error " + tsha); continue
        entries = t.get("tree", [])
        rootnode = node()
        for ent in entries:
            path = ent.get("path", ""); typ = ent.get("type"); sha = ent.get("sha")
            if not path or not sha:
                errors.append("invalid tree entry in %s" % tsha); continue
            parts = path.split("/")
            if any(p in ("", ".", "..") for p in parts) or "\\" in path:
                errors.append("unsafe tree path %r" % path); continue
            cur = rootnode
            if typ == "blob":
                for comp in parts[:-1]:
                    cur = cur["trees"].setdefault(comp, node())
                if sha not in blobs: errors.append("missing blob %s in tree %s" % (sha, tsha))
                cur["files"][parts[-1]] = {"mode": ent.get("mode", "100644"), "sha": sha}
            elif typ == "tree":
                for comp in parts:
                    cur = cur["trees"].setdefault(comp, node())
                cur["declared"] = sha
            else:
                errors.append("unsupported tree entry type in %s" % tsha)
        def render(cur):
            ents = []
            for name, f in cur["files"].items():
                ents.append({"name": name, "mode": f["mode"], "sha": f["sha"]})
            for name, sub in cur["trees"].items():
                calc = render(sub)
                if sub["declared"] and calc != sub["declared"]:
                    errors.append("subtree digest mismatch: expected %s calculated %s" % (sub["declared"], calc))
                ents.append({"name": name, "mode": "40000", "sha": calc})
            return tree_sha(ents)
        calculated_root = render(rootnode)
        if calculated_root != tsha:
            errors.append("root tree digest mismatch: expected %s calculated %s" % (tsha, calculated_root))
        else:
            verified_tree_objects += 1
    # Restore each branch head tree into isolated directory
    os.makedirs(restore, exist_ok=True)
    restored_files = 0; restored_branches = 0; branch_heads = {}
    for br in branches:
        name = br.get("name"); head = (br.get("commit") or {}).get("sha")
        if not name or not head or head not in commits:
            errors.append("invalid branch record %r" % name); continue
        branch_heads[name] = head
        c = commits[head]; tree = trees.get(c["tree"]["sha"])
        if not tree:
            errors.append("branch %s tree missing" % name); continue
        outroot = os.path.join(restore, name.replace("/", "__"))
        os.makedirs(outroot, exist_ok=True)
        for ent in tree.get("tree", []):
            if ent.get("type") != "blob": continue
            rel = ent["path"]
            try:
                target = safe_join(outroot, rel)
            except ValueError as e:
                errors.append(str(e)); continue
            mode = ent.get("mode", "100644")
            if mode == "120000":
                errors.append("symlink entry requires explicit handling: %s" % rel); continue
            data = blob_bytes.get(ent["sha"])
            if data is None:
                errors.append("missing restored blob %s" % rel); continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh: fh.write(data)
            restored_files += 1
        restored_branches += 1
    report = {"schema": "git-object-backup-restore-report/v1", "repository": meta.get("repository", {}).get("full_name"),
              "backup_dir": backup, "restore_dir": restore, "ok": not errors,
              "verified_blobs": len(blob_bytes), "commits": len(commits), "trees": len(trees), "verified_tree_objects": verified_tree_objects,
              "branches_restored": restored_branches, "branch_heads": branch_heads,
              "files_restored_across_branches": restored_files,
              "issues": len(meta.get("issues", [])), "pulls": len(meta.get("pulls", [])),
              "releases": len(meta.get("releases", [])), "errors": errors}
    with open(os.path.join(restore, "restore-report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report))
    return 0 if not errors else 1

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: restore_verify.py BACKUP_DIR RESTORE_DIR", file=sys.stderr); sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
