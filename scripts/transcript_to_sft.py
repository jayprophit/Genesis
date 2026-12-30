"""Turn the absorbed ChatGPT transcript into base / SFT train / test JSONL.

Input : a markdown transcript whose turns are headed
        ``## Turn N — You said`` / ``## Turn N — ChatGPT said``
        (as produced for GENESIS_CHINESE_ROBOTICS_PLATFORMS_CONVERSATION_2026-12-28.md).
Output: three JSONL files plus a manifest with sha256 digests:
        <out>/base.jsonl   - {"text": ...} plain-text chunks for continued pre-training
        <out>/train.jsonl  - {"messages": [{user}, {assistant}], "meta": ...}
        <out>/test.jsonl   - same format, held-out turns (last --test-turns assistant turns)
        <out>/manifest.json

Rules
  * stdlib only, deterministic (no randomness, no timestamps in content).
  * Source material is proposal/research text, NOT verified engineering data; each
    record carries ``"source": "absorbed-chatgpt-conversation"`` and
    ``"provenance": "proposal_only"`` so downstream training/eval never mistakes it
    for implementation evidence.
  * Long messages are chunked: the first chunk is paired with the user turn, later
    chunks use a short ``Continue.`` prompt and are tagged kind=continuation.
  * Boilerplate link citations ``[n] (url)`` are dropped (they carry no content).

Usage: python3 scripts/transcript_to_sft.py TRANSCRIPT.md [--out data/sft/conversation]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

TURN_RE = re.compile(r"^## Turn (\d+) — (You|ChatGPT) said\s*$")
CITE_RE = re.compile(r"\[\d+\]\s*\(https?://[^)\s]+\)")
CITE_BARE_RE = re.compile(r"\[\d+\](?!\()")
WS_RE = re.compile(r"[ \t]+\n")
MAX_USER = 2000
MAX_ASSIST = 1800


def parse_turns(md: str) -> list[dict]:
    turns: list[dict] = []
    cur = None
    for line in md.splitlines():
        m = TURN_RE.match(line.strip())
        if m:
            if cur is not None:
                turns.append(cur)
            cur = {"turn": int(m.group(1)), "role": "user" if m.group(2) == "You" else "assistant", "lines": []}
        elif cur is not None:
            cur["lines"].append(line)
    if cur is not None:
        turns.append(cur)
    out = []
    for t in turns:
        text = "\n".join(t["lines"]).strip()
        text = CITE_RE.sub("", text)
        text = CITE_BARE_RE.sub("", text)
        text = WS_RE.sub("\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if text:
            out.append({"turn": t["turn"], "role": t["role"], "text": text})
    return out


def chunk(text: str, limit: int) -> list[str]:
    """Split on blank lines / sentence boundaries, never mid-word where avoidable."""
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    buf = ""
    for para in text.split("\n"):
        while len(para) > limit:
            if buf:
                parts.append(buf.strip())
                buf = ""
            cut = para.rfind(". ", 0, limit)
            cut = cut + 1 if cut > limit // 2 else limit
            parts.append(para[:cut].strip())
            para = para[cut:].strip()
        if len(buf) + len(para) + 1 > limit and buf:
            parts.append(buf.strip())
            buf = para
        else:
            buf = (buf + "\n" + para) if buf else para
    if buf.strip():
        parts.append(buf.strip())
    return [p for p in parts if p]


def pairs(turns: list[dict]) -> list[tuple[dict, dict]]:
    out = []
    pending_user = None
    for t in turns:
        if t["role"] == "user":
            pending_user = t
        elif pending_user is not None:
            out.append((pending_user, t))
            pending_user = None
    return out


def build(turns: list[dict], test_turns: int):
    ps = pairs(turns)
    if not ps:
        return [], [], []
    cut = max(0, len(ps) - test_turns) if test_turns > 0 else len(ps)
    base, train, test = [], [], []

    def strip_heading(s: str) -> str:
        return s

    for idx, (u, a) in enumerate(ps):
        split = "test" if idx >= cut else "train"
        u_chunks = chunk(u["text"], MAX_USER)
        a_chunks = chunk(a["text"], MAX_ASSIST)
        for ci, ac in enumerate(a_chunks):
            if ci == 0:
                msgs = [
                    {"role": "user", "content": u_chunks[0] + ("\n\n[continued]" if len(u_chunks) > 1 else "")},
                    {"role": "assistant", "content": ac},
                ]
                kind = "answer"
            else:
                msgs = [
                    {"role": "user", "content": "Continue."},
                    {"role": "assistant", "content": ac},
                ]
                kind = "continuation"
            rec = {
                "messages": msgs,
                "meta": {
                    "turn": a["turn"],
                    "pair_index": idx,
                    "kind": kind,
                    "part": ci,
                    "parts": len(a_chunks),
                    "source": "absorbed-chatgpt-conversation",
                    "provenance": "proposal_only",
                    "split": split,
                },
            }
            (test if split == "test" else train).append(rec)
        for uc in u_chunks:
            base.append({"text": uc, "meta": {"turn": u["turn"], "role": "user", "source": "absorbed-chatgpt-conversation", "provenance": "proposal_only"}})
        for ac in a_chunks:
            base.append({"text": ac, "meta": {"turn": a["turn"], "role": "assistant", "source": "absorbed-chatgpt-conversation", "provenance": "proposal_only"}})
    return base, train, test


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcript", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/sft/conversation"))
    ap.add_argument("--test-turns", type=int, default=2, help="held-out assistant turns at the end")
    args = ap.parse_args(argv)

    md = args.transcript.read_text(encoding="utf-8")
    turns = parse_turns(md)
    base, train, test = build(turns, args.test_turns)
    args.out.mkdir(parents=True, exist_ok=True)
    files = {"base": base, "train": train, "test": test}
    manifest = {
        "schema": "genesis.conversation-sft/v1",
        "source_file": args.transcript.name,
        "source_sha256": hashlib.sha256(md.encode("utf-8")).hexdigest(),
        "provenance": "proposal_only",
        "note": "Absorbed third-party conversation text. Research/proposal material only; not implementation evidence. Third-party chat text: check the source terms before redistributing.",
        "counts": {},
        "files": {},
    }
    for name, rows in files.items():
        p = args.out / (name + ".jsonl")
        write_jsonl(p, rows)
        manifest["counts"][name] = len(rows)
        manifest["files"][name + ".jsonl"] = {"bytes": p.stat().st_size, "sha256": sha256(p)}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("turns=%d pairs=%d base=%d train=%d test=%d -> %s"
          % (len(turns), len(pairs(turns)), len(base), len(train), len(test), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
