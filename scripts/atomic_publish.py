"""Atomic multi-file publication for Genesis (stdlib only).

Addresses Kai finding GEN-B02-F020 / F018: one commit for many files, using the
Git Database API (blobs -> tree -> commit -> ref, no force push), instead of
re-emitting each file through the Contents API.

It is a thin, dependency-free helper meant to run where outbound HTTPS exists
(laptop, Codespaces, CI). It needs a token with repo contents write:

    export GITHUB_TOKEN=...          # never logged, never written to disk

Usage (from the Genesis checkout):

    python3 scripts/atomic_publish.py \
        --repo jayprophit/Genesis --branch main \
        --expect-head <40-char sha of current main> \
        --message "BATCH-02D: apply registry patch" \
        --base-dir . \
        genesis_model/capability_registry.py tests/test_capability_registry.py

What it does
  1. reads each local file's bytes and writes a blob (utf-8 text or base64 binary)
  2. reads the current branch head ref and refuses to continue unless it equals
     --expect-head (cheap optimistic concurrency; a changed head means someone
     else pushed - reconcile, do not overwrite)
  3. builds one tree off that head's tree with all blobs
  4. creates one commit with the head as its single parent
  5. updates the ref only if it still points at the expected head (GitHub
     rejects a stale ref update with 422 -> report and stop, never force)

No force push. No secrets in output. Exit code 0 on success, non-zero otherwise.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"


def _req(method, url, token, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Authorization", "Bearer " + token)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
            return r.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            msg = json.loads(body).get("message", "")
        except Exception:
            msg = ""
        return e.code, {"message": msg}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Atomic multi-file commit via the GitHub Git Database API")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--expect-head", required=True, help="current head sha; refuse if it moved")
    ap.add_argument("--message", required=True)
    ap.add_argument("--base-dir", default=".")
    ap.add_argument("paths", nargs="+", help="repo-relative paths of files to publish")
    a = ap.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN is not set; cannot publish (nothing was sent).")
        return 2

    base = os.path.abspath(a.base_dir)
    blobs = []
    for rel in a.paths:
        full = os.path.join(base, rel)
        if not os.path.isfile(full):
            print("missing local file: %s" % rel)
            return 2
        raw = open(full, "rb").read()
        try:
            text = raw.decode("utf-8")
            payload = {"content": text, "encoding": "utf-8"}
        except UnicodeDecodeError:
            payload = {"content": base64.b64encode(raw).decode(), "encoding": "base64"}
        code, r = _req("POST", "%s/repos/%s/git/blobs" % (API, a.repo), token, payload)
        if code not in (200, 201) or not isinstance(r, dict) or "sha" not in r:
            print("blob failed for %s: HTTP %s %s" % (rel, code, (r or {}).get("message", "")))
            return 1
        blobs.append({"path": rel, "mode": "100644", "type": "blob", "sha": r["sha"]})
        print("blob %s %s" % (r["sha"][:10], rel))

    code, ref = _req("GET", "%s/repos¯%s/git/ref/heads/%s" % (API, a.repo, a.branch), token)
    if code != 200 or not isinstance(ref, dict):
        print("cannot read branch head: HTTP %s" % code)
        return 1
    head = ref["object"]["sha"]
    if head != a.expect_head:
        print("head moved: expected %s, found %s. Reconcile and retry; nothing published."
              % (a.expect_head, head))
        return 3

    code, head_commit = _req("GET", "%s/repos/%s/git/commits/%s" % (API, a.repo, head), token)
    if code != 200:
        print("cannot read head commit: HTTP %s" % code)
        return 1
    tree_sha = head_commit["tree"]["sha"]

    code, tree = _req("POST", "%s/repos/%s/git/trees" % (API, a.repo), token,
                      {"base_tree": tree_sha, "tree": blobs})
    if code not in (200, 201):
        print("tree failed: HTTP %s" % code)
        return 1

    code, commit = _req("POST", "%s/repos/%s/git/commits" % (API, a.repo), token,
                        {"message": a.message, "tree": tree["sha"], "parents": [head]})
    if code not in (200, 201):
        print("commit failed: HTTP %s" % code)
        return 1

    code, upd = _req("PATCH", "%s/repos/%s/git/refs/heads/%s" % (API, a.repo, a.branch), token,
                     {"sha": commit["sha"], "force": False})
    if code != 200:
        print("ref update rejected (HTTP %s) - not force pushed; head is %s" % (code, head))
        return 1
    print("published %s -> %s (%d files)" % (a.branch, commit["sha"], len(blobs)))
    print("check CI: https://github.com/%s/actions" % a.repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
