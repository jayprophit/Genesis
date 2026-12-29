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
    Fact, HiveError, NativeHiveMind, Preflight, Role, RoleRegistry, SmartMesh, Specialist, Task,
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
        if self.workspace.is_symlink() or not self.workspace.is_dir():
            raise RuntimeIntegrationError("trusted runtime workspace required")
        self.graph_counter = 0
        self.graph = HybridGraphMemory()
        if _state_file(self.graph_path,absent_ok=True) is not None:
            self._load_graph(_read_state(self.graph_path))
        if _state_file(self.ghost_path,absent_ok=True) is not None:
            self.ghost = Ghost.restore(_read_state(self.ghost_path), self.identity)
        else:
            self.ghost = Ghost(self.identity)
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
            self.hive = NativeHiveMind(self.roles, Preflight(required=["local_model"]),
                                       task_snapshot=self._load_task_snapshot(), task_persist=self._persist_tasks)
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
        return {"identity_id": self.identity.identity_id, "owner": self.identity.owner,
                "identity_root_hash": self.identity.versions[0].hash}

    def _read_task_board(self):
        data = _read_state(self.task_path)
        expected_keys = {"schema", "identity", "tasks", "digest"}
        if (type(data) is not dict or set(data) != expected_keys
                or data["schema"] != "genesis.runtime-task-board/1"
                or data["identity"] != self._task_identity() or type(data["tasks"]) is not dict):
            raise RuntimeIntegrationError("task snapshot identity or schema mismatch")
        body = {k: v for k, v in data.items() if k != "digest"}
        try:
            actual = "sha256:" + hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()
        except IdentityError as exc:
            raise RuntimeIntegrationError("task snapshot cannot be canonicalized") from exc
        if data["digest"] != actual:
            raise RuntimeIntegrationError("task snapshot digest mismatch")
        return data

    def _load_task_snapshot(self):
        if _state_file(self.task_path, absent_ok=True) is None:
            return None
        data = self._read_task_board()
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
        self.graph = graph
        self.graph_counter = highwater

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
        return {"decision": entry.decision, "summary": self.reflections.summary(),
                "issues": self.reflections.adversarial_review()}

    def contradictions(self, claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return detect_contradictions(claims)

    def execute_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self._assert_claim()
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

    def run_cycle(self, goal: str, *, confidence: float = 0.9, correct: bool = True,
                  actuator_force: tuple[float, float] = (0.5, 0.0)) -> dict[str, Any]:
        self._assert_claim()
        cycle = int(self.identity.current.state.get("cycles", 0)) + 1
        available = self.hive.preflight_check({"local_model": True, "workspace": True})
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
                self.smart_mesh.release("workspace/cycle", "engineer-1")
            ingest = self.ingest("cycle %d goal: %s" % (cycle, goal), source="runtime/cycle",
                                 kind="event", confidence=confidence,
                                 tags=["cycle"], evidence=[task_id, self.identity.current.hash])
            reflection = self.reflect(goal, confidence, correct, "runtime cycle %d" % cycle)
            organism = self.organism.step(compute_load=0.5)
            world = self.world.step({"genesis": "east" if cycle % 2 else "west"})
            embodied = self.embodied.step({"probe": actuator_force})
            sensors = self.embodied.read_sensors(max_range_m=5.0)
            spikes = self.connectome.step([1.0] + [0.0] * (self.connectome.n_neurons - 1))
            self.event_bus.publish("runtime.cycle", {"cycle": cycle, "goal": goal}, sender="genesis")
            ghost = self.observe_ghost({"cycle": cycle, "task_id": task_id})
            self._save()
            self.hive.tasks.complete(task_id, {"goal": goal, "identity_head": self.identity.current.hash},
                                     agent="engineer-1")
        except Exception as exc:
            try:
                self.hive.tasks.fail(task_id, "runtime cycle failed: " + type(exc).__name__, agent="engineer-1")
            except Exception as persistence_error:
                raise RuntimeIntegrationError(
                    "runtime cycle failed and terminal task outcome could not be recorded; reconciliation required"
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
        self._assert_claim()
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
                       for status in ("pending", "running", "completed", "failed", "interrupted")}
        return {
            "schema": "genesis.runtime-snapshot/1",
            "identity_id": self.identity.identity_id,
            "identity_head": self.identity.current.hash,
            "identity_verified": self.identity.verify(),
            "cycles": int(self.identity.current.state.get("cycles", 0)),
            "memory": self.memory.stats(),
            "graph": self.graph.stats(),
            "tasks": {"counts": task_counts,
                      "reconcile_required": sorted(k for k,t in task_rows.items() if t.status == "interrupted"),
                      "snapshot_digest": self._task_digest},
            "ghost_head": self.ghost.traces[-1].trace_hash if self.ghost.traces else None,
            "ghost_verified": self.ghost.verify(self.identity),
            "organism": self.organism.interoception(),
            "world_tick": self.world.state.tick,
            "embodied_tick": self.embodied.tick,
            "embodied_digest": self.embodied.snapshot()["digest_sha256"],
            "reflections": self.reflections.summary(),
        }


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
    parser.add_argument("--owner", default="owner")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args(argv)
    if args.demo:
        out = demo(args.root, owner=args.owner)
    else:
        runtime = GenesisRuntime(args.root, owner=args.owner)
        try:
            out = runtime.snapshot()
        finally:
            runtime.close()
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
