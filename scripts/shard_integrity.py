"""Cross-shard integrity checks + manifest for registry/requirements (F015/F016/F018).

  * F015 - per-shard content digests: every shard file gets a sha256 in the manifest.
  * F016 - cross-shard dependency existence + cycle detection.
  * F018 - one manifest (registry/requirements/manifest.json) written atomically
           (temp file + os.replace) and a report of leftover/unexpected files that
           an interrupted publication may have left behind.

Stdlib only, no network. Exit codes: 0 ok, 3 integrity error.

  python3 scripts/shard_integrity.py check   [SHARD_DIR]
  python3 scripts/shard_integrity.py manifest [SHARD_DIR] [--write]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "registry" / "requirements"
SHARD_RE = re.compile(r"^shard-(\d{4})\.json$")
MANIFEST = "manifest.json"
SCHEMA = "genesis.shard-manifest/v1"
# Dependencies may point at requirement ids (must exist) or at named parents
# from the capability registry (external, resolved elsewhere).
REQ_PREFIX = "GEN-REQ-"
EXTERNAL_PREFIXES = ("GEN-SYS-", "GEN-ENG-", "GEN-STREAM-", "GEN-BATCH-", "GEN-PART-")
EXTERNAL_ID_RE = re.compile(r"^GEN-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+$")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def list_shards(shard_dir: Path) -> tuple[list[Path], list[str]]:
    """Return (sorted shard paths, names of unexpected files that were ignored)."""
    shards, junk = [], []
    if not shard_dir.is_dir():
        return shards, junk
    for p in sorted(shard_dir.iterdir()):
        if p.is_dir():
            junk.append(p.name)
        elif SHARD_RE.match(p.name):
            shards.append(p)
        elif p.name != MANIFEST:
            junk.append(p.name)
    return shards, junk


def load_shards(shard_dir: Path) -> tuple[dict, dict, list[str]]:
    """Load all shards. Returns (by_id, per_file, errors)."""
    by_id: dict[str, tuple[dict, str]] = {}
    per_file: dict[str, dict] = {}
    errors: list[str] = []
    shards, _ = list_shards(shard_dir)
    if not shards:
        errors.append("no requirement shards found in %s" % shard_dir)
    for p in shards:
        raw = p.read_bytes()
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append("%s: invalid JSON (%s)" % (p.name, exc))
            continue
        if not isinstance(data, dict):
            errors.append("%s: expected shard object" % p.name)
            continue
        reqs = data.get("requirements")
        if not isinstance(reqs, list) or not reqs:
            errors.append("%s: no requirements list" % p.name)
            continue
        per_file[p.name] = {
            "sha256": sha256_bytes(raw),
            "bytes": len(raw),
            "shard": data.get("shard", p.stem),
            "batch": data.get("batch", ""),
            "count": len(reqs),
        }
        for r in reqs:
            rid = r.get("req_id") if isinstance(r, dict) else None
            if not isinstance(rid, str) or not rid.strip():
                errors.append("%s: requirement without req_id" % p.name)
                continue
            deps = r.get("dependencies")
            if not isinstance(deps, list) or not all(isinstance(d, str) and d.strip() for d in deps):
                errors.append("%s: invalid dependencies for %s" % (p.name, rid))
                continue
            if rid in by_id:
                errors.append("duplicate requirement id %s (%s and %s)" % (rid, by_id[rid][1], p.name))
                continue
            by_id[rid] = (r, p.name)
    return by_id, per_file, errors


def check_dependencies(by_id: dict) -> list[str]:
    errors: list[str] = []
    for rid, (r, fname) in sorted(by_id.items()):
        for dep in r.get("dependencies", []) or []:
            if dep == rid:
                errors.append("%s: depends on itself" % rid)
            elif dep in by_id:
                continue
            elif str(dep).startswith(REQ_PREFIX):
                errors.append("%s: dependency %s not found in any shard" % (rid, dep))
            elif not (str(dep).startswith(EXTERNAL_PREFIXES) or EXTERNAL_ID_RE.match(str(dep))):
                errors.append("%s: dependency %s is neither a requirement id nor a known external parent" % (rid, dep))
    return errors


def find_cycles(by_id: dict) -> list[list[str]]:
    """Return dependency cycles over requirement ids (deterministic order)."""
    graph = {rid: sorted(d for d in (r.get("dependencies") or []) if d in by_id)
             for rid, (r, _) in by_id.items()}
    WHITE, GREY, BLACK = 0, 1, 2
    color = {rid: WHITE for rid in graph}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        color[node] = GREY
        stack.append(node)
        for nxt in graph.get(node, []):
            if color[nxt] == GREY:
                cyc = stack[stack.index(nxt):] + [nxt]
                key = tuple(sorted(cyc))
                if key not in seen_cycles:
                    seen_cycles.add(key)
                    cycles.append(cyc)
            elif color[nxt] == WHITE:
                visit(nxt)
        stack.pop()
        color[node] = BLACK

    for rid in sorted(graph):
        if color[rid] == WHITE:
            visit(rid)
    return cycles


def _inspect(shard_dir: Path) -> tuple[list[str], dict, dict, list[str]]:
    by_id, per_file, errors = load_shards(shard_dir)
    errors = list(errors)
    errors += check_dependencies(by_id)
    for cyc in find_cycles(by_id):
        errors.append("dependency cycle: " + " -> ".join(cyc))
    _, junk = list_shards(shard_dir)
    for name in junk:
        errors.append("unexpected file in shard directory (leftover from an interrupted publish?): %s" % name)
    return errors, by_id, per_file, junk


def check(shard_dir: Path) -> tuple[list[str], dict]:
    errors, _, per_file, _ = _inspect(shard_dir)
    return errors, per_file


def build_manifest(shard_dir: Path, *, strict: bool = False) -> dict:
    errors, by_id, per_file, junk = _inspect(shard_dir)
    if strict and errors:
        raise ValueError("; ".join(errors))
    digest_src = "".join("%s:%s\n" % (name, per_file[name]["sha256"]) for name in sorted(per_file))
    return {
        "schema": SCHEMA,
        "shards": [dict(name=name, **per_file[name]) for name in sorted(per_file)],
        "totals": {"shards": len(per_file), "requirements": len(by_id)},
        "shards_digest": sha256_bytes(digest_src.encode("utf-8")),
        "ignored_unexpected_files": junk,
    }


def write_manifest(shard_dir: Path) -> Path:
    """Atomic write: temp file in the same directory, then os.replace."""
    man = build_manifest(shard_dir, strict=True)
    target = shard_dir / MANIFEST
    tmp = shard_dir / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return target


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Shard integrity checks + manifest (F015/F016/F018)")
    ap.add_argument("cmd", choices=["check", "manifest"])
    ap.add_argument("shard_dir", nargs="?", type=Path, default=DEFAULT_DIR)
    ap.add_argument("--write", action="store_true", help="manifest: write manifest.json atomically")
    args = ap.parse_args(argv)

    if args.cmd == "check":
        errors, per_file = check(args.shard_dir)
        for e in errors:
            print("ERROR: " + e)
        n = sum(v["count"] for v in per_file.values())
        print("checked %d shards, %d requirements, %d error(s)" % (len(per_file), n, len(errors)))
        return 3 if errors else 0

    try:
        if args.write:
            print("wrote %s" % write_manifest(args.shard_dir))
        else:
            print(json.dumps(build_manifest(args.shard_dir, strict=True), indent=2, sort_keys=True))
    except (ValueError, OSError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
