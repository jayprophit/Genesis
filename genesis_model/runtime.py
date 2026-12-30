"""Genesis canonical runtime integration.

Connects the existing native modules without duplicating them:
identity, layered/graph memory, metacognition, native Hive Mind / Singular Mind,
Smart Mesh worktree leases, tools, low-bit codecs, organism interoception,
persistent/embodied world simulation, protocol bridge and Ghost self-model.

Runs with the Python standard library. Torch-backed model inference is optional
and invoked only through the existing GenesisAgent/GenesisModelBackend path when
available; the runtime never labels scripted control flow as trained inference.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import tempfile
from pathlib import Path
import time
from typing import Any

from .advanced_sim import LIFConnectome
from .communication_bridge import LoopbackBus, make_envelope
from .embodied_world import EmbodiedWorld
from .ghost import Ghost
from .hybrid_memory import HybridGraphMemory
from .identity import PersistentIdentity, IdentityError, canonical
from .lowbit_codec import (
    BinaryCodec, FourBitCodec, PatternCodec, TernaryCodec, benchmark_synthetic,
)
from .memory_layers import LayeredMemoryStore
from .metacognition import (
    ReflectionLog, detect_contradictions, should_abstain,
)
from .native_hive import (
    Fact, HiveError, NativeHiveMind, Preflight, Role, RoleRegistry, SmartMesh, Specialist, Task, TaskBoard,
)
from .organism_sim import DigitalOrganism
from .platform_services import EventBus
from .tools import ToolContext, default_registry
from .world_sim import PersistentWorld


class RuntimeIntegrationError(ValueError):
    pass


_GRAPH_SEQUENCE_MAX = 10**12 - 1


def _graph_highwater(ids):
    return max((int(m.group(1)) for rid in ids
                if (m := re.fullmatch(r"g-([0-9]{1,12})", rid))), default=0)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _state_file(path, *, absent_ok=False):
    try:
        st=path.lstat()
    except FileNotFoundError:
        if absent_ok:return None
        raise RuntimeIntegrationError("runtime state file missing") from None
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
        raise RuntimeIntegrationError("runtime state must be an unlinked regular file")
    return st


def _read_state(path):
    before=_state_file(path)
    if before.st_size>64*1024*1024:
        raise RuntimeIntegrationError("runtime state file exceeds limit")
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise RuntimeIntegrationError("duplicate runtime state key")
            out[k]=v
        return out
    try:
        fd=os.open(path,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
        with os.fdopen(fd,"rb") as f:
            actual=os.fstat(f.fileno())
            if (actual.st_dev,actual.st_ino)!=(before.st_dev,before.st_ino) or not stat.S_ISREG(actual.st_mode) or actual.st_nlink!=1:
                raise RuntimeIntegrationError("runtime state identity changed")
            raw=f.read(64*1024*1024+1)
        if len(raw)>64*1024*1024:
            raise RuntimeIntegrationError("runtime state file exceeds limit")
        return json.loads(raw.decode("utf-8"),object_pairs_hook=unique,
                          parse_constant=lambda _:(_ for _ in ()).throw(RuntimeIntegrationError("non-finite runtime state")))
    except (OSError,UnicodeError,ValueError,RecursionError) as exc:
        if isinstance(exc,RuntimeIntegrationError):raise
        raise RuntimeIntegrationError("runtime state unreadable") from None


def _atomic_state(path,encoded):
    # Single-file atomic replacement in a trusted local directory; not a
    # cross-file transaction or hostile same-user filesystem isolation.
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="wb",dir=path.parent,prefix=".genesis-state-",delete=False) as f:
            tmp=Path(f.name);f.write(encoded);f.flush();os.fsync(f.fileno())
        _state_file(path,absent_ok=True)
        os.replace(tmp,path)
    except OSError:
        raise RuntimeIntegrationError("runtime state write failed") from None
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)


def _task_identity_for(identity):
    return {"identity_id": identity.identity_id, "owner": identity.owner,
            "identity_root_hash": identity.versions[0].hash}


def _read_bound_task_board(path, identity):
    data = _read_state(path)
    expected_keys = {"schema", "identity", "tasks", "digest"}
    if (type(data) is not dict or set(data) != expected_keys
            or data["schema"] != "genesis.runtime-task-board/1"
            or data["identity"] != _task_identity_for(identity) or type(data["tasks"]) is not dict):
        raise RuntimeIntegrationError("task snapshot identity or schema mismatch")
    body = {k: v for k, v in data.items() if k != "digest"}
    try:
        actual = "sha256:" + hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()
    except IdentityError as exc:
        raise RuntimeIntegrationError("task snapshot cannot be canonicalized") from exc
    if data["digest"] != actual:
        raise RuntimeIntegrationError("task snapshot digest mismatch")
    return data


def _runtime_cycle_number(task_id):
    match = re.fullmatch(r"cycle-([1-9][0-9]{0,12})", task_id)
    return int(match.group(1)) if match else None


def _cycle_identity_matches(task, identity):
    number = _runtime_cycle_number(task.task_id)
    result = task.result
    if (number is None or task.status != "completed" or type(result) is not dict
            or result.get("goal") != task.title or not isinstance(result.get("identity_head"), str)):
        return False
    return any(v.hash == result["identity_head"] and type(v.state.get("cycles")) is int
               and v.state["cycles"] == number for v in identity.versions)


def _cycle_evidence_shape(value):
    if type(value) is not dict or set(value) != {"memory_id", "graph_id", "source_hash", "ghost_head"}:
        return False
    return (all(isinstance(value[k], str) and bool(value[k].strip())
                for k in ("memory_id", "graph_id"))
            and isinstance(value["source_hash"], str) and re.fullmatch(r"[0-9a-f]{64}", value["source_hash"]) is not None
            and isinstance(value["ghost_head"], str) and re.fullmatch(r"sha256:[0-9a-f]{64}", value["ghost_head"]) is not None)


def _verify_completed_cycle_identity(tasks, identity):
    try:
        validated = TaskBoard._validated_snapshot(tasks)
    except HiveError as exc:
        raise RuntimeIntegrationError("stored task state invalid") from exc
    for task in validated.values():
        if task.status == "abandoned" and task.result["owner"] != identity.owner:
            raise RuntimeIntegrationError("task abandonment owner mismatch; reconciliation required")
        if _runtime_cycle_number(task.task_id) is not None and task.status == "completed":
            if not _cycle_identity_matches(task, identity):
                raise RuntimeIntegrationError("completed runtime cycle identity missing; reconciliation required")
            if "evidence" in task.result and not _cycle_evidence_shape(task.result["evidence"]):
                raise RuntimeIntegrationError("malformed runtime cycle evidence; reconciliation required")


class GenesisRuntime:
    def __init__(self, root: str | os.PathLike[str], *, owner: str | None = None,
                 identity: PersistentIdentity | None = None, memory: LayeredMemoryStore | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():
            raise RuntimeIntegrationError("trusted runtime root directory required")
        # A runtime owns its in-memory identity/graph/ghost snapshots until
        # close. A second writer would otherwise overwrite a newer snapshot.
        self._claim_path = self.root / ".genesis-runtime-writer"
        self._closed = False
        try:
            self._claim_path.mkdir()
            claim = self._claim_path.lstat()
        except OSError as exc:
            raise RuntimeIntegrationError("runtime root already claimed or claim unavailable") from exc
        if not stat.S_ISDIR(claim.st_mode):
            raise RuntimeIntegrationError("runtime writer claim is not a directory")
        self._claim_identity = (claim.st_dev, claim.st_ino)
        try:
            self._initialize(owner, identity, memory)
        except BaseException:
            try:
                if memory is None and hasattr(self, "memory"):
                    self.memory.close()
            finally:
                self._closed = True
                self._release_claim()
            raise

    def _claim_matches(self):
        try:
            current = self._claim_path.lstat()
        except OSError:
            return False
        return stat.S_ISDIR(current.st_mode) and (current.st_dev, current.st_ino) == self._claim_identity

    def _assert_claim(self):
        if self._closed or not self._claim_matches():
            raise RuntimeIntegrationError("runtime writer claim lost or already closed")

    def _assert_workspace(self):
        self._assert_claim()
        try:
            info = self.workspace.lstat()
        except OSError as exc:
            raise RuntimeIntegrationError("runtime workspace changed") from exc
        if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != self._workspace_identity:
            raise RuntimeIntegrationError("runtime workspace changed")

    def _release_claim(self):
        # Never remove another writer's replacement marker. Orphan claims
        # after process loss require explicit recovery once writers are stopped.
        if not self._claim_matches():
            raise RuntimeIntegrationError("runtime writer claim lost; manual recovery required")
        try:
            self._claim_path.rmdir()
        except OSError as exc:
            raise RuntimeIntegrationError("runtime writer claim could not be released") from exc

    def _initialize(self, owner, identity, memory):
        self.workspace = self.root / "workspace"
        self.identity_path = self.root / "identity.json"
        self.ghost_path = self.root / "ghost.json"
        self.graph_path = self.root / "graph_memory.json"
        self.task_path = self.root / "runtime_tasks.json"
        self._task_digest = None
        existing=None
        if _state_file(self.identity_path,absent_ok=True) is not None:
            try:existing=PersistentIdentity.load(_read_state(self.identity_path))
            except IdentityError:raise RuntimeIntegrationError("stored identity integrity failed") from None
        if identity is not None:
            if not isinstance(identity,PersistentIdentity) or not identity.verify():
                raise RuntimeIntegrationError("verified supplied identity required")
            if existing is not None and (existing.identity_id!=identity.identity_id or existing.owner!=identity.owner
                                         or existing.current.hash!=identity.current.hash):
                raise RuntimeIntegrationError("supplied identity conflicts with stored identity")
            self.identity=PersistentIdentity.load(identity.export())
        elif existing is not None:
            self.identity=existing
        else:
            self.identity=PersistentIdentity.create("owner" if owner is None else owner,{
                "runtime_schema":"genesis.runtime/1",
                "protected_fields":["core_values"],
                "core_values":["evidence-first","preserve-provenance"],"cycles":0})
        if owner is not None and owner!=self.identity.owner:
            raise RuntimeIntegrationError("explicit owner differs from stored identity")
        self.workspace.mkdir(exist_ok=True)
        workspace_info = self.workspace.lstat()
        if not stat.S_ISDIR(workspace_info.st_mode):
            raise RuntimeIntegrationError("trusted runtime workspace required")
        self._workspace_identity = (workspace_info.st_dev, workspace_info.st_ino)
        self.graph_counter = 0
        self.graph = HybridGraphMemory()
        if _state_file(self.graph_path,absent_ok=True) is not None:
            self._load_graph(_read_state(self.graph_path))
        if _state_file(self.ghost_path,absent_ok=True) is not None:
            self.ghost = Ghost.restore(_read_state(self.ghost_path), self.identity)
        else:
            self.ghost = Ghost(self.identity)
        # Validate task/identity consistency before opening writable SQLite.
        task_snapshot = self._load_task_snapshot()
        if memory is not None:
            self.memory = memory
        else:
            _state_file(self.root / "memory.sqlite3",absent_ok=True)
            self.memory = LayeredMemoryStore(str(self.root / "memory.sqlite3"))
        self.roles = RoleRegistry()
        self.roles.register(Role("engineer-1", {"engineering"}, "engineer"))
        self.roles.register(Role("researcher-1", {"research"}, "researcher"))
        self.roles.register(Role("critic-1", {"review"}, "critic"))
        try:
            self.hive = NativeHiveMind(self.roles, Preflight(required=["local_runtime", "workspace"]),
                                       task_snapshot=task_snapshot, task_persist=self._persist_tasks)
        except HiveError as exc:
            raise RuntimeIntegrationError("stored task state invalid") from exc
        self.hive.register_specialist(Specialist("engineer-1", "engineer-1", "local", {"engineering"}, {"workspace"}))
        self.hive.register_specialist(Specialist("critic-1", "critic-1", "local", {"review"}, {"review"}))
        self.smart_mesh = SmartMesh()
        self.organism = DigitalOrganism()
        self.world = PersistentWorld(8, 8)
        self.world.add_agent("genesis", 1, 1, energy=10.0)
        self.world.add_object("signal", 3, 1, "resource")
        self.embodied = EmbodiedWorld(10.0, 10.0, dt=0.05)
        self.embodied.add_body("probe", 1.0, 0.1, (2.0, 2.0), max_force_n=5.0)
        self.embodied.add_obstacle("target", (4.0, 2.0), 0.25)
        self.connectome = LIFConnectome(n_neurons=4)
        self.reflections = ReflectionLog()
        self.event_bus = EventBus()

    # ----- persistence helpers -----
    def _task_identity(self):
        return _task_identity_for(self.identity)

    def _read_task_board(self):
        return _read_bound_task_board(self.task_path, self.identity)

    def _load_task_snapshot(self):
        if _state_file(self.task_path, absent_ok=True) is None:
            return None
        data = self._read_task_board()
        _verify_completed_cycle_identity(data["tasks"], self.identity)
        self._task_digest = data["digest"]
        return data["tasks"]

    def _verify_task_snapshot_current(self):
        exists = _state_file(self.task_path, absent_ok=True) is not None
        if exists != (self._task_digest is not None):
            raise RuntimeIntegrationError("task snapshot changed outside this writer")
        if exists and self._read_task_board()["digest"] != self._task_digest:
            raise RuntimeIntegrationError("task snapshot changed outside this writer")

    def _persist_tasks(self, tasks):
        self._assert_claim()
        self._verify_task_snapshot_current()
        if not self.identity.verify():
            raise RuntimeIntegrationError("task snapshot requires verified identity")
        _verify_completed_cycle_identity(tasks, self.identity)
        body = {"schema": "genesis.runtime-task-board/1",
                "identity": self._task_identity(), "tasks": tasks}
        try:
            digest = "sha256:" + hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()
            encoded = json.dumps(dict(body, digest=digest), indent=2, sort_keys=True,
                                 allow_nan=False).encode("utf-8")
        except (IdentityError, TypeError, ValueError) as exc:
            raise RuntimeIntegrationError("task snapshot cannot be encoded") from exc
        if len(encoded) > 64*1024*1024:
            raise RuntimeIntegrationError("task snapshot exceeds limit")
        # Initial identity must exist before the first task transition can be
        # retained through process exit, even before the first normal close.
        if _state_file(self.identity_path, absent_ok=True) is None:
            initial = json.dumps(self.identity.export(), indent=2, sort_keys=True,
                                 allow_nan=False).encode("utf-8")
            if len(initial) > 64*1024*1024:
                raise RuntimeIntegrationError("runtime state exceeds limit")
            _atomic_state(self.identity_path, initial)
        _atomic_state(self.task_path, encoded)
        self._task_digest = digest

    def _load_graph(self, data: dict[str, Any]) -> None:
        self.graph, self.graph_counter = self._parse_graph(data)

    @staticmethod
    def _parse_graph(data: dict[str, Any]):
        if not isinstance(data, dict) or data.get("schema") != "genesis.graph_memory/1":
            raise RuntimeIntegrationError("malformed graph memory")
        try:
            if not isinstance(data.get("records"), list) or not isinstance(data.get("links"), list):
                raise ValueError("graph collections must be lists")
            graph = HybridGraphMemory()
            for rec in data["records"]:
                graph.add(rec["id"], rec["text"], rec.get("tags"), rec.get("importance", 1.0))
            for link in data["links"]:
                graph.link(link["src"], link["dst"], link["relation"])
            observed = _graph_highwater(graph.record_ids())
            highwater = data.get("highwater", observed)
            if type(highwater) is not int or not observed <= highwater <= _GRAPH_SEQUENCE_MAX:
                raise ValueError("invalid graph highwater")
        except (ValueError, TypeError, KeyError, AttributeError):
            raise RuntimeIntegrationError("malformed graph memory") from None
        return graph, highwater

    def _graph_payload(self) -> dict[str, Any]:
        snapshot = self.graph.records
        records = [{"id": r.id, "text": r.text, "tags": list(r.tags), "importance": r.importance}
                   for _, r in sorted(snapshot.items())]
        links = [{"src": rid, "dst": dst, "relation": rel}
                 for rid, r in sorted(snapshot.items())
                 for rel, dsts in sorted(r.links.items()) for dst in sorted(dsts)]
        highwater = max(self.graph_counter, _graph_highwater(snapshot))
        return {"schema": "genesis.graph_memory/1", "records": records, "links": links,
                "highwater": highwater}

    def _save(self) -> None:
        self._assert_claim()
        self._verify_task_snapshot_current()
        if not self.identity.verify() or not self.ghost.verify(self.identity):
            raise RuntimeIntegrationError("runtime identity or ghost integrity failed")
        payloads={self.identity_path:self.identity.export(),self.graph_path:self._graph_payload(),self.ghost_path:self.ghost.export()}
        encoded={}
        for path,value in payloads.items():
            _state_file(path,absent_ok=True)
            try:blob=json.dumps(value,indent=2,sort_keys=True,allow_nan=False).encode("utf-8")
            except (TypeError,ValueError,UnicodeError):raise RuntimeIntegrationError("runtime state cannot be encoded") from None
            if len(blob)>64*1024*1024:raise RuntimeIntegrationError("runtime state exceeds limit")
            encoded[path]=blob
        for path,blob in encoded.items():_atomic_state(path,blob)

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._save()
        finally:
            try:
                self.memory.close()
            finally:
                self._closed = True
                self._release_claim()

    # ----- native runtime operations -----
    def ingest(self, content: str, *, source: str, kind: str = "claim",
               confidence: float = 0.5, tags: list[str] | None = None,
               evidence: list[str] | None = None, record_id: str | None = None) -> dict[str, Any]:
        self._assert_claim()
        if record_id is not None and (not isinstance(record_id,str) or not record_id.strip() or record_id in self.graph):
            raise RuntimeIntegrationError("graph record id must be nonempty and unique")
        current = max(self.graph_counter, _graph_highwater(self.graph.record_ids()))
        if record_id is None:
            candidate = current + 1
            if candidate > _GRAPH_SEQUENCE_MAX:
                raise RuntimeIntegrationError("graph record id sequence exhausted")
            gid = "g-%04d" % candidate
        else:
            gid = record_id
            match = re.fullmatch(r"g-([0-9]+)", gid)
            if match:
                digits = match.group(1)
                if len(digits) > 12:
                    raise RuntimeIntegrationError("graph sequence id exceeds its numeric namespace")
                sequence = int(digits)
                if sequence <= current:
                    raise RuntimeIntegrationError("graph sequence id cannot be reused or moved backwards")
                candidate = sequence
            else:
                candidate = current
        # Validate graph-specific metadata before the durable layered insert.
        # This is one trusted runtime instance, not a cross-file transaction.
        if type(confidence) not in (int, float) or not 0 <= confidence <= 1 or not math.isfinite(confidence):
            raise RuntimeIntegrationError("confidence must be a finite number in 0..1")
        try:
            clean_tags = self.graph.validate_add(gid, content, tags, max(0.1, confidence * 10.0))
        except ValueError as exc:
            raise RuntimeIntegrationError(str(exc)) from None
        item = self.memory.add(content, source=source, layer="L0", kind=kind,
                               confidence=confidence, evidence=evidence)
        # The layered store can return a deduplicated, older sourced record.
        # Do not invent a higher graph importance or variant text on replay.
        rec = self.graph.add(gid, item.content, tags=clean_tags, importance=max(0.1, item.confidence * 10.0))
        self.graph_counter = candidate
        return {"memory_id": item.id, "memory_layer": item.layer, "graph_id": rec.id,
                "source": item.source, "source_hash": item.source_hash}

    def link_memory(self, src: str, dst: str, relation: str = "related") -> dict[str, Any]:
        self._assert_claim()
        self.graph.link(src, dst, relation)
        return {"src": src, "dst": dst, "relation": relation, "edges": self.graph.stats()["edges"]}

    def recall(self, query: str, *, k: int = 5) -> dict[str, Any]:
        stored = self.memory.search(query, limit=k)
        graph_hits = self.graph.search(query, k=k)
        return {"query": query,
                "layered": [{"id": x.id, "layer": x.layer, "content": x.content,
                             "confidence": x.confidence, "source": x.source} for x in stored],
                "graph": graph_hits,
                "abstain": should_abstain(max((x.confidence for x in stored), default=0.0))}

    def reflect(self, decision: str, confidence: float, correct: bool, notes: str = "") -> dict[str, Any]:
        entry = self.reflections.add(decision, confidence, correct, notes)
        return {"decision": entry.decision, **self.reflections.report()}

    def contradictions(self, claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return detect_contradictions(claims)

    def execute_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self._assert_workspace()
        registry = default_registry()
        result = registry.call(name, arguments, ToolContext(workspace=self.workspace, allow_network=False))
        return result.to_dict()

    def lowbit_roundtrip(self, *, ternary: list[int] | None = None,
                         binary: list[int] | None = None, four: list[int] | None = None) -> dict[str, Any]:
        ternary = ternary if ternary is not None else [-1, 0, 1, 1, 0, -1, 1, 0, -1, 0]
        binary = binary if binary is not None else [-1, 1, 1, -1, 0xFF and 1, -1, 1, -1]
        four = four if four is not None else [0, 1, 7, 15, 8, 2, 4, 9]
        t_bytes = TernaryCodec.pack(ternary)
        b_bytes = BinaryCodec.pack(binary)
        q_bytes = FourBitCodec.pack(four)
        pattern = PatternCodec(block_size=4, codebook_size=15)
        p_bytes, codebook = pattern.encode(ternary)
        return {
            "ternary_lossless": TernaryCodec.unpack(t_bytes) == ternary,
            "binary_lossless": BinaryCodec.unpack(b_bytes) == binary,
            "four_bit_lossless": FourBitCodec.unpack(q_bytes) == four,
            "pattern_lossless": pattern.decode(p_bytes) == ternary,
            "pattern_codebook_entries": len(codebook),
            "ternary_bytes": len(t_bytes), "binary_bytes": len(b_bytes),
            "four_bit_bytes": len(q_bytes), "pattern_bytes": len(p_bytes),
        }

    def lowbit_benchmark(self, n: int = 4096) -> dict[str, Any]:
        return benchmark_synthetic(n=n, seed=7)

    def protocol_roundtrip(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        bus = LoopbackBus()
        received: list[dict[str, Any]] = []
        bus.register("genesis", lambda env: (received.append(env) or {"status": "handled"}))
        env = make_envelope(sender="runtime", receiver="genesis",
                            payload={"kind": "self-check", "tick": self.organism.state.tick} if payload is None else payload,
                            language="atsm", performative="inform",
                            evidence_refs=["identity:" + self.identity.current.hash])
        send = bus.send(env)
        return {"send_status": send.get("status"), "received": len(received),
                "message_id": env["message_id"], "content_hash": env["content_hash"]}

    def observe_ghost(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        self._assert_claim()
        snapshot = {
            "identity_head": self.identity.current.hash,
            "memory": self.memory.stats(),
            "graph": self.graph.stats(),
            "organism": self.organism.interoception(),
            "world": {"tick": self.world.state.tick, "agents": len(self.world.state.agents)},
            "embodied_tick": self.embodied.tick,
            "connectome_steps": self.connectome.steps,
        }
        trace = self.ghost.observe(
            self.identity,
            memory_state={"stats": self.memory.stats(), "graph": self.graph.stats()},
            interoception=self.organism.interoception(),
            world_state=self.world.state.snapshot(),
            extra={} if extra is None else extra,
        )
        if not self.ghost.verify(self.identity):
            raise RuntimeIntegrationError("ghost verification failed after observation")
        return {"sequence": trace.sequence, "trace_hash": trace.trace_hash,
                "identity_head": trace.identity_head, "snapshot_digest": _digest(snapshot)}

    def abandon_recovery_task(self, task_id: str, reason: str, *, owner: str) -> dict[str, Any]:
        """Record a deliberate no-replay disposition under the local owner identifier."""
        self._assert_claim()
        if owner != self.identity.owner:
            raise PermissionError("stored runtime owner required")
        outcome = self.hive.tasks.abandon(task_id, owner=owner, reason=reason)
        return dict(vars(outcome))

    def _next_runtime_cycle(self):
        tasks = self.hive.tasks.tasks
        unresolved = sorted(tid for tid, task in tasks.items()
                            if _runtime_cycle_number(tid) is not None
                            and task.status in ("pending", "running", "interrupted"))
        if unresolved:
            raise RuntimeIntegrationError("runtime cycle reconciliation required: " + ", ".join(unresolved))
        counter = self.identity.current.state.get("cycles", 0)
        if type(counter) is not int or counter < 0:
            raise RuntimeIntegrationError("invalid runtime cycle counter")
        highwater = max([counter] + [n for tid in tasks if (n := _runtime_cycle_number(tid)) is not None])
        if highwater >= 10**13 - 1:
            raise RuntimeIntegrationError("runtime cycle identity exhausted")
        return highwater + 1

    def run_cycle(self, goal: str, *, confidence: float = 0.9, correct: bool = True,
                  actuator_force: tuple[float, float] = (0.5, 0.0)) -> dict[str, Any]:
        self._assert_workspace()
        if (not isinstance(goal, str) or not goal.strip() or goal != goal.strip()
                or type(confidence) not in (int, float) or not 0 <= confidence <= 1
                or not math.isfinite(confidence) or type(correct) is not bool):
            raise RuntimeIntegrationError("cycle goal, finite confidence and explicit boolean outcome required")
        try:
            canonical({"goal": goal})
        except IdentityError as exc:
            raise RuntimeIntegrationError("cycle goal must be bounded UTF-8 text") from exc
        # This input is consumed only by the existing virtual fixture; reject
        # malformed/nonfinite local inputs before retaining any task effects.
        try:
            valid_fixture_pair = (isinstance(actuator_force, (tuple, list)) and len(actuator_force) == 2
                                  and all(type(v) in (int, float) and math.isfinite(v) for v in actuator_force))
        except OverflowError:
            valid_fixture_pair = False
        if not valid_fixture_pair:
            raise RuntimeIntegrationError("virtual fixture input must be a finite numeric pair")
        cycle = self._next_runtime_cycle()
        available = self.hive.preflight_check({"local_runtime": True, "workspace": True})
        available.update({"capability_scope": "stdlib_scripted_runtime", "model_inference": "not_executed"})
        if not available.get("ok"):
            raise RuntimeIntegrationError("hive preflight failed: " + ",".join(available.get("failures", [])))
        task_id = "cycle-%d" % cycle
        self.hive.tasks.add(Task(task_id, goal, "engineering"))
        self.hive.tasks.claim(task_id, "engineer-1")
        try:
            self.identity.update({"cycles": cycle}, "runtime cycle %d" % cycle)
            self.hive.blackboard.publish(Fact(
                key="last_goal", value=goal, source="runtime", agent="engineer-1",
                task_id=task_id, revision=self.identity.current.hash, confidence=confidence))
            lease = self.smart_mesh.acquire("workspace/cycle", "engineer-1", "lease-%d" % cycle, ttl=60)
            try:
                review = self.hive.independent_review("engineer-1", "critic-1", {"task": task_id})
            finally:
                self.smart_mesh.release("workspace/cycle", "engineer-1", lease["lease_id"])
            ingest = self.ingest("cycle %d goal: %s" % (cycle, goal), source="runtime/cycle",
                                 kind="event", confidence=confidence,
                                 tags=["cycle"], evidence=[task_id, self.identity.current.hash])
            reflection = self.reflect(goal, confidence, correct, "runtime cycle %d" % cycle)
            organism = self.organism.step(compute_load=0.5)
            world = self.world.step({"genesis": "east" if cycle % 2 else "west"})
            embodied = self.embodied.step({"probe": actuator_force})
            sensors = self.embodied.read_sensors(max_range_m=5.0)
            spikes = self.connectome.step([1.0] + [0.0] * (self.connectome.n_neurons - 1))
            event = self.event_bus.publish("runtime.cycle", {"cycle": cycle, "goal": goal}, sender="genesis")
            if event["delivery"]["failed"]:
                raise RuntimeIntegrationError("local event subscriber failure; reconciliation required")
            ghost = self.observe_ghost({"cycle": cycle, "task_id": task_id})
            self._save()
            self.hive.tasks.complete(task_id, {"goal": goal, "identity_head": self.identity.current.hash,
                "evidence": {"memory_id": ingest["memory_id"], "graph_id": ingest["graph_id"],
                             "source_hash": ingest["source_hash"], "ghost_head": ghost["trace_hash"]}},
                agent="engineer-1")
        except Exception as exc:
            try:
                self.hive.tasks.interrupt(task_id, "runtime cycle interrupted: " + type(exc).__name__, agent="engineer-1")
            except Exception as persistence_error:
                raise RuntimeIntegrationError(
                    "runtime cycle failed and interruption could not be recorded; reconciliation required"
                ) from persistence_error
            raise
        return {
            "schema": "genesis.runtime-cycle/1", "cycle": cycle, "goal": goal,
            "preflight": available, "task_id": task_id, "task_status": "completed",
            "lease": lease, "review": review,
            "ingest": ingest, "reflection": reflection, "organism": organism,
            "world": world, "embodied": {"tick": self.embodied.tick, "events": embodied["events"],
                "sensors_provenance": sensors["provenance"],
                "forward_range_m": sensors["bodies"]["probe"]["range_forward_m"]},
            "connectome": {"spikes": spikes, "steps": self.connectome.steps},
            "events": len(self.event_bus.events), "ghost": ghost,
        }

    def run_agent(self, goal: str, responses: list[str]) -> dict[str, Any]:
        """Run the existing torch-backed GenesisAgent control loop when available."""
        self._assert_workspace()
        try:
            from .agent import GenesisAgent, ScriptedBackend
        except Exception as exc:  # torch unavailable on a stdlib-only worker
            raise RuntimeIntegrationError("torch-backed GenesisAgent unavailable: %s" % type(exc).__name__) from exc
        agent = GenesisAgent(ScriptedBackend(responses), default_registry(),
                             workspace=self.workspace, max_steps=4)
        return agent.run(goal).to_dict()

    def snapshot(self) -> dict[str, Any]:
        task_rows = self.hive.tasks.tasks
        task_counts = {status: sum(t.status == status for t in task_rows.values())
                       for status in ("pending", "running", "completed", "failed", "interrupted", "abandoned")}
        return {
            "schema": "genesis.runtime-snapshot/1",
            "identity_id": self.identity.identity_id,
            "identity_head": self.identity.current.hash,
            "identity_verified": self.identity.verify(),
            "cycles": int(self.identity.current.state.get("cycles", 0)),
            "memory": self.memory.stats(),
            "graph": self.graph.stats(),
            "tasks": {"counts": task_counts,
                      "reconcile_required": sorted(k for k,t in task_rows.items()
                          if t.status == "interrupted" or (_runtime_cycle_number(k) is not None
                                                          and t.status in ("pending", "running"))),
                      "snapshot_digest": self._task_digest,
                      "state_scope": "recorded_local_task_states_not_current_evidence"},
            "ghost_head": self.ghost.traces[-1].trace_hash if self.ghost.traces else None,
            "ghost_verified": self.ghost.verify(self.identity),
            "organism": self.organism.interoception(),
            "world_tick": self.world.state.tick,
            "embodied_tick": self.embodied.tick,
            "embodied_digest": self.embodied.snapshot()["digest_sha256"],
            "reflections": self.reflections.summary(),
        }


def _observation_fingerprint(paths):
    observations = {}
    for path in paths:
        try:
            info = path.lstat()
        except FileNotFoundError:
            observations[path] = None
        else:
            observations[path] = (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                                  info.st_mtime_ns, info.st_nlink)
    return observations


def inspect_runtime_recovery(root: str | os.PathLike[str]) -> dict[str, Any]:
    """Read-only recovery observation; never opens a runtime or replays work."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise RuntimeIntegrationError("existing trusted runtime root required")
    marker = root / ".genesis-runtime-writer"
    identity_path, task_path = root / "identity.json", root / "runtime_tasks.json"
    graph_path, ghost_path = root / "graph_memory.json", root / "ghost.json"
    db = root / "memory.sqlite3"
    sidecars = [root / ("memory.sqlite3" + suffix) for suffix in ("-wal", "-shm", "-journal")]
    paths = [marker, identity_path, task_path, graph_path, ghost_path, db, *sidecars]
    before = _observation_fingerprint(paths)
    writer_present = before[marker] is not None
    sidecars_present = any(before[p] is not None for p in sidecars)
    observation = ("writer_claim_present" if writer_present else
                   "sqlite_sidecars_present" if sidecars_present else "quiescent_local_observation")
    try:
        identity = PersistentIdentity.load(_read_state(identity_path))
        if before[task_path] is None:
            tasks = {}
        else:
            tasks = TaskBoard._validated_snapshot(_read_bound_task_board(task_path, identity)["tasks"])
    except (IdentityError, HiveError) as exc:
        raise RuntimeIntegrationError("recovery identity or task snapshot invalid") from exc

    graph_records = {}
    ghost_traces = []
    memory = None
    if observation == "quiescent_local_observation":
        try:
            if before[graph_path] is not None:
                graph, _ = GenesisRuntime._parse_graph(_read_state(graph_path))
                graph_records = graph.records
        except RuntimeIntegrationError:
            graph_records = {}
        try:
            if before[ghost_path] is not None:
                ghost_traces = Ghost.restore(_read_state(ghost_path), identity).traces
        except ValueError:
            ghost_traces = []
        try:
            if before[db] is not None:
                _state_file(db)
                # immutable read-only mode avoids journal/shared-memory files;
                # never use it on a root with any observed SQLite sidecars.
                memory = sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
                memory.row_factory = sqlite3.Row
        except (RuntimeIntegrationError, sqlite3.Error):
            memory = None

    rows, reconcile = [], set()
    try:
        for task in sorted(tasks.values(), key=lambda t:t.task_id):
            row = {"task_id": task.task_id, "recorded_status": task.status,
                   "receipt_scope": "not_runtime_cycle_receipt",
                   "current_evidence": "not_checked", "checks": {}}
            if task.status in ("running", "interrupted") or (task.status == "pending" and _runtime_cycle_number(task.task_id) is not None):
                reconcile.add(task.task_id)
            if task.status == "interrupted":
                row["current_evidence"] = "uncertain_partial_effects"
                row["outcome_verified"] = False
                row["reconcile_reason"] = task.result["error"]
            if task.status == "abandoned":
                owner_matches = task.result["owner"] == identity.owner
                row["current_evidence"] = ("abandoned_without_replay" if owner_matches
                                           else "abandonment_owner_mismatch")
                row["checks"]["owner_matches_local_identity"] = owner_matches
                row["outcome_verified"] = False
                row["prior_status"] = task.result["prior_status"]
                if not owner_matches:
                    reconcile.add(task.task_id)
            if task.status == "completed" and _runtime_cycle_number(task.task_id) is not None:
                matched_identity = _cycle_identity_matches(task, identity)
                row["checks"]["identity_head_retained"] = matched_identity
                evidence = task.result.get("evidence") if type(task.result) is dict else None
                if type(task.result) is dict and "evidence" not in task.result:
                    row["receipt_scope"] = "legacy_identity_only"
                    row["current_evidence"] = ("legacy_identity_retained_not_full_receipt" if matched_identity
                                               else "incomplete_or_mismatched_local_evidence")
                    reconcile.add(task.task_id)
                elif not _cycle_evidence_shape(evidence):
                    row["receipt_scope"] = "malformed_runtime_receipt"
                    row["current_evidence"] = "incomplete_or_mismatched_local_evidence"
                    reconcile.add(task.task_id)
                else:
                    row["receipt_scope"] = "explicit_runtime_receipt"
                    if observation != "quiescent_local_observation":
                        row["current_evidence"] = "not_checked_" + observation
                        reconcile.add(task.task_id)
                    else:
                        expected_text = "cycle %d goal: %s" % (_runtime_cycle_number(task.task_id), task.title)
                        content_hash = hashlib.sha256(expected_text.encode("utf-8")).hexdigest()
                        record = graph_records.get(evidence["graph_id"])
                        row["checks"]["graph_receipt_matches"] = (
                            record is not None and record.text == expected_text and content_hash == evidence["source_hash"])
                        expected_extra = _digest({"cycle": _runtime_cycle_number(task.task_id), "task_id": task.task_id})
                        row["checks"]["ghost_receipt_matches"] = any(
                            trace.trace_hash == evidence["ghost_head"]
                            and trace.identity_head == task.result["identity_head"]
                            and trace.extra_digest == expected_extra for trace in ghost_traces)
                        memory_matches = False
                        if memory is not None:
                            try:
                                raw = memory.execute("SELECT * FROM memory_items WHERE id=?",
                                                     (evidence["memory_id"],)).fetchone()
                                if raw is not None:
                                    item = LayeredMemoryStore._row(raw)
                                    memory_matches = (item.content == expected_text
                                        and item.source == "runtime/cycle" and item.kind == "event"
                                        and item.source_hash == evidence["source_hash"]
                                        and task.task_id in item.evidence and task.result["identity_head"] in item.evidence)
                            except (ValueError, sqlite3.Error, KeyError, TypeError):
                                memory_matches = False
                        row["checks"]["memory_receipt_matches"] = memory_matches
                        row["current_evidence"] = ("matched_local_receipt" if all(row["checks"].values())
                                                   else "incomplete_or_mismatched_local_evidence")
                        if not all(row["checks"].values()):
                            reconcile.add(task.task_id)
            rows.append(row)
    finally:
        if memory is not None:
            memory.close()
    if _observation_fingerprint(paths) != before:
        observation = "observation_changed"
        for row in rows:
            if row["receipt_scope"] != "not_runtime_cycle_receipt":
                row["current_evidence"] = "not_checked_observation_changed"
                row["checks"] = {}
                reconcile.add(row["task_id"])
    return {"schema": "genesis.runtime-recovery-inspection/1", "observation": observation,
            "task_snapshot_present": before[task_path] is not None, "tasks": rows, "reconcile_required": sorted(reconcile),
            "read_only": True, "independent_acceptance": False,
            "scope": "local recorded outcomes and retained receipts, not external completion or atomic snapshot"}


def demo(root: str | os.PathLike[str], *, owner: str = "owner") -> dict[str, Any]:
    runtime = GenesisRuntime(root, owner=owner)
    try:
        ingested = runtime.ingest("Silicon has a calculated diamond-cubic density near 2330 kg/m3.",
                                  source="mat/calculated", confidence=0.9, tags=["materials", "silicon"],
                                  evidence=["MAT calculated result"])
        linked = runtime.ingest("Diamond-cubic silicon has a lattice parameter near 543 pm.",
                                source="mat/calculated", confidence=0.85, tags=["materials", "silicon"])
        link = runtime.link_memory(ingested["graph_id"], linked["graph_id"], "supports")
        recall = runtime.recall("silicon diamond cubic density silicon")
        calc = runtime.execute_tool("calculator", {"expression": "28.0855 / 1000 * 8 / (6.02214076e23 * (543.1e-12)**3)"})
        lowbit = runtime.lowbit_roundtrip()
        protocol = runtime.protocol_roundtrip({"silicon_density_note": "calculated"})
        cycle = runtime.run_cycle("Connect silicon calculation to Genesis runtime memory")
        evidence = {
            "schema": "genesis.runtime-demo/1",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "ingest": [ingested, linked], "link": link, "recall": recall,
            "tool_calculator": calc, "lowbit": lowbit, "protocol": protocol,
            "cycle": cycle, "snapshot": runtime.snapshot(),
        }
        evidence["evidence_digest"] = _digest(evidence)
        return evidence
    finally:
        runtime.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="genesis-runtime", description="Genesis integrated native runtime")
    parser.add_argument("--root", default="runs/runtime")
    parser.add_argument("--owner", default=None)
    parser.add_argument("--reason", help="explicit reason for abandoning unreconciled work")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--inspect-recovery", action="store_true")
    mode.add_argument("--abandon-recovery", metavar="TASK")
    args = parser.parse_args(argv)
    if args.reason is not None and args.abandon_recovery is None:
        parser.error("--reason requires --abandon-recovery")
    if args.abandon_recovery is not None:
        if not args.owner or not args.reason or not args.reason.strip():
            parser.error("--abandon-recovery requires explicit --owner and --reason")
        root = Path(args.root)
        if not root.is_dir() or root.is_symlink() or _state_file(root / "runtime_tasks.json", absent_ok=True) is None:
            parser.error("--abandon-recovery requires an existing task snapshot")
        runtime = GenesisRuntime(root, owner=args.owner)
        try:
            out = runtime.abandon_recovery_task(args.abandon_recovery, args.reason, owner=args.owner)
        finally:
            runtime.close()
    elif args.inspect_recovery:
        out = inspect_runtime_recovery(args.root)
    elif args.demo:
        out = demo(args.root, owner=args.owner if args.owner is not None else "owner")
    else:
        runtime = GenesisRuntime(args.root, owner=args.owner if args.owner is not None else "owner")
        try:
            out = runtime.snapshot()
        finally:
            runtime.close()
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
