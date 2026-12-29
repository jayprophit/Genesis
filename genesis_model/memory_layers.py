"""Layered persistent memory (L0 sensory through L7 permanent archive), SQLite-backed.

Controlled promotion gates keep new claims/events distinct from verified facts,
procedures, approved model updates and permanent archive material.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime
import sqlite3
import time
from dataclasses import asdict, dataclass
from functools import wraps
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


def _confidence(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise MemoryError("confidence must be a finite number in 0..1")
    return float(value)


def _evidence(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise MemoryError("evidence must be a list of nonempty reference strings")
    return list(dict.fromkeys(value))


def _text_required(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MemoryError(label + " required")
    return value.strip()


def _optional_text(value: Any, label: str) -> str | None:
    return None if value is None else _text_required(value, label)


def _event_time(value, label):
    """Canonical UTC instant for date-only or exactly UTC-second input."""
    if not isinstance(value, str):
        raise MemoryError(label + " requires a UTC date or timestamp")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        value += "T00:00:00Z"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        raise MemoryError(label + " requires a UTC date or timestamp")
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise MemoryError(label + " is not a real UTC instant") from exc
    return value


def _validate_interval(start, end):
    a = None if start is None else _event_time(start, "valid_from")
    b = None if end is None else _event_time(end, "valid_to")
    if a is not None and b is not None and a >= b:
        raise MemoryError("valid_from must precede valid_to")
    return a, b


def _write_transaction(method):
    """Serialize the validation read, mutation and audit as one SQLite write."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        # Refuse to nest in a caller-owned raw SQLite transaction; never
        # commit or roll back work the caller started on the exposed handle.
        if self.conn.in_transaction:
            raise MemoryError("memory write requires its own transaction")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            result = method(self, *args, **kwargs)
            self.conn.commit()
            return result
        except BaseException:
            if self.conn.in_transaction:
                self.conn.rollback()
            raise
    return wrapped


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
        if not isinstance(d["content"], str) or _sha(d["content"]) != d["source_hash"]:
            raise MemoryError("stored content hash mismatch; explicit recovery required")
        _confidence(d["confidence"])
        _validate_interval(d["valid_from"], d["valid_to"])
        try:
            d["evidence"] = _evidence(json.loads(d["evidence"] or "[]"))
        except (ValueError, TypeError) as exc:
            raise MemoryError("invalid stored evidence references") from exc
        return MemoryItem(**d)

    @_write_transaction
    def add(self, content: str, *, source: str, layer: str = "L0", kind: str = "claim",
            confidence: float = 0.5, key: str | None = None, evidence: list[str] | None = None,
            item_id: str | None = None, created_at: str | None = None,
            valid_from: str | None = None, valid_to: str | None = None) -> MemoryItem:
        if layer not in LAYERS:
            raise MemoryError("unknown memory layer")
        if layer in ("L4", "L5", "L6", "L7"):
            raise MemoryError("promoted layer requires an explicit gated transition")
        content, source = _text_required(content, "content"), _text_required(source, "source")
        kind, key = _text_required(kind, "kind"), _optional_text(key, "key")
        confidence = _confidence(confidence)
        ev = _evidence(evidence)
        _validate_interval(valid_from, valid_to)
        existing = self.conn.execute(
            "SELECT * FROM memory_items WHERE source=? AND content=? AND layer=? AND kind=? AND key IS ? AND superseded_by IS NULL",
            (source, content, layer, kind, key)).fetchone()
        if existing:
            item = self._row(existing)
            if item_id is not None and item_id != item.id:
                raise MemoryError("explicit memory id conflicts with existing claim identity")
            self._audit(existing["id"], "duplicate_ignored", "same source/content/layer/kind/key")
            return item
        iid = _optional_text(item_id, "item_id") or "mem-" + hashlib.sha256((source + "\0" + content + "\0" + str(time.time_ns())).encode()).hexdigest()[:16]
        if self.conn.execute("SELECT 1 FROM memory_items WHERE id=?", (iid,)).fetchone():
            raise MemoryError("duplicate memory id")
        self.conn.execute(
            "INSERT INTO memory_items(id,layer,content,source,source_hash,kind,confidence,created_at,valid_from,valid_to,evidence,key,superseded_by,version) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (iid, layer, content.strip(), source.strip(), _sha(content.strip()), kind, float(confidence),
             created_at or _now(), valid_from, valid_to, json.dumps(ev), key, None))
        self._audit(iid, "added", layer + "/" + kind)
        return self.get(iid)

    def get(self, item_id: str) -> MemoryItem:
        row = self.conn.execute("SELECT * FROM memory_items WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise MemoryError("memory item not found")
        return self._row(row)

    @_write_transaction
    def update_fields(self, item_id: str, **fields: Any) -> MemoryItem:
        item = self.get(item_id)
        # A content change needs a new sourced record, never silently
        # replaces the evidence. Promoted and superseded records are
        # immutable through this metadata edit API.
        allowed = {"confidence", "evidence", "kind", "key", "valid_from", "valid_to"}
        if set(fields) - allowed or item.layer in ("L4", "L5", "L6", "L7") or item.superseded_by:
            raise MemoryError("unsupported update field or protected memory record")
        if not fields:
            return item
        normalized = {}
        for k, v in fields.items():
            if k == "evidence":
                v = json.dumps(_evidence(v))
            elif k == "confidence":
                v = _confidence(v)
            elif k == "kind":
                v = _text_required(v, "kind")
            elif k in ("valid_from", "valid_to"):
                if v is not None:
                    _event_time(v, k)
            else:
                v = _optional_text(v, k)
            normalized[k] = v
        start = normalized.get("valid_from", item.valid_from)
        end = normalized.get("valid_to", item.valid_to)
        _validate_interval(start, end)
        assignments = ",".join(k + "=?" for k in normalized)
        self.conn.execute("UPDATE memory_items SET " + assignments + ",version=version+1 WHERE id=?",
                          (*normalized.values(), item_id))
        self._audit(item_id, "updated", ",".join(sorted(fields)))
        return self.get(item_id)

    @_write_transaction
    def promote(self, item_id: str, target_layer: str, *, evidence: list[str] | None = None,
                tested: bool = False, approved: bool = False) -> MemoryItem:
        item = self.get(item_id)
        if target_layer not in LAYERS:
            raise MemoryError("unknown target layer")
        if item.superseded_by or type(tested) is not bool or type(approved) is not bool:
            raise MemoryError("superseded memory or invalid boolean transition gate")
        if target_layer not in TRANSITIONS.get(item.layer, set()):
            raise MemoryError(f"transition {item.layer}->{target_layer} not permitted")
        ev = list(dict.fromkeys(item.evidence + _evidence(evidence)))
        if target_layer == "L4":
            if not ev:
                raise MemoryError("semantic promotion requires evidence/source proof")
        if target_layer == "L5" and not tested:
            raise MemoryError("procedural memory requires tested=True")
        if target_layer == "L6" and not approved:
            raise MemoryError("consolidated model memory requires approval")
        if target_layer == "L7" and not item.source_hash:
            raise MemoryError("permanent archive needs source provenance")
        self.conn.execute("UPDATE memory_items SET layer=?, evidence=?, version=version+1 WHERE id=?",
                          (target_layer, json.dumps(ev), item_id))
        self._audit(item_id, "promoted", f"{item.layer}->{target_layer}")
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
        """Active items valid at a UTC event instant, not transaction-time history."""
        instant = _event_time(when, "when")
        sql = "SELECT * FROM memory_items WHERE superseded_by IS NULL"
        params: list[Any] = []
        if layers:
            sql += " AND layer IN (" + ",".join("?" for _ in layers) + ")"
            params.extend(layers)
        result = []
        for row in self.conn.execute(sql, params):
            item = self._row(row)
            start, end = _validate_interval(item.valid_from, item.valid_to)
            if (start is None or start <= instant) and (end is None or instant < end):
                result.append(item)
        return result

    def conflicts(self, key: str) -> list[MemoryItem]:
        rows = self.conn.execute("SELECT * FROM memory_items WHERE key=? AND superseded_by IS NULL ORDER BY confidence DESC, created_at DESC", (key,)).fetchall()
        return [self._row(r) for r in rows]

    @_write_transaction
    def resolve_conflict(self, key: str, winner_id: str) -> list[str]:
        rows = self.conflicts(key)
        if winner_id not in {r.id for r in rows}:
            raise MemoryError("winner must be one of the active conflicting items")
        if len(rows) < 2:
            return []
        losers = [r.id for r in rows if r.id != winner_id]
        for lid in losers:
            self.conn.execute("UPDATE memory_items SET superseded_by=?, version=version+1 WHERE id=?", (winner_id, lid))
        self._audit(winner_id, "conflict_resolved", "superseded=" + ",".join(losers))
        return losers

    @_write_transaction
    def delete_item(self, item_id: str) -> None:
        self.get(item_id)
        self.conn.execute("DELETE FROM memory_items WHERE id=?", (item_id,))
        self._audit(item_id, "deleted_user_request", "permanent removal")

    def audit_log(self, item_id: str | None = None) -> list[dict[str, Any]]:
        q = "SELECT * FROM memory_audit" + (" WHERE item_id=?" if item_id else "") + " ORDER BY seq"
        return [dict(r) for r in self.conn.execute(q, (item_id,) if item_id else ())]

    def stats(self) -> dict[str, int]:
        return {r["layer"]: r["n"] for r in self.conn.execute("SELECT layer, COUNT(*) n FROM memory_items GROUP BY layer")}

    def close(self) -> None:
        self.conn.close()


__all__ = ["LAYERS", "LAYER_NAMES", "TRANSITIONS", "MemoryError", "MemoryItem", "LayeredMemoryStore"]
