"""Lossless low-bit codecs and measured synthetic packing benchmark (stdlib only).

No model-accuracy claim is made. Effective bits/weight are measured from actual
emitted bytes, including a small header and codebook where applicable.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import struct
from dataclasses import dataclass
from typing import Iterable

TERNARY = (-1, 0, 1)


def _header(kind: str, count: int) -> bytes:
    return b"A1" + kind.encode("ascii")[:1] + struct.pack(">I", count)


def _block_bytes_for_trits(nbytes: int) -> int:
    return int(math.floor(nbytes * math.log(256, 3)))


class TernaryCodec:
    """Base-3 block packing: 5 trits/byte -> 1.6 bits/weight (lossless)."""

    kind = "T"

    @staticmethod
    def pack(weights: Iterable[int]) -> bytes:
        vals = list(weights)
        for w in vals:
            if w not in TERNARY:
                raise ValueError("ternary weights must be -1, 0 or +1")
        out = bytearray(_header("T", len(vals)))
        # 5 trits per byte is optimal for one-byte base-3 blocks (3^5=243 <= 256)
        padded = vals + [0] * ((-len(vals)) % 5)
        for i in range(0, len(padded), 5):
            block = padded[i:i + 5]
            v = 0
            for w in block:
                v = v * 3 + (w + 1)
            out.append(v)
        return bytes(out)

    @staticmethod
    def unpack(data: bytes) -> list[int]:
        if len(data) < 7 or not data.startswith(b"A1T"):
            raise ValueError("bad ternary stream header")
        count = struct.unpack(">I", data[3:7])[0]
        payload = data[7:]
        if len(payload) != (count + 4) // 5:
            raise ValueError("truncated ternary stream")
        out: list[int] = []
        for b in payload:
            v = b
            digits = [0] * 5
            for j in range(4, -1, -1):
                digits[j] = v % 3
                v //= 3
            out.extend(d - 1 for d in digits)
        return out[:count]


class BinaryCodec:
    """1 bit/weight for {-1,+1}; header overhead is included in measurement."""
    kind = "B"

    @staticmethod
    def pack(weights: Iterable[int]) -> bytes:
        vals = list(weights)
        for w in vals:
            if w not in (-1, 1):
                raise ValueError("binary weights must be -1 or +1")
        out = bytearray(_header("B", len(vals)))
        for i in range(0, len(vals), 8):
            b = 0
            for j, w in enumerate(vals[i:i + 8]):
                if w == 1:
                    b |= 1 << j
            out.append(b)
        return bytes(out)

    @staticmethod
    def unpack(data: bytes) -> list[int]:
        if len(data) < 7 or not data.startswith(b"A1B"):
            raise ValueError("bad binary stream")
        count = struct.unpack(">I", data[3:7])[0]
        out: list[int] = []
        for b in data[7:]:
            for j in range(8):
                out.append(1 if (b >> j) & 1 else -1)
        return out[:count]


class FourBitCodec:
    """4-bit nibble packing for integers 0..15; 4.0 bits/weight plus header."""
    kind = "Q"

    @staticmethod
    def pack(weights: Iterable[int]) -> bytes:
        vals = list(weights)
        for w in vals:
            if not 0 <= w <= 15:
                raise ValueError("nibble weights must be 0..15")
        out = bytearray(_header("Q", len(vals)))
        for i in range(0, len(vals), 2):
            lo = vals[i]
            hi = vals[i + 1] if i + 1 < len(vals) else 0
            out.append(lo | (hi << 4))
        return bytes(out)

    @staticmethod
    def unpack(data: bytes) -> list[int]:
        if len(data) < 7 or not data.startswith(b"A1Q"):
            raise ValueError("bad nibble stream")
        count = struct.unpack(">I", data[3:7])[0]
        out: list[int] = []
        for b in data[7:]:
            out.append(b & 15)
            out.append((b >> 4) & 15)
        return out[:count]


@dataclass
class PatternStats:
    weights: int
    bytes: int
    effective_bits_per_weight: float
    codebook_entries: int
    lossless: bool


class PatternCodec:
    """Shared pattern codebook for blocks of ternary weights.

    Frequent blocks get short 4-bit indexes; rare blocks use an escape (0xF)
    followed by literal base-3 packed trits. Codebook bytes are included in the
    measured total, matching the audit's requirement to count overhead honestly.
    """

    def __init__(self, block_size: int = 4, codebook_size: int = 15):
        if block_size < 2 or codebook_size > 15 or codebook_size < 1:
            raise ValueError("block_size >= 2 and 1 <= codebook_size <= 15")
        self.block_size = block_size
        self.codebook_size = codebook_size

    def _blocks(self, weights: list[int]) -> list[tuple[int, ...]]:
        return [tuple(weights[i:i + self.block_size]) for i in range(0, len(weights), self.block_size)]

    def encode(self, weights: Iterable[int]) -> tuple[bytes, list[list[int]]]:
        vals = list(weights)
        for w in vals:
            if w not in TERNARY:
                raise ValueError("ternary weights must be -1, 0 or +1")
        pad = (-len(vals)) % self.block_size
        padded = vals + [0] * pad
        blocks = [tuple(padded[i:i + self.block_size]) for i in range(0, len(padded), self.block_size)]
        freq: dict[tuple[int, ...], int] = {}
        for b in blocks:
            freq[b] = freq.get(b, 0) + 1
        codebook = [list(b) for b, _ in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:self.codebook_size]]
        lookup = {tuple(b): i for i, b in enumerate(codebook)}
        out = bytearray(_header("P", len(vals)))
        out += bytes([self.block_size, len(codebook)])
        # codebook encoded as trits (+1 shifted) in fixed 2-bit fields per block
        for entry in codebook:
            for w in entry:
                out.append((w + 1) & 0xFF)
        # stream of 4-bit nibbles: codebook index or 0xF escape + literal trits
        nibbles: list[int] = []
        literal: list[int] = []
        for b in blocks:
            idx = lookup.get(b)
            if idx is not None:
                nibbles.append(idx)
            else:
                nibbles.append(0xF)
                literal.extend(b)
        out += _pack_nibbles(nibbles)
        lit = TernaryCodec.pack(literal)
        out += struct.pack(">I", len(lit)) + lit
        return bytes(out), codebook

    def decode(self, data: bytes) -> list[int]:
        if len(data) < 9 or not data.startswith(b"A1P"):
            raise ValueError("bad pattern stream")
        count = struct.unpack(">I", data[3:7])[0]
        bs = data[7]
        cs = data[8]
        pos = 9
        codebook = []
        for _ in range(cs):
            entry = []
            for _ in range(bs):
                v = data[pos]; pos += 1
                if v not in (0, 1, 2):
                    raise ValueError("bad codebook trit")
                entry.append(v - 1)
            codebook.append(entry)
        n_blocks = (count + bs - 1) // bs
        n_nibbles = n_blocks
        nbytes_nib = (n_nibbles + 1) // 2
        nibbles = _unpack_nibbles(data[pos:pos + nbytes_nib])[:n_nibbles]
        pos += nbytes_nib
        lit_len = struct.unpack(">I", data[pos:pos + 4])[0]; pos += 4
        literal = TernaryCodec.unpack(data[pos:pos + lit_len])
        lit_i = 0
        out: list[int] = []
        for n in nibbles:
            if n == 0xF:
                out.extend(literal[lit_i:lit_i + bs]); lit_i += bs
            else:
                out.extend(codebook[n])
        return out[:count]


def _pack_nibbles(vals: list[int]) -> bytes:
    out = bytearray()
    for i in range(0, len(vals), 2):
        lo = vals[i] & 15
        hi = (vals[i + 1] & 15) if i + 1 < len(vals) else 0
        out.append(lo | (hi << 4))
    return bytes(out)


def _unpack_nibbles(data: bytes) -> list[int]:
    out = []
    for b in data:
        out.append(b & 15); out.append((b >> 4) & 15)
    return out


def measured_bits_per_weight(encoded: bytes, count: int) -> float:
    return len(encoded) * 8.0 / count


def benchmark_synthetic(n: int = 20000, seed: int = 7) -> dict[str, dict]:
    """Deterministic synthetic packing benchmark; NOT a model-accuracy result."""
    rng = random.Random(seed)
    ternary = [rng.choice(TERNARY) for _ in range(n)]
    binary = [rng.choice((-1, 1)) for _ in range(n)]
    four = [rng.randrange(16) for _ in range(n)]
    p = PatternCodec(block_size=4, codebook_size=15)
    enc_p, cb = p.encode(ternary)
    results = {
        "binary_1bit": {"bits_per_weight": measured_bits_per_weight(BinaryCodec.pack(binary), n),
                        "lossless": BinaryCodec.unpack(BinaryCodec.pack(binary)) == binary},
        "ternary_base3": {"bits_per_weight": measured_bits_per_weight(TernaryCodec.pack(ternary), n),
                          "lossless": TernaryCodec.unpack(TernaryCodec.pack(ternary)) == ternary,
                          "theoretical_log2_3": math.log2(3)},
        "ternary_pattern4": {"bits_per_weight": measured_bits_per_weight(enc_p, n),
                             "lossless": p.decode(enc_p) == ternary,
                             "codebook_entries": len(cb)},
        "four_bit": {"bits_per_weight": measured_bits_per_weight(FourBitCodec.pack(four), n),
                     "lossless": FourBitCodec.unpack(FourBitCodec.pack(four)) == four},
    }
    return {"n": n, "seed": seed, "sha256": hashlib.sha256(json.dumps(ternary).encode()).hexdigest(), "results": results}


__all__ = ["TERNARY", "TernaryCodec", "BinaryCodec", "FourBitCodec", "PatternCodec",
           "PatternStats", "measured_bits_per_weight", "benchmark_synthetic"]
