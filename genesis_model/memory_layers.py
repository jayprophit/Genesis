"""Layered persistent memory (L0 sensory through L7 permanent archive), SQLite-backed.

Controlled promotion gates keep new claims/events distinct from verified facts,
procedures, approved model updates and permanent archive material.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import asdict, dataclass
from typing import Any

LAYERS = ("L0", "L1", "L2", "L3", "L4", "L5", "L6", "L7")
LAYER_NAMES = {
    "L0": "sensory", "L1": "working", "L2": "fast-neural", "L3": "episodic",
    "L4": "semantic", "L5": "procedural", "L6": "consolidated-model", "L7": "permanent-archive",
}
# forward-only controlled transitions (promotion)
TRANSITIONS = {
    "L0": {"L1", "L7"},
    "L1": {"L2", "L3", "L7"},
    "L2": {"L3", "L4", "L7"},
    "L3": {"L4", "L5", "L7"},
    "L4": {"L5", "L6", "L7"},
    "L5": {"L6", "L7"},
    "L6": {"L7"},
    "L7": set(),
}


class MemoryError(ValueError):
    pass


@dataclass
class MemoryItem:
    id: str
    layer: str
    content: str
    source: str
    source_hash: str
    kind: str
    confidence: float
    created_at: str
    valid_from: str | None
    valid_to: str | None
    evidence: list[str]
    key: str | None
    superseded_by: str | None
    version: int


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LayeredMemoryStore:
    """Durable SQLite memory store with provenance, audit and gated transitions."""

    def __init__(self, path: str = ":memory:"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init()

    def _init(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS memory_items (
          id TEXT PRIMARY KEY, layer TEXT NOT NULL, content TEXT NOT NULL,
          source TEXT NOT NULL, source_hash TEXT NOT NULL, kind TEXT NOT NULL,
          confidence REAL NOT NULL, created_at TEXT NOT NULL,
          valid_from TEXT, valid_to TEXT, evidence TEXT NOT NULL,
          key TEXT, superseded_by TEXT, version INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memory_audit (
          seq INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT, action TEXT NOT NULL,
          detail TEXT NOT NULL, at TEXT NOT NULL
        );
        """)
        self.conn.commit()

    def _audit(self, item_id: str | None, action: str, detail: str = "") -> None:
        self.conn.execute("INSERT INTO memory_audit(item_id,action,detail,at) VALUES (?,?,?,?)",
                          (item_id, action, detail, _now()))

    @staticmethod
    def _row(row: sqlite3.Row) -> MemoryItem:
        d = dict(row)
        d["evidence"] = json.loads(d["evidence"] or "[]")
        return MemoryItem(**d)

    def add(self, content: str, *, source: str, layer: str = "L0", kind: str = "claim",
            confidence: float = 0.5, key: str | None = None, evidence: list[str] | None = None,
            item_id: str | None = None, created_at: str | None = None,
            valid_from: str | None = None, valid_to: str | None = None) -> MemoryItem:
        if layer not in LAYERS:
            raise MemoryError("unknown memory layer")
        if not content.strip() or not source.strip():
            raise MemoryError("content and source required")
        if not 0.0 <= confidence <= 1.0:
            raise MemoryError("confidence must be 0..1")
        existing = self.conn.execute(
            "SELECT * FROM memory_items WHERE source=? AND content=? AND superseded_by IS NULL",
            (source.strip(), content.strip())).fetchone()
        if existing:
            self._audit(existing["id"], "duplicate_ignored", "semantic dedupe")
            self.conn.commit()
            return self._row(existing)
        iid = item_id or "mem-" + hashlib.sha256((source + "\0" + content + "\0" + str(time.time_ns())).encode()).hexdigest()[:16]
        ev = list(evidence or [])
        self.conn.execute(
            "INSERT INTO memory_items(id,layer,content,source,source_hash,kind,confidence,created_at,valid_from,valid_to,evidence,key,superseded_by,version) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (iid, layer, content.strip(), source.strip(), _sha(content.strip()), kind, float(confidence),
             created_at or _now(), valid_from, valid_to, json.dumps(ev), key, None))
        self._audit(iid, "added", layer + "/" + kind)
        self.conn.commit()
        return self.get(iid)

    def get(self, item_id: str) -> MemoryItem:
        row = self.conn.execute("SELECT * FROM memory_items WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise MemoryError("memory item not found")
        return self._row(row)

    def update_fields(self, item_id: str, **fields: Any) -> MemoryItem:
        item = self.get(item_id)
        allowed = {"content", "confidence", "evidence", "kind", "key", "valid_from", "valid_to"}
        if set(fields) - allowed:
            raise MemoryError("unsupported update field")
        for k, v in fields.items():
            if k == "evidence":
                v = json.dumps(list(v))
            self.conn.execute(f"UPDATE memory_items SET {k}=? WHERE id=?", (v, item_id))
        self.conn.execute("UPDATE memory_items SET version=version+1 WHERE id=?", (item_id,))
        self._audit(item_id, "updated", ",".join(sorted(fields)))
        self.conn.commit()
        return self.get(item_id)

    def promote(self, item_id: str, target_layer: str, *, evidence: list[str] | None = None,
                tested: bool = False, approved: bool = False) -> MemoryItem:
        item = self.get(item_id)
        if target_layer not in LAYERS:
            raise MemoryError("unknown target layer")
        if target_layer not in TRANSITIONS.get(item.layer, set()):
            raise MemoryError(f"transition {item.layer}->{target_layer} not permitted")
        ev = list(dict.fromkeys(item.evidence + list(evidence or [])))
        if target_layer == "L4":
            if not ev:
                raise MemoryError("semantic promotion requires evidence/source proof")
            if item.confidence < 0.5 and not ev:
                raise MemoryError("semantic promotion needs adequate confidence or evidence")
        if target_layer == "L5" and not tested:
            raise MemoryError("procedural memory requires tested=True")
        if target_layer == "L6" and not approved:
            raise MemoryError("consolidated model memory requires approval")
        if target_layer == "L7" and not item.source_hash:
            raise MemoryError("permanent archive needs source provenance")
        self.conn.execute("UPDATE memory_items SET layer=?, evidence=?, version=version+1 WHERE id=?",
                          (target_layer, json.dumps(ev), item_id))
        self._audit(item_id, "promoted", f"{item.layer}->{target_layer}")
        self.conn.commit()
        return self.get(item_id)

    def search(self, query: str, layers: list[str] | None = None, limit: int = 20) -> list[MemoryItem]:
        terms = [t.lower() for t in query.split() if t.strip()]
        sql = "SELECT * FROM memory_items WHERE superseded_by IS NULL"
        params: list[Any] = []
        if layers:
            sql += " AND layer IN (" + ",".join("?" for _ in layers) + ")"
            params.extend(layers)
        rows = [self._row(r) for r in self.conn.execute(sql + " ORDER BY confidence DESC, created_at DESC", params)]
        if not terms:
            return rows[:limit]
        scored = []
        for r in rows:
            hay = (r.content + " " + r.kind + " " + (r.key or "")).lower()
            score = sum(hay.count(t) for t in terms)
            if score:
                scored.append((score, r))
        scored.sort(key=lambda x: (-x[0], -x[1].confidence, x[1].id))
        return [r for _, r in scored[:limit]]

    def bitemporal_at(self, when: str, layers: list[str] | None = None) -> list[MemoryItem]:
        """Items valid at event time `when` (lexicographic ISO-8601 comparison)."""
        sql = "SELECT * FROM memory_items WHERE superseded_by IS NULL AND (valid_from IS NULL OR valid_from<=?) AND (valid_to IS NULL OR valid_to>?)"
        params: list[Any] = [when, when]
        if layers:
            sql += " AND layer IN (" + ",".join("?" for _ in layers) + ")"; params.extend(layers)
        return [self._row(r) for r in self.conn.execute(sql, params)]

    def conflicts(self, key: str) -> list[MemoryItem]:
        rows = self.conn.execute("SELECT * FROM memory_items WHERE key=? AND superseded_by IS NULL ORDER BY confidence DESC, created_at DESC", (key,)).fetchall()
        return [self._row(r) for r in rows]

    def resolve_conflict(self, key: str, winner_id: str) -> list[str]:
        rows = self.conflicts(key)
        if len(rows) < 2:
            return []
        if winner_id not in {r.id for r in rows}:
            raise MemoryError("winner must be one of the conflicting items")
        losers = [r.id for r in rows if r.id != winner_id]
        for lid in losers:
            self.conn.execute("UPDATE memory_items SET superseded_by=?, version=version+1 WHERE id=?", (winner_id, lid))
        self._audit(winner_id, "conflict_resolved", "superseded=" + ",".join(losers))
        self.conn.commit()
        return losers

    def delete_item(self, item_id: str) -> None:
        self.get(item_id)
        self.conn.execute("DELETE FROM memory_items WHERE id=?", (item_id,))
        self._audit(item_id, "deleted_user_request", "permanent removal")
        self.conn.commit()

    def audit_log(self, item_id: str | None = None) -> list[dict[str, Any]]:
        q = "SELECT * FROM memory_audit" + (" WHERE item_id=?" if item_id else "") + " ORDER BY seq"
        return [dict(r) for r in self.conn.execute(q, (item_id,) if item_id else ())]

    def stats(self) -> dict[str, int]:
        return {r["layer"]: r["n"] for r in self.conn.execute("SELECT layer, COUNT(*) n FROM memory_items GROUP BY layer")}

    def close(self) -> None:
        self.conn.close()


__all__ = ["LAYERS", "LAYER_NAMES", "TRANSITIONS", "MemoryError", "MemoryItem", "LayeredMemoryStore"]
