#!/usr/bin/env python3
"""Genesis native Hive Mind / Singular Mind / Smart Mesh foundation.

Derived from the owner-original jayprophit/hive-mind principles (formerly hive-mind-rea-template):
local-first, hardware-aware model selection, idempotent activity records,
preflight checks, graceful degradation, shared blackboard with provenance,
explicit role-based collaboration, cooperating logical worktree leases, checkpoint/resume,
consensus with minority-opinion preservation, critics and recovery.
Pure standard library; standalone and independent of Aetherius ONE runtime.
"""
from dataclasses import dataclass, field
from typing import Any, Callable
import copy, json, uuid, math, hashlib, time
from functools import wraps
from threading import RLock
from .identity import canonical, IdentityError

class HiveError(ValueError): pass

@dataclass(frozen=True)
class ModelOption:
    name: str
    provider: str
    ram_gb: float
    local: bool = True
    tool_calling: bool = False

@dataclass(frozen=True)
class HardwareProfile:
    ram_gb: float
    cpu_cores: int = 2
    disk_gb: float = 20
    gpu: bool = False

def select_model_stack(profile: HardwareProfile, models: list[ModelOption], cloud_allowed: bool = False) -> dict[str, Any]:
    """Rank declared options only; no provider calls, availability or spend approval."""
    def valid_number(value, minimum, *, inclusive):
        if type(value) not in (int, float):
            return False
        try:
            return math.isfinite(value) and (value >= minimum if inclusive else value > minimum)
        except OverflowError:
            return False

    if (not isinstance(profile, HardwareProfile)
            or not valid_number(profile.ram_gb, 0, inclusive=False)
            or type(profile.cpu_cores) is not int or profile.cpu_cores <= 0
            or not valid_number(profile.disk_gb, 0, inclusive=True) or type(profile.gpu) is not bool
            or type(cloud_allowed) is not bool or type(models) is not list):
        raise HiveError("typed hardware profile, model list and explicit cloud policy required")
    names = set()
    for m in models:
        if (not isinstance(m, ModelOption) or not _named(m.name) or not _named(m.provider)
                or type(m.local) is not bool or type(m.tool_calling) is not bool
                or not valid_number(m.ram_gb, 0, inclusive=not m.local) or m.name in names):
            raise HiveError("invalid or duplicate declared model option")
        names.add(m.name)
    candidates = [m for m in models if m.ram_gb <= profile.ram_gb and (m.local or cloud_allowed)]
    # A fit local option always precedes a remote one, even where remote
    # advertises tools. Within each locality prefer tools, then lower RAM.
    candidates.sort(key=lambda m: (not m.local, not m.tool_calling, m.ram_gb, m.name))
    scope = {"selection_scope": "declared_metadata_only", "inference_executed": False,
             "provider_availability_verified": False, "external_execution_authorized": False}
    if not candidates:
        return dict(scope, ok=False, selected=None, fallbacks=[], degraded=True,
                    reason="no model fits hardware or policy")
    selected = candidates[0]
    return dict(scope, ok=True, selected=selected.name, provider=selected.provider,
                local=selected.local, fallbacks=[m.name for m in candidates[1:]],
                degraded=not selected.tool_calling)

def _named(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def _task_json(value):
    try:
        return canonical(value)
    except IdentityError as exc:
        raise HiveError("task state requires bounded typed JSON") from exc


def _board_lock(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


@dataclass
class ActivityRecord:
    request_id: str
    actor: str
    action: str
    status: str = "started"
    result: Any = None

class IdempotentActivityLog:
    """Local activity identity and terminal result integrity, not durable effects."""
    def __init__(self):
        self._records: dict[str, ActivityRecord] = {}
        self._lock = RLock()

    @property
    @_board_lock
    def records(self):
        return copy.deepcopy(self._records)

    @_board_lock
    def start(self, request_id: str, actor: str, action: str) -> tuple[ActivityRecord, bool]:
        if not all(_named(v) for v in (request_id, actor, action)):
            raise HiveError("request, actor and action are required")
        if request_id in self._records:
            existing = self._records[request_id]
            if (existing.actor, existing.action) != (actor, action):
                raise HiveError("activity request identity conflict")
            return copy.deepcopy(existing), False
        rec = ActivityRecord(request_id=request_id, actor=actor, action=action)
        self._records[request_id] = rec
        return copy.deepcopy(rec), True

    @_board_lock
    def finish(self, request_id: str, status: str, result: Any = None, *, actor: str | None = None) -> ActivityRecord:
        if not _named(request_id) or request_id not in self._records:
            raise HiveError("unknown request_id")
        rec = self._records[request_id]
        if actor != rec.actor or not _named(actor):
            raise HiveError("activity transition requires its actor")
        if status not in ("completed", "failed"):
            raise HiveError("terminal activity status required")
        encoded = _task_json(result)
        if rec.status != "started":
            if rec.status == status and _task_json(rec.result) == encoded:
                return copy.deepcopy(rec)
            raise HiveError("terminal activity outcome cannot be rewritten")
        rec.status = status
        rec.result = copy.deepcopy(result)
        return copy.deepcopy(rec)

class Preflight:
    def __init__(self, required: list[str] | None = None, optional: list[str] | None = None):
        for values in (required, optional):
            if values is not None and (not isinstance(values, list) or not all(_named(v) for v in values)
                    or len(set(values)) != len(values)):
                raise HiveError("preflight capability names must be unique strings")
        self.required = list(required or [])
        self.optional = list(optional or [])
        if set(self.required).intersection(self.optional):
            raise HiveError("preflight required and optional capabilities must differ")

    def run(self, available: dict[str, bool]) -> dict[str, Any]:
        if type(available) is not dict or not all(_named(k) and type(v) is bool for k, v in available.items()):
            raise HiveError("preflight availability requires explicit boolean values")
        failures = [x for x in self.required if available.get(x) is not True]
        warnings = [x for x in self.optional if available.get(x) is not True]
        return {"ok": not failures, "failures": failures, "warnings": warnings,
                "degraded": bool(warnings) and not failures}

@dataclass
class Fact:
    key: str
    value: Any
    source: str
    agent: str
    task_id: str
    revision: str
    confidence: float = 0.5

class SharedBlackboard:
    """Local claimed-provenance board with detached facts, not truth verification."""
    def __init__(self):
        self._facts: list[Fact] = []
        self._contradictions: list[dict[str, Any]] = []
        self._lock = RLock()

    @property
    @_board_lock
    def facts(self):
        return copy.deepcopy(self._facts)

    @property
    @_board_lock
    def contradictions(self):
        return copy.deepcopy(self._contradictions)

    @staticmethod
    def _identity(fact):
        return (fact.key, fact.source, fact.agent, fact.task_id, fact.revision)

    @_board_lock
    def publish(self, fact: Fact) -> dict[str, Any]:
        if not isinstance(fact, Fact) or not all(_named(v) for v in self._identity(fact)):
            raise HiveError("fact requires key, source, agent, task and revision provenance")
        if type(fact.confidence) not in (float, int) or not math.isfinite(fact.confidence) or not 0 <= fact.confidence <= 1:
            raise HiveError("confidence must be finite in 0..1")
        encoded = _task_json(fact.value)
        rec = {"stored": True, "key": fact.key, "contradictions": [], "truth_verified": False}
        for existing in self._facts:
            if self._identity(existing) == self._identity(fact):
                if _task_json(existing.value) != encoded or existing.confidence != fact.confidence:
                    raise HiveError("fact revision identity conflict")
                return dict(rec, stored=False)
        retained = copy.deepcopy(fact)
        for existing in self._facts:
            if existing.key != fact.key or _task_json(existing.value) == encoded:
                continue
            disagreement = {"key": fact.key, "existing": copy.deepcopy(existing.value),
                            "incoming": copy.deepcopy(retained.value),
                            "sources": [existing.source, retained.source],
                            "agents": [existing.agent, retained.agent],
                            "tasks": [existing.task_id, retained.task_id],
                            "revisions": [existing.revision, retained.revision],
                            "preserved": True, "truth_verified": False}
            self._contradictions.append(disagreement)
            rec["contradictions"].append(copy.deepcopy(disagreement))
        self._facts.append(retained)
        return rec

    @_board_lock
    def snapshot_digest(self):
        encoded = _task_json([vars(fact) for fact in self._facts])
        return "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    @_board_lock
    def current(self, key: str) -> list[Fact]:
        if not _named(key):
            raise HiveError("fact key required")
        return copy.deepcopy([f for f in self._facts if f.key == key])

class WorktreeLeases:
    """Cooperating in-process logical-path grants, not filesystem isolation.

    TTL is an observed deadline, not permission to take over a stale worker:
    an expired grant still conflicts until its exact holder releases it.
    """
    def __init__(self, *, clock=None):
        self._leases: dict[str, dict[str, Any]] = {}
        self._used_ids: set[str] = set()
        self._lock = RLock()
        self._clock = time.monotonic if clock is None else clock

    @staticmethod
    def _path(path):
        # Canonical relative logical names only: do not claim to resolve
        # host paths, symlinks, mounts or filesystems.
        if (not _named(path) or "\\" in path or "\x00" in path
                or any(part in ("", ".", "..") for part in path.split("/"))):
            raise HiveError("lease path must be a canonical relative logical path")
        return path

    @staticmethod
    def _overlaps(a, b):
        return a == b or a.startswith(b + "/") or b.startswith(a + "/")

    def _view(self, record, now):
        return {k: v for k, v in record.items() if k != "_deadline"} | {
            "expired": now >= record["_deadline"]}

    @property
    @_board_lock
    def leases(self):
        now = self._clock()
        return {path: self._view(lease, now) for path, lease in self._leases.items()}

    @_board_lock
    def acquire(self, path: str, agent: str, lease_id: str, ttl: int = 300) -> dict[str, Any]:
        path = self._path(path)
        if not _named(agent) or not _named(lease_id) or type(ttl) is not int or not 1 <= ttl <= 86400:
            raise HiveError("lease needs agent, identity and positive bounded integer TTL")
        now = self._clock()
        existing = self._leases.get(path)
        if existing is not None and (existing["agent"], existing["lease_id"], existing["ttl"]) == (agent, lease_id, ttl):
            if now >= existing["_deadline"]:
                raise HiveError("lease expired; exact release required")
            return self._view(existing, now)
        if lease_id in self._used_ids:
            raise HiveError("lease identity already used")
        for held_path in self._leases:
            if self._overlaps(path, held_path):
                raise HiveError("overlapping logical path already leased")
        lease = {"path": path, "agent": agent, "lease_id": lease_id, "ttl": ttl,
                 "_deadline": now + ttl}
        self._leases[path] = lease
        self._used_ids.add(lease_id)
        return self._view(lease, now)

    @_board_lock
    def release(self, path: str, agent: str, lease_id: str) -> None:
        path = self._path(path)
        if not _named(agent) or not _named(lease_id):
            raise HiveError("release requires exact lease identity and agent")
        existing = self._leases.get(path)
        if existing is None or (existing["agent"], existing["lease_id"]) != (agent, lease_id):
            raise HiveError("release does not match current lease")
        del self._leases[path]

@dataclass
class Task:
    task_id: str
    title: str
    capability: str
    dependencies: list[str] = field(default_factory=list)
    status: str = "pending"
    assigned_to: str | None = None
    result: Any = None



class TaskBoard:
    """Trusted-local task lifecycle, not external worker authentication."""
    def __init__(self, eligible: Callable[[str, str], bool] | None = None, *,
                 snapshot: dict[str, Any] | None = None,
                 persist: Callable[[dict[str, Any]], None] | None = None):
        self._tasks: dict[str, Task] = {}
        self._eligible = eligible
        self._persist = persist
        self._lock = RLock()
        if snapshot is not None:
            loaded = self._validated_snapshot(snapshot)
            interrupted = False
            for task in loaded.values():
                if task.status == "running":
                    task.status = "interrupted"
                    task.result = {"error": "prior runtime ended before terminal outcome",
                                   "reconcile_required": True}
                    interrupted = True
            if interrupted:
                self._commit(loaded)
            else:
                self._tasks = loaded

    @staticmethod
    def _validated_snapshot(snapshot):
        _task_json(snapshot)
        if type(snapshot) is not dict:
            raise HiveError("task snapshot must be an object")
        loaded = {}
        names = set(Task.__dataclass_fields__)
        for key, row in snapshot.items():
            if type(row) is not dict or set(row) != names:
                raise HiveError("invalid persisted task shape")
            task = Task(**copy.deepcopy(row))
            if (not all(_named(v) for v in (key, task.task_id, task.title, task.capability))
                    or key != task.task_id or type(task.dependencies) is not list
                    or not all(_named(d) for d in task.dependencies)
                    or len(set(task.dependencies)) != len(task.dependencies)):
                raise HiveError("invalid persisted task identity or dependencies")
            if task.status not in ("pending", "running", "completed", "failed", "interrupted", "abandoned"):
                raise HiveError("invalid persisted task status")
            if task.status == "pending":
                if task.assigned_to is not None or task.result is not None:
                    raise HiveError("pending task cannot have an actor or outcome")
            elif task.status != "abandoned" and not _named(task.assigned_to):
                raise HiveError("claimed task missing actor")
            if task.status == "running" and task.result is not None:
                raise HiveError("running task cannot have terminal outcome")
            if task.status == "failed" and (type(task.result) is not dict
                    or set(task.result) != {"error"} or not _named(task.result["error"])):
                raise HiveError("invalid persisted failure")
            if task.status == "interrupted" and (type(task.result) is not dict
                    or set(task.result) != {"error", "reconcile_required"}
                    or not _named(task.result["error"]) or task.result["reconcile_required"] is not True):
                raise HiveError("invalid persisted interruption")
            if task.status == "abandoned":
                result = task.result
                if (type(result) is not dict or set(result) != {"decision", "owner", "reason", "prior_status", "prior_result", "outcome_verified"}
                        or result["decision"] != "abandon_without_replay" or result["outcome_verified"] is not False
                        or not _named(result["owner"]) or not _named(result["reason"])):
                    raise HiveError("invalid persisted abandonment")
                if result["prior_status"] == "pending":
                    if task.assigned_to is not None or result["prior_result"] is not None:
                        raise HiveError("invalid pending abandonment")
                elif result["prior_status"] == "interrupted":
                    prior = result["prior_result"]
                    if (not _named(task.assigned_to) or type(prior) is not dict
                            or set(prior) != {"error", "reconcile_required"}
                            or not _named(prior["error"]) or prior["reconcile_required"] is not True):
                        raise HiveError("invalid interrupted abandonment")
                else:
                    raise HiveError("abandonment prior state invalid")
            loaded[key] = task
        # Validate dependency presence, terminal predecessors and acyclicity.
        remaining = {key: len(task.dependencies) for key, task in loaded.items()}
        dependents = {key: [] for key in loaded}
        for key, task in loaded.items():
            for dep in task.dependencies:
                unclaimed = task.status == "pending" or (task.status == "abandoned" and task.result["prior_status"] == "pending")
                if dep not in loaded or (not unclaimed and loaded[dep].status != "completed"):
                    raise HiveError("invalid persisted dependency state")
                dependents[dep].append(key)
        ready = [key for key, count in remaining.items() if count == 0]
        visited = 0
        while ready:
            key = ready.pop()
            visited += 1
            for other in dependents[key]:
                remaining[other] -= 1
                if remaining[other] == 0:
                    ready.append(other)
        if visited != len(loaded):
            raise HiveError("cyclic persisted task dependencies")
        return loaded

    def _commit(self, next_tasks):
        # The persistence callback writes the entire next snapshot before
        # it becomes the authoritative in-memory state.
        if self._persist is not None:
            self._persist(copy.deepcopy({k: vars(v) for k, v in next_tasks.items()}))
        self._tasks = next_tasks

    @property
    @_board_lock
    def tasks(self):
        return copy.deepcopy(self._tasks)

    def _get(self, task_id):
        if not _named(task_id) or task_id not in self._tasks:
            raise HiveError("unknown task")
        return self._tasks[task_id]

    @_board_lock
    def add(self, task: Task) -> Task:
        if not isinstance(task, Task) or not all(_named(v) for v in (task.task_id, task.title, task.capability)):
            raise HiveError("valid task identity, title and capability required")
        if task.task_id in self._tasks:
            raise HiveError("duplicate task")
        if task.status != "pending" or task.assigned_to is not None or task.result is not None:
            raise HiveError("new task must be unassigned and pending")
        if (not isinstance(task.dependencies, list) or not all(_named(d) for d in task.dependencies)
                or len(set(task.dependencies)) != len(task.dependencies)):
            raise HiveError("dependencies must be unique task identifiers")
        for dep in task.dependencies:
            if dep not in self._tasks:
                raise HiveError("unknown dependency " + dep)
        next_tasks = copy.deepcopy(self._tasks)
        next_tasks[task.task_id] = copy.deepcopy(task)
        self._commit(next_tasks)
        return copy.deepcopy(self._tasks[task.task_id])

    @_board_lock
    def ready(self) -> list[Task]:
        return copy.deepcopy([t for t in self._tasks.values() if t.status == "pending"
                              and all(self._tasks[d].status == "completed" for d in t.dependencies)])

    @_board_lock
    def claim(self, task_id: str, agent: str) -> Task:
        t = self._get(task_id)
        if t.status != "pending":
            raise HiveError("task not pending")
        if not _named(agent) or (self._eligible is not None and self._eligible(agent, t.capability) is not True):
            raise HiveError("agent lacks declared task capability")
        if not all(self._tasks[d].status == "completed" for d in t.dependencies):
            raise HiveError("dependencies incomplete")
        next_tasks = copy.deepcopy(self._tasks)
        next_tasks[task_id].status = "running"
        next_tasks[task_id].assigned_to = agent
        self._commit(next_tasks)
        return copy.deepcopy(self._tasks[task_id])

    def _finish(self, task_id, status, result, agent):
        t = self._get(task_id)
        if not _named(agent) or t.assigned_to != agent:
            raise HiveError("task transition requires its claimant")
        proposed = _task_json(result)
        if t.status in ("completed", "failed", "interrupted"):
            if t.status == status and _task_json(t.result) == proposed:
                return copy.deepcopy(t)
            raise HiveError("terminal task outcome cannot be rewritten")
        if t.status != "running":
            raise HiveError("task is not running")
        next_tasks = copy.deepcopy(self._tasks)
        next_tasks[task_id].status = status
        next_tasks[task_id].result = copy.deepcopy(result)
        self._commit(next_tasks)
        return copy.deepcopy(self._tasks[task_id])

    @_board_lock
    def complete(self, task_id: str, result: Any = None, *, agent: str | None = None) -> Task:
        return self._finish(task_id, "completed", result, agent)

    @_board_lock
    def fail(self, task_id: str, reason: str, *, agent: str | None = None) -> Task:
        if not _named(reason):
            raise HiveError("task failure reason required")
        return self._finish(task_id, "failed", {"error": reason}, agent)

    @_board_lock
    def interrupt(self, task_id: str, reason: str, *, agent: str | None = None) -> Task:
        """Record uncertain partial effects; do not represent them as known failure."""
        if not _named(reason):
            raise HiveError("task interruption reason required")
        return self._finish(task_id, "interrupted", {"error": reason, "reconcile_required": True}, agent)

    @_board_lock
    def abandon(self, task_id: str, *, owner: str, reason: str) -> Task:
        """Explicit local disposition, never proof of completion or failure."""
        if not _named(owner) or not _named(reason):
            raise HiveError("abandonment requires owner and reason")
        task = self._get(task_id)
        if task.status == "abandoned":
            if task.result["owner"] == owner and task.result["reason"] == reason:
                return copy.deepcopy(task)
            raise HiveError("abandonment decision cannot be rewritten")
        if task.status not in ("pending", "interrupted"):
            raise HiveError("only pending or interrupted tasks may be abandoned")
        decision = {"decision": "abandon_without_replay", "owner": owner, "reason": reason,
                    "prior_status": task.status, "prior_result": copy.deepcopy(task.result),
                    "outcome_verified": False}
        _task_json(decision)
        next_tasks = copy.deepcopy(self._tasks)
        next_tasks[task_id].status = "abandoned"
        next_tasks[task_id].result = decision
        self._commit(next_tasks)
        return copy.deepcopy(self._tasks[task_id])

    @_board_lock
    def snapshot(self):
        return copy.deepcopy({k: vars(v) for k, v in self._tasks.items()})

    @_board_lock
    def verify_resume(self, expected):
        # This in-memory checkpoint is not a rollback or replay authority.
        # Refuse different histories instead of resurrecting completed work.
        if _task_json(self.snapshot()) != _task_json(expected):
            raise HiveError("checkpoint does not match current task history")

@dataclass
class Role:
    role_id: str
    capabilities: set[str]
    kind: str = "specialist"  # supervisor/researcher/engineer/critic/reviewer

class RoleRegistry:
    def __init__(self):
        self._roles: dict[str, Role] = {}

    @property
    def roles(self):
        return copy.deepcopy(self._roles)

    def register(self, role: Role) -> None:
        if (not isinstance(role, Role) or not _named(role.role_id) or not _named(role.kind)
                or not isinstance(role.capabilities, set) or not all(_named(v) for v in role.capabilities)):
            raise HiveError("valid role identity and capability set required")
        if role.role_id in self._roles:
            raise HiveError("duplicate role")
        self._roles[role.role_id] = copy.deepcopy(role)
    def assemble(self, needed: list[str]) -> dict[str, Any]:
        """Automatically select a collaborative team; never return only a single picker menu."""
        team = []
        for cap in needed:
            matches = [r for r in self._roles.values() if cap in r.capabilities]
            if not matches: raise HiveError("no specialist for " + cap)
            # deterministic priority: engineer/researcher before fallback
            matches.sort(key=lambda r: (r.kind not in ("engineer", "researcher", "supervisor"), r.role_id))
            team.append({"capability": cap, "role_id": matches[0].role_id, "kind": matches[0].kind})
        # ensure independent reviewer/critic if any engineering work
        if any(x["kind"] in ("engineer", "researcher") for x in team):
            independents = [r for r in self._roles.values() if r.kind in ("critic", "reviewer") and "review" in r.capabilities]
            if not independents: raise HiveError("no independent critic/reviewer available")
            critic = sorted(independents, key=lambda r: r.role_id)[0]
            team.append({"capability": "review", "role_id": critic.role_id, "kind": critic.kind})
        return {"team": team, "collaborative": len(team) > 1}

@dataclass
class Specialist:
    agent_id: str
    role_id: str
    provider: str
    capabilities: set[str]
    permissions: set[str]

class NativeHiveMind:
    """Genesis native collective intelligence coordinator (standalone)."""
    def __init__(self, roles: RoleRegistry | None = None, preflight: Preflight | None = None, *,
                 task_snapshot: dict[str, Any] | None = None,
                 task_persist: Callable[[dict[str, Any]], None] | None = None):
        self.roles = roles or RoleRegistry()
        self.preflight = preflight or Preflight(required=["local_model"])
        self.blackboard = SharedBlackboard()
        self._specialists: dict[str, Specialist] = {}
        self.tasks = TaskBoard(self._eligible_for_task, snapshot=task_snapshot, persist=task_persist)
        self.activity = IdempotentActivityLog()
        self.leases = WorktreeLeases()
        self._checkpoints: list[dict[str, Any]] = []
        self._minority_opinions: list[dict[str, Any]] = []
        self._lock = RLock()
    @property
    def specialists(self):
        return copy.deepcopy(self._specialists)

    @property
    def checkpoints(self):
        return copy.deepcopy(self._checkpoints)

    def register_specialist(self, s: Specialist) -> None:
        if not isinstance(s, Specialist) or not all(_named(v) for v in (s.agent_id, s.role_id, s.provider)):
            raise HiveError("valid specialist identity required")
        if s.agent_id in self._specialists:
            raise HiveError("duplicate specialist")
        role = self.roles.roles.get(s.role_id)
        if (role is None or not isinstance(s.capabilities, set) or not isinstance(s.permissions, set)
                or not all(_named(v) for v in s.capabilities | s.permissions)
                or not s.capabilities <= role.capabilities):
            raise HiveError("specialist capability must match registered role")
        self._specialists[s.agent_id] = copy.deepcopy(s)

    def _eligible_for_task(self, agent_id, capability):
        specialist = self._specialists.get(agent_id)
        if specialist is None:
            return False
        role = self.roles.roles.get(specialist.role_id)
        return role is not None and capability in specialist.capabilities and capability in role.capabilities

    def preflight_check(self, available: dict[str, bool]) -> dict[str, Any]:
        return self.preflight.run(available)

    def checkpoint(self, label: str, state: dict[str, Any]) -> dict[str, Any]:
        if not _named(label) or not isinstance(state, dict):
            raise HiveError("checkpoint needs label and state object")
        _task_json(state)
        tasks = self.tasks.snapshot()
        _task_json(tasks)
        cp = {"id": "cp_%d" % (len(self._checkpoints) + 1), "label": label,
              "state": copy.deepcopy(state), "tasks": tasks,
              "facts": len(self.blackboard.facts), "facts_digest": self.blackboard.snapshot_digest()}
        self._checkpoints.append(cp)
        return copy.deepcopy(cp)

    def resume(self, checkpoint_id: str) -> dict[str, Any]:
        cp = next((c for c in self._checkpoints if c["id"] == checkpoint_id), None)
        if not cp:
            raise HiveError("unknown checkpoint")
        self.tasks.verify_resume(cp["tasks"])
        if self.blackboard.snapshot_digest() != cp["facts_digest"]:
            raise HiveError("checkpoint does not match current fact history")
        return {"resumed": True, "label": cp["label"], "state": copy.deepcopy(cp["state"]),
                "task_count": len(cp["tasks"]), "scope": "matching_local_checkpoint_only"}

    @property
    @_board_lock
    def minority_opinions(self):
        return copy.deepcopy(self._minority_opinions)

    @_board_lock
    def consensus(self, proposals: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Aggregate caller-declared weights, not authenticated voters or verified truth."""
        scope = {"trust_basis": "caller_declared_aggregate_weights",
                 "truth_verified": False, "independent_acceptance": False}
        if type(proposals) is not dict:
            raise HiveError("proposal mapping required")
        if not proposals:
            return dict(scope, decision=None, status="no_proposals", minority=[])
        _task_json(proposals)
        retained = []
        for key, proposal in sorted(proposals.items()):
            if (not _named(key) or type(proposal) is not dict
                    or not {"votes"} <= set(proposal) <= {"votes", "evidence"}):
                raise HiveError("proposal requires identity, declared vote weight and optional evidence")
            weight = proposal["votes"]
            if type(weight) not in (int, float) or not 0 <= weight <= 10**12 or not math.isfinite(weight):
                raise HiveError("declared vote weight must be finite and nonnegative")
            retained.append({"proposal": key, "votes": float(weight),
                             "evidence": copy.deepcopy(proposal.get("evidence"))})
        total = math.fsum(row["votes"] for row in retained)
        best = max(retained, key=lambda row: row["votes"])
        share = best["votes"] / total if total else 0.0
        decision = best["proposal"] if share > 0.5 else None
        # No majority means every submitted view remains unresolved.
        minority = [row for row in retained if row["proposal"] != decision]
        self._minority_opinions.extend(copy.deepcopy(minority))
        status = "consensus" if decision is not None else ("no_support" if not total else "unresolved_disagreement")
        result = dict(scope, decision=decision, status=status, minority=minority, share=share)
        if decision is not None:
            result["evidence"] = copy.deepcopy(best["evidence"])
        return result
    def independent_review(self, implementer_id: str, reviewer_id: str, artifact: Any) -> dict[str, Any]:
        if implementer_id == reviewer_id:
            raise HiveError("independent reviewer must differ from implementer")
        if implementer_id not in self._specialists or reviewer_id not in self._specialists:
            raise HiveError("unknown implementer or reviewer")
        reviewer = self._specialists[reviewer_id]
        role = self.roles.roles.get(reviewer.role_id)
        if (role is None or role.kind not in ("critic", "reviewer")
                or not self._eligible_for_task(reviewer_id, "review") or "review" not in reviewer.permissions):
            raise HiveError("eligible review role and permission required")
        return {"independent": True, "implementer": implementer_id, "reviewer": reviewer_id,
                "artifact_present": artifact is not None, "review_status": "assigned_not_performed",
                "independent_acceptance": False}

# Alias names from the original architecture
SingularMind = NativeHiveMind
SmartMesh = WorktreeLeases
