"""Low-bit quantisation primitives (pure Python; no torch required).

Implements BitNet-style ternary absmean quantisation, binary sign quantisation,
symmetric 4-bit quantisation, dequantisation and straight-through estimator
metadata for future PyTorch integration. No accuracy/benchmark claims.
"""
from __future__ import annotations

import math
from typing import Iterable

from .lowbit_codec import BinaryCodec, FourBitCodec, PatternCodec, TernaryCodec, measured_bits_per_weight


def _values(weights: Iterable[float]) -> list[float]:
    vals = [float(w) for w in weights]
    if not vals or any(not math.isfinite(v) for v in vals):
        raise ValueError("weights must be a non-empty finite sequence")
    return vals


def ternary_absmean_scale(weights: Iterable[float]) -> float:
    vals = _values(weights)
    return sum(abs(w) for w in vals) / len(vals) or 1.0


def quantize_ternary(weights: Iterable[float]) -> tuple[list[int], float]:
    vals = _values(weights)
    scale = ternary_absmean_scale(vals)
    q = [max(-1, min(1, int(round(w / scale)))) for w in vals]
    return q, scale


def dequantize_ternary(q: Iterable[int], scale: float) -> list[float]:
    if scale <= 0 or any(x not in (-1, 0, 1) for x in q):
        raise ValueError("invalid ternary input")
    return [x * scale for x in q]


def quantize_binary(weights: Iterable[float]) -> tuple[list[int], float]:
    vals = _values(weights)
    scale = sum(abs(w) for w in vals) / len(vals) or 1.0
    return [1 if w >= 0 else -1 for w in vals], scale


def quantize_four_bit(weights: Iterable[float], qmax: int = 7) -> tuple[list[int], float]:
    vals = _values(weights)
    if qmax < 1:
        raise ValueError("qmax must be positive")
    max_abs = max(abs(w) for w in vals)
    scale = max_abs / qmax if max_abs > 0 else 1.0
    q = [max(-qmax, min(qmax, int(round(w / scale)))) for w in vals]
    return q, scale


def dequantize_symmetric(q: Iterable[int], scale: float) -> list[float]:
    return [int(x) * scale for x in q]


def ste_forward(weights: Iterable[float], kind: str = "ternary") -> dict[str, object]:
    """Forward pass metadata for straight-through training (gradient passes as identity)."""
    vals = _values(weights)
    if kind == "ternary":
        q, scale = quantize_ternary(vals); dq = dequantize_ternary(q, scale)
    elif kind == "binary":
        q, scale = quantize_binary(vals); dq = dequantize_symmetric(q, scale)
    elif kind == "four_bit":
        q, scale = quantize_four_bit(vals); dq = dequantize_symmetric(q, scale)
    else:
        raise ValueError("unknown quantisation kind")
    return {"kind": kind, "quantized": q, "scale": scale, "dequantized": dq,
            "ste_gradient": "identity: dL/dW approx dL/dQ (for PyTorch autograd integration later)"}


def packed_size(weights: Iterable[float], kind: str = "ternary") -> dict[str, float]:
    vals = _values(weights)
    if kind == "ternary":
        q, _ = quantize_ternary(vals); data = TernaryCodec.pack(q)
    elif kind == "binary":
        q, _ = quantize_binary(vals); data = BinaryCodec.pack(q)
    elif kind == "four_bit":
        q, _ = quantize_four_bit(vals); data = FourBitCodec.pack([max(0, min(15, x + 8)) for x in q])
    elif kind == "pattern":
        q, _ = quantize_ternary(vals); data, _cb = PatternCodec(4, 15).encode(q)
    else:
        raise ValueError("unknown kind")
    return {"bytes": float(len(data)), "bits_per_weight": measured_bits_per_weight(data, len(vals))}


def quantisation_error(weights: Iterable[float], kind: str = "ternary") -> float:
    vals = _values(weights)
    out = ste_forward(vals, kind)
    dq = out["dequantized"]
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(vals, dq)) / len(vals))


__all__ = ["ternary_absmean_scale", "quantize_ternary", "dequantize_ternary", "quantize_binary",
           "quantize_four_bit", "dequantize_symmetric", "ste_forward", "packed_size", "quantisation_error"]
