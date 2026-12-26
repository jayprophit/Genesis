"""Hybrid vector + keyword + graph (GraphRAG-style) memory (stdlib only).

Deterministic feature-hashing vectors, cosine similarity, lexical matching and
typed graph links. This is a local retrieval substrate, not a trained embedding
model or an external vector database.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from typing import Any

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if len(t) >= 2]


def embed(text: str, dim: int = 64) -> list[float]:
    if dim < 4:
        raise ValueError("dim must be >= 4")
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
    def __init__(self, dim: int = 64):
        if dim < 4:
            raise ValueError("dim must be >= 4")
        self.dim = dim
        self.records: dict[str, MemoryRecord] = {}

    def add(self, record_id: str, text: str, tags: list[str] | None = None, importance: float = 1.0) -> MemoryRecord:
        if not record_id.strip() or record_id in self.records:
            raise ValueError("record id required and unique")
        if not text.strip():
            raise ValueError("text required")
        if not 0.0 <= importance <= 10.0:
            raise ValueError("importance must be 0..10")
        r = MemoryRecord(record_id, text, list(tags or []), float(importance), tokenize(text), embed(text, self.dim))
        self.records[record_id] = r
        return r

    def link(self, src: str, dst: str, relation: str) -> None:
        if src == dst:
            raise ValueError("self links not allowed")
        if src not in self.records or dst not in self.records:
            raise ValueError("both records must exist")
        if not relation.strip():
            raise ValueError("relation required")
        self.records[src].links.setdefault(relation, set()).add(dst)

    def neighbours(self, record_id: str, relation: str | None = None) -> list[str]:
        if record_id not in self.records:
            raise ValueError("record not found")
        links = self.records[record_id].links
        if relation is not None:
            return sorted(links.get(relation, set()))
        return sorted(set().union(*links.values()) if links else set())

    def delete(self, record_id: str) -> None:
        if record_id not in self.records:
            raise ValueError("record not found")
        del self.records[record_id]
        for r in self.records.values():
            for rel in list(r.links):
                r.links[rel].discard(record_id)
                if not r.links[rel]:
                    del r.links[rel]

    def search(self, query: str, k: int = 5, alpha: float = 0.6, beta: float = 0.3, gamma: float = 0.1) -> list[dict[str, Any]]:
        if k <= 0:
            raise ValueError("k must be positive")
        if abs(alpha + beta + gamma - 1.0) > 1e-9 or min(alpha, beta, gamma) < 0:
            raise ValueError("alpha+beta+gamma must equal 1 and be non-negative")
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        q_vec = embed(query, self.dim)
        base: dict[str, float] = {}
        comps: dict[str, dict[str, float]] = {}
        for rid, r in self.records.items():
            cos = max(0.0, cosine(q_vec, r.vector))
            lex = lexical_overlap(q_tokens, r.tokens)
            imp = r.importance / 10.0
            base[rid] = alpha * cos + beta * lex + gamma * imp
            comps[rid] = {"cosine": round(cos, 6), "lexical": round(lex, 6), "importance": round(imp, 6), "graph": 0.0}
        # One-hop graph expansion: linked neighbours receive a capped bonus from strong seeds.
        seed_cut = 0.15
        for rid in sorted(self.records):
            if base[rid] <= seed_cut:
                continue
            for nb in self.neighbours(rid):
                if nb in base:
                    bonus = min(0.2, base[rid] * 0.25)
                    base[nb] += bonus
                    comps[nb]["graph"] = round(comps[nb]["graph"] + bonus, 6)
        ranked = sorted(base.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
        return [{"id": rid, "score": round(score, 6), "components": comps[rid]} for rid, score in ranked]

    def stats(self) -> dict[str, int]:
        edges = sum(len(dsts) for r in self.records.values() for dsts in r.links.values())
        return {"records": len(self.records), "edges": edges, "dim": self.dim}


__all__ = ["tokenize", "embed", "cosine", "lexical_overlap", "MemoryRecord", "HybridGraphMemory"]
