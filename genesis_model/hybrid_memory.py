"""Hybrid vector + keyword + graph (GraphRAG-style) memory (stdlib only).

Deterministic feature-hashing vectors, cosine similarity, lexical matching and
typed graph links. This is a local retrieval substrate, not a trained embedding
model or an external vector database.
"""
from __future__ import annotations

import hashlib
import math
import re
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

_TOKEN = re.compile(r"[a-z0-9]+")
_MAX_DIMENSION = 4096
_GRAPH_BONUS_CAP = 0.2
_SEED_CUT = 0.15


def _utf8(value: Any, label: str, *, nonempty: bool = True) -> str:
    if not isinstance(value, str) or (nonempty and not value.strip()):
        raise ValueError(f"{label} must be {'nonempty ' if nonempty else ''}text")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ValueError(f"{label} must be valid UTF-8 text") from None
    return value


def _dimension(dim: Any) -> int:
    if type(dim) is not int or not 4 <= dim <= _MAX_DIMENSION:
        raise ValueError(f"dim must be an integer in 4..{_MAX_DIMENSION}")
    return dim


def _number(value: Any, label: str, maximum: float) -> float:
    # Test the range before converting so huge integers fail as ValueError.
    if type(value) not in (int, float) or not 0 <= value <= maximum or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number in 0..{maximum}")
    return float(value)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(_utf8(text, "text", nonempty=False).lower()) if len(t) >= 2]


def embed(text: str, dim: int = 64) -> list[float]:
    dim = _dimension(dim)
    vec = [0.0] * dim
    for tok in tokenize(text):
        h = hashlib.sha256(tok.encode()).digest()
        idx = int.from_bytes(h[:4], "big") % dim
        sign = 1.0 if h[4] & 1 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec] if norm else vec


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vector dimensions differ")
    return sum(x * y for x, y in zip(a, b))


def lexical_overlap(query_tokens: list[str], doc_tokens: list[str]) -> float:
    q, d = set(query_tokens), set(doc_tokens)
    if not q or not d:
        return 0.0
    return len(q & d) / len(q)


@dataclass
class MemoryRecord:
    id: str
    text: str
    tags: list[str] = field(default_factory=list)
    importance: float = 1.0
    tokens: list[str] = field(default_factory=list)
    vector: list[float] = field(default_factory=list)
    links: dict[str, set[str]] = field(default_factory=dict)


class HybridGraphMemory:
    """Local feature-hash retrieval; scores are heuristics, not verified truth.

    Public records and add receipts are detached snapshots. Only validated
    add/link/delete operations mutate the internal index. Graph expansion is
    one hop from the immutable pre-expansion score table, with a total per-hit
    bonus cap (not a separate cap for every incoming link).
    """

    def __init__(self, dim: int = 64):
        self._dim = _dimension(dim)
        self._records: dict[str, MemoryRecord] = {}

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def records(self) -> dict[str, MemoryRecord]:
        return deepcopy(self._records)

    def __contains__(self, record_id: str) -> bool:
        return isinstance(record_id, str) and record_id in self._records

    def record_ids(self) -> tuple[str, ...]:
        return tuple(self._records)

    def validate_add(self, record_id: str, text: str, tags: list[str] | None = None,
                     importance: float = 1.0) -> list[str]:
        """Prevalidate graph metadata without changing the graph or a store."""
        _utf8(record_id, "record id")
        if record_id in self._records:
            raise ValueError("record id required and unique")
        _utf8(text, "text")
        _number(importance, "importance", 10.0)
        if tags is None:
            return []
        if not isinstance(tags, list):
            raise ValueError("tags must be a list of nonempty strings")
        return [_utf8(tag, "tag") for tag in tags]

    def add(self, record_id: str, text: str, tags: list[str] | None = None, importance: float = 1.0) -> MemoryRecord:
        clean_tags = self.validate_add(record_id, text, tags, importance)
        r = MemoryRecord(record_id, text, clean_tags, float(importance),
                         tokenize(text), embed(text, self.dim))
        self._records[record_id] = r
        return deepcopy(r)

    def link(self, src: str, dst: str, relation: str) -> None:
        _utf8(src, "source id"); _utf8(dst, "destination id")
        _utf8(relation, "relation")
        if src == dst:
            raise ValueError("self links not allowed")
        if src not in self._records or dst not in self._records:
            raise ValueError("both records must exist")
        self._records[src].links.setdefault(relation, set()).add(dst)

    def neighbours(self, record_id: str, relation: str | None = None) -> list[str]:
        _utf8(record_id, "record id")
        if record_id not in self._records:
            raise ValueError("record not found")
        links = self._records[record_id].links
        if relation is not None:
            _utf8(relation, "relation")
            return sorted(links.get(relation, set()))
        return sorted(set().union(*links.values()) if links else set())

    def delete(self, record_id: str) -> None:
        _utf8(record_id, "record id")
        if record_id not in self._records:
            raise ValueError("record not found")
        del self._records[record_id]
        for r in self._records.values():
            for rel in list(r.links):
                r.links[rel].discard(record_id)
                if not r.links[rel]:
                    del r.links[rel]

    def search(self, query: str, k: int = 5, alpha: float = 0.6, beta: float = 0.3, gamma: float = 0.1) -> list[dict[str, Any]]:
        if type(k) is not int or k <= 0:
            raise ValueError("k must be a positive integer")
        alpha, beta, gamma = (_number(w, "weight", 1.0) for w in (alpha, beta, gamma))
        if abs(alpha + beta + gamma - 1.0) > 1e-9:
            raise ValueError("alpha+beta+gamma must equal 1 and be non-negative")
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        q_vec = embed(query, self.dim)
        base: dict[str, float] = {}
        comps: dict[str, dict[str, float]] = {}
        for rid, r in self._records.items():
            cos = min(1.0, max(0.0, cosine(q_vec, r.vector)))
            lex = lexical_overlap(q_tokens, r.tokens)
            imp = r.importance / 10.0
            base[rid] = alpha * cos + beta * lex + gamma * imp
            comps[rid] = {"cosine": round(cos, 6), "lexical": round(lex, 6), "importance": round(imp, 6), "graph": 0.0}
        # A bonus must never turn a neighbour into a seed in this same search.
        # Keep base scores untouched and cap cumulative fan-in per destination.
        graph: dict[str, float] = dict.fromkeys(base, 0.0)
        for rid in sorted(base):
            if base[rid] <= _SEED_CUT:
                continue
            for nb in self.neighbours(rid):
                bonus = min(_GRAPH_BONUS_CAP, base[rid] * 0.25)
                graph[nb] = min(_GRAPH_BONUS_CAP, graph[nb] + bonus)
        for rid in base:
            comps[rid]["graph"] = round(graph[rid], 6)
        ranked = sorted(((rid, score + graph[rid]) for rid, score in base.items()),
                        key=lambda kv: (-kv[1], kv[0]))[:k]
        return [{"id": rid, "score": round(score, 6), "components": comps[rid]} for rid, score in ranked]

    def stats(self) -> dict[str, int]:
        edges = sum(len(dsts) for r in self._records.values() for dsts in r.links.values())
        return {"records": len(self._records), "edges": edges, "dim": self.dim}


__all__ = ["tokenize", "embed", "cosine", "lexical_overlap", "MemoryRecord", "HybridGraphMemory"]
