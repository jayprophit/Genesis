"""Tests for scripts/transcript_to_sft.py (stdlib unittest, offline)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import transcript_to_sft as t2s  # noqa: E402

SAMPLE = """# Transcript

## Turn 1 — You said

What are the six platforms? [1] (https://example.com/a)

## Turn 2 — ChatGPT said

Unitree, AgiBot, UBTECH.

## Turn 3 — You said

And engines?

## Turn 4 — ChatGPT said

Seventeen engines [2] (https://example.com/b) in total.
"""


class TranscriptToSftTests(unittest.TestCase):
    def test_parse_and_strip_citations(self):
        turns = t2s.parse_turns(SAMPLE)
        self.assertEqual([t["role"] for t in turns], ["user", "assistant", "user", "assistant"])
        self.assertNotIn("https://example.com", turns[0]["text"])
        self.assertEqual(turns[1]["text"], "Unitree, AgiBot, UBTECH.")

    def test_pairs_and_split(self):
        turns = t2s.parse_turns(SAMPLE)
        base, train, test = t2s.build(turns, test_turns=1)
        self.assertEqual(len(train), 1)
        self.assertEqual(len(test), 1)
        self.assertEqual(test[0]["meta"]["turn"], 4)
        self.assertEqual(train[0]["messages"][0]["role"], "user")
        self.assertEqual(train[0]["messages"][1]["role"], "assistant")
        self.assertEqual(len(base), 4)

    def test_chunk_limits(self):
        text = "\n".join("Sentence number %d is here." % i for i in range(400))
        parts = t2s.chunk(text, 300)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 300 for p in parts))
        self.assertEqual(" ".join(parts).split(), text.split())

    def test_provenance_and_determinism(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "t.md"
            src.write_text(SAMPLE, encoding="utf-8")
            out1 = Path(td) / "a"
            out2 = Path(td) / "b"
            self.assertEqual(t2s.main([str(src), "--out", str(out1)]), 0)
            self.assertEqual(t2s.main([str(src), "--out", str(out2)]), 0)
            for name in ("base.jsonl", "train.jsonl", "test.jsonl"):
                self.assertEqual((out1 / name).read_bytes(), (out2 / name).read_bytes())
            rows = [json.loads(l) for l in (out1 / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertTrue(all(r["meta"]["provenance"] == "proposal_only" for r in rows))
            man = json.loads((out1 / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(man["schema"], "genesis.conversation-sft/v1")
            self.assertEqual(man["counts"]["train"], len(rows))


if __name__ == "__main__":
    unittest.main()
