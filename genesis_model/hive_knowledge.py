"""Genius Hive integration — typed knowledge graph over SQLite + Obsidian/Graphify ingest.

Own implementation using stdlib sqlite3 only. Stable deterministic node/edge IDs
track build -> stage -> artifact -> model output traces and knowledge links.
No external graph database, embeddings or network access is used.
"""
from __future__ import annotations

import hashlib
import json
import math
from functools import wraps
import re
import sqlite3
from pathlib import Path
from typing import Any

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")


def stable_node_id(kind: str, key: str) -> str:
    if not kind.strip() or not key.strip():
        raise ValueError("kind and key required")
    h = hashlib.sha256(f"GENESIS-KNOWLEDGE-NODE-v1|{kind}|{key}".encode("utf-8")).hexdigest()
    return "gn_" + h[:24]


def stable_edge_id(src: str, relation: str, dst: str) -> str:
    if not src or not relation or not dst:
        raise ValueError("edge endpoints/relation required")
    h = hashlib.sha256(f"GENESIS-KNOWLEDGE-EDGE-v1|{src}|{relation}|{dst}".encode("utf-8")).hexdigest()
    return "ge_" + h[:24]


def _atomic_write(method):
    """Use nested SQLite savepoints so a whole graph operation commits or rolls back."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        self.conn.execute("SAVEPOINT knowledge_write")
        try:
            result = method(self, *args, **kwargs)
        except BaseException:
            self.conn.execute("ROLLBACK TO knowledge_write")
            self.conn.execute("RELEASE knowledge_write")
            raise
        self.conn.execute("RELEASE knowledge_write")
        return result
    return wrapped


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


class KnowledgeGraphStore:
    def __init__(self, db_path: str | Path = ":memory:"):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS nodes (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL,
            label TEXT, properties TEXT NOT NULL DEFAULT '{}', source TEXT,
            created_at TEXT DEFAULT (datetime('now')), updated_at TEXT DEFAULT (datetime('now')),
            UNIQUE(kind, key)
        );
        CREATE TABLE IF NOT EXISTS edges (
            id TEXT PRIMARY KEY, src TEXT NOT NULL REFERENCES nodes(id), dst TEXT NOT NULL REFERENCES nodes(id),
            relation TEXT NOT NULL, weight REAL NOT NULL DEFAULT 1.0,
            properties TEXT NOT NULL DEFAULT '{}', source TEXT,
            created_at TEXT DEFAULT (datetime('now')), updated_at TEXT DEFAULT (datetime('now')),
            UNIQUE(src, dst, relation)
        );
        CREATE TABLE IF NOT EXISTS trace_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, build_id TEXT NOT NULL, event TEXT NOT NULL,
            node_id TEXT REFERENCES nodes(id), detail TEXT NOT NULL DEFAULT '{}'
        );
        """)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    @_atomic_write
    def upsert_node(self, kind: str, key: str, label: str | None = None,
                    properties: dict[str, Any] | None = None, source: str | None = None) -> str:
        nid = stable_node_id(kind, key)
        existing = self.conn.execute("SELECT kind, key FROM nodes WHERE id=?", (nid,)).fetchone()
        if existing is not None and (existing["kind"], existing["key"]) != (kind, key):
            raise ValueError("legacy node ID collision")
        props = json.dumps(properties or {}, sort_keys=True, ensure_ascii=False, allow_nan=False)
        self.conn.execute(
            "INSERT INTO nodes(id, kind, key, label, properties, source) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET label=excluded.label, properties=excluded.properties, "
            "source=COALESCE(excluded.source, nodes.source), updated_at=datetime('now')",
            (nid, kind, key, label or key, props, source),
        )
        return nid

    @_atomic_write
    def add_edge(self, src: str, dst: str, relation: str, weight: float = 1.0,
                 properties: dict[str, Any] | None = None, source: str | None = None) -> str:
        if not relation.strip():
            raise ValueError("relation required")
        if type(weight) not in (int, float) or not math.isfinite(weight) or weight < 0:
            raise ValueError("weight must be finite, numeric and non-negative")
        for endpoint in (src, dst):
            row = self.conn.execute("SELECT id FROM nodes WHERE id=?", (endpoint,)).fetchone()
            if not row:
                raise ValueError("unknown node " + endpoint)
        eid = stable_edge_id(src, relation, dst)
        existing = self.conn.execute("SELECT src, relation, dst FROM edges WHERE id=?", (eid,)).fetchone()
        if existing is not None and (existing["src"], existing["relation"], existing["dst"]) != (src, relation, dst):
            raise ValueError("legacy edge ID collision")
        props = json.dumps(properties or {}, sort_keys=True, ensure_ascii=False, allow_nan=False)
        self.conn.execute(
            "INSERT INTO edges(id, src, dst, relation, weight, properties, source) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(src,dst,relation) DO UPDATE SET weight=excluded.weight, "
            "properties=excluded.properties, source=COALESCE(excluded.source, edges.source), updated_at=datetime('now')",
            (eid, src, dst, relation, float(weight), props, source),
        )
        return eid

    def node(self, node_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
        if not row:
            return None
        d = dict(row); d["properties"] = json.loads(d["properties"]); return d

    def find_node(self, kind: str, key: str) -> dict[str, Any] | None:
        found = self.node(stable_node_id(kind, key))
        if found is not None and (found["kind"], found["key"]) != (kind, key):
            raise ValueError("legacy node ID collision")
        return found

    def neighbors(self, node_id: str, relation: str | None = None) -> list[dict[str, Any]]:
        if relation:
            rows = self.conn.execute(
                "SELECT e.*, n.kind AS neighbor_kind, n.key AS neighbor_key, n.label AS neighbor_label "
                "FROM edges e JOIN nodes n ON n.id=e.dst WHERE e.src=? AND e.relation=? ORDER BY e.id",
                (node_id, relation)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT e.*, n.kind AS neighbor_kind, n.key AS neighbor_key, n.label AS neighbor_label "
                "FROM edges e JOIN nodes n ON n.id=e.dst WHERE e.src=? ORDER BY e.id", (node_id,)).fetchall()
        return [{**dict(r), "properties": json.loads(r["properties"])} for r in rows]

    @_atomic_write
    def record_build_trace(self, build_id: str, stage: str, artifacts: list[dict[str, Any]] | None = None,
                           model_outputs: list[dict[str, Any]] | None = None,
                           evidence: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        if not _nonempty(build_id) or not _nonempty(stage):
            raise ValueError("build_id and stage required")
        bnode = self.upsert_node("build", build_id, f"Build {build_id}")
        existing = self.find_node("build_stage", f"{build_id}:{stage}")
        if existing is not None and (
            existing["properties"].get("build_id"), existing["properties"].get("stage")
        ) != (build_id, stage):
            raise ValueError("legacy build-stage key collision")
        snode = self.upsert_node("build_stage", f"{build_id}:{stage}", f"{build_id} / {stage}",
                                 {"build_id": build_id, "stage": stage})
        edge_stage = self.add_edge(bnode, snode, "has_stage", source="build-trace")
        art_ids, out_ids, ev_ids = [], [], []
        for artifact in artifacts or []:
            key = artifact.get("id") or artifact.get("path") or artifact.get("digest")
            if not _nonempty(key):
                raise ValueError("artifact needs id/path/digest")
            aid = self.upsert_node("artifact", key, artifact.get("label") or key, artifact, "build-trace")
            self.add_edge(snode, aid, "produced", source="build-trace")
            art_ids.append(aid)
        for out in model_outputs or []:
            key = str(out.get("id") or out.get("digest") or json.dumps(out, sort_keys=True))
            oid = self.upsert_node("model_output", key, out.get("label") or key, out, "build-trace")
            self.add_edge(snode, oid, "generated", source="build-trace")
            for aid in art_ids:
                self.add_edge(oid, aid, "derived_from", source="build-trace")
            out_ids.append(oid)
        for ev in evidence or []:
            key = str(ev.get("id") or ev.get("url") or ev.get("path") or json.dumps(ev, sort_keys=True))
            eid = self.upsert_node("evidence", key, ev.get("label") or key, ev, "build-trace")
            self.add_edge(snode, eid, "supported_by", source="build-trace")
            ev_ids.append(eid)
        self.conn.execute(
            "INSERT INTO trace_events(build_id, event, node_id, detail) VALUES (?,?,?,?)",
            (build_id, stage, snode, json.dumps({"artifacts": len(art_ids), "model_outputs": len(out_ids), "evidence": len(ev_ids)})),
        )
        return {"build_node": bnode, "stage_node": snode, "stage_edge": edge_stage,
                "artifacts": art_ids, "model_outputs": out_ids, "evidence": ev_ids}

    def ingest_obsidian_vault(self, vault_dir: str | Path) -> dict[str, int]:
        vault = Path(vault_dir)
        if not vault.is_dir():
            raise ValueError("vault directory not found")
        notes: dict[str, Path] = {}
        for md in sorted(vault.rglob("*.md")):
            if any(part.startswith(".") for part in md.relative_to(vault).parts):
                continue
            rel = md.relative_to(vault).as_posix()
            notes[rel] = md
            text = md.read_text(errors="replace")
            title = md.stem
            tags: list[str] = []
            if text.startswith("---\n"):
                end = text.find("\n---", 4)
                if end != -1:
                    meta = text[4:end]
                    m = re.search(r"^title:\s*(.+)$", meta, re.M)
                    if m:
                        title = m.group(1).strip().strip("'\"")
                    tm = re.search(r"^tags:\s*\[([^\]]*)\]", meta, re.M)
                    if tm:
                        tags = [t.strip().strip("'\"") for t in tm.group(1).split(",") if t.strip()]
            nid = self.upsert_node("note", rel, title, {"path": rel, "tags": tags, "sha256": hashlib.sha256(md.read_bytes()).hexdigest()}, "obsidian-vault")
            for tag in tags:
                tid = self.upsert_node("tag", tag, "#" + tag, source="obsidian-vault")
                self.add_edge(nid, tid, "tagged", source="obsidian-vault")
        by_stem = {p.stem: rel for rel, p in notes.items()}
        edges_created = 0
        for rel, md in notes.items():
            text = md.read_text(errors="replace")
            src = stable_node_id("note", rel)
            for target in WIKILINK.findall(text):
                target = target.strip()
                target_rel = target if target in notes else by_stem.get(Path(target).stem)
                if target_rel:
                    dst = stable_node_id("note", target_rel)
                else:
                    dst = self.upsert_node("note", "unresolved:" + target, target, {"unresolved": True}, "obsidian-vault")
                self.add_edge(src, dst, "links_to", source="obsidian-vault")
                edges_created += 1
        return {"notes": len(notes), "wikilinks": edges_created, "nodes": self.stats()["nodes"], "edges": self.stats()["edges"]}

    @_atomic_write
    def ingest_graphify(self, graph_json: str | Path) -> dict[str, int]:
        data = json.loads(Path(graph_json).read_text())
        nodes = data.get("nodes", [])
        links = data.get("links", [])
        if not isinstance(nodes, list) or not isinstance(links, list):
            raise ValueError("invalid Graphify JSON")
        node_count = 0
        for n in nodes:
            raw_id = str(n.get("id") or n.get("label") or "")
            if not raw_id:
                continue
            self.upsert_node("symbol", raw_id, str(n.get("label") or raw_id), n, "graphify")
            node_count += 1
        edge_count = 0
        for link in links:
            sraw = str(link.get("source") or ""); traw = str(link.get("target") or "")
            if not sraw or not traw:
                continue
            # Links may create unresolved endpoint placeholders, but never
            # overwrite an existing symbol's explicit label or provenance.
            src_node = self.find_node("symbol", sraw)
            dst_node = self.find_node("symbol", traw)
            src = src_node["id"] if src_node else self.upsert_node("symbol", sraw, sraw, {"auto_created": True}, "graphify")
            dst = dst_node["id"] if dst_node else self.upsert_node("symbol", traw, traw, {"auto_created": True}, "graphify")
            rel = str(link.get("relation") or "related")
            self.add_edge(src, dst, rel, link.get("weight", 1.0), link, "graphify")
            edge_count += 1
        return {"nodes_seen": node_count, "links_seen": edge_count, "nodes": self.stats()["nodes"], "edges": self.stats()["edges"]}

    def stats(self) -> dict[str, int]:
        n = self.conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
        e = self.conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        t = self.conn.execute("SELECT COUNT(*) FROM trace_events").fetchone()[0]
        return {"nodes": n, "edges": e, "trace_events": t}


__all__ = ["stable_node_id", "stable_edge_id", "KnowledgeGraphStore"]
