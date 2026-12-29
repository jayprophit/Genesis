#!/usr/bin/env python3
"""Genesis native Hive Mind / Singular Mind / Smart Mesh foundation.

Derived from the owner-original jayprophit/hive-mind-rea-template principles:
local-first, hardware-aware model selection, idempotent activity records,
preflight checks, graceful degradation, shared blackboard with provenance,
explicit role-based collaboration, isolated worktree leases, checkpoint/resume,
consensus with minority-opinion preservation, critics and recovery.
Pure standard library; standalone and independent of Aetherius ONE runtime.
"""
from dataclasses import dataclass, field
from typing import Any, Callable
import copy, json, uuid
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
    """Hardware-aware local-first selection with optional provider fallback."""
    candidates = [m for m in models if m.ram_gb <= profile.ram_gb and (m.local or cloud_allowed)]
    candidates.sort(key=lambda m: (not m.tool_calling, not m.local, m.ram_gb, m.name))
    if not candidates:
        return {"ok": False, "selected": None, "fallbacks": [], "degraded": True, "reason": "no model fits hardware or policy"}
    selected = candidates[0]
    fallbacks = candidates[1:]
    return {"ok": True, "selected": selected.name, "provider": selected.provider, "fallbacks": [m.name for m in fallbacks], "degraded": not selected.tool_calling}

@dataclass
class ActivityRecord:
    request_id: str
    actor: str
    action: str
    status: str = "started"
    result: Any = None

class IdempotentActivityLog:
    def __init__(self): self.records: dict[str, ActivityRecord] = {}
    def start(self, request_id: str, actor: str, action: str) -> tuple[ActivityRecord, bool]:
        if not request_id: raise HiveError("request_id required")
        if request_id in self.records: return self.records[request_id], False
        rec = ActivityRecord(request_id=request_id, actor=actor, action=action)
        self.records[request_id] = rec
        return rec, True
    def finish(self, request_id: str, status: str, result: Any = None) -> ActivityRecord:
        if request_id not in self.records: raise HiveError("unknown request_id")
        rec = self.records[request_id]
        if rec.status not in ("started", "failed"):
            # idempotent finish: keep terminal result, do not duplicate side effects
            return rec
        rec.status = status; rec.result = result
        return rec

class Preflight:
    def __init__(self, required: list[str] | None = None, optional: list[str] | None = None):
        self.required = list(required or []); self.optional = list(optional or [])
    def run(self, available: dict[str, bool]) -> dict[str, Any]:
        failures = [x for x in self.required if not available.get(x, False)]
        warnings = [x for x in self.optional if not available.get(x, False)]
        return {"ok": not failures, "failures": failures, "warnings": warnings, "degraded": bool(warnings) and not failures}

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
    def __init__(self): self.facts: list[Fact] = []; self.contradictions: list[dict[str, Any]] = []
    def publish(self, fact: Fact) -> dict[str, Any]:
        if not fact.source or not fact.task_id or not fact.revision:
            raise HiveError("fact requires source, task_id and revision provenance")
        if not 0.0 <= fact.confidence <= 1.0: raise HiveError("confidence must be 0..1")
        prior = [f for f in self.facts if f.key == fact.key and f.value != fact.value]
        self.facts.append(fact)
        rec = {"stored": True, "key": fact.key, "contradictions": []}
        for p in prior:
            c = {"key": fact.key, "existing": p.value, "incoming": fact.value, "sources": [p.source, fact.source], "preserved": True}
            self.contradictions.append(c); rec["contradictions"].append(c)
        return rec
    def current(self, key: str) -> list[Fact]:
        return [f for f in self.facts if f.key == key]

class WorktreeLeases:
    def __init__(self): self.leases: dict[str, dict[str, Any]] = {}
    def acquire(self, path: str, agent: str, lease_id: str, ttl: int = 300) -> dict[str, Any]:
        if path in self.leases and self.leases[path]["agent"] != agent:
            raise HiveError("path lease conflict: %s held by %s" % (path, self.leases[path]["agent"]))
        lease = {"path": path, "agent": agent, "lease_id": lease_id, "ttl": ttl}
        self.leases[path] = lease
        return dict(lease)
    def release(self, path: str, agent: str) -> None:
        if path not in self.leases: return
        if self.leases[path]["agent"] != agent: raise HiveError("lease owned by another agent")
        del self.leases[path]

@dataclass
class Task:
    task_id: str
    title: str
    capability: str
    dependencies: list[str] = field(default_factory=list)
    status: str = "pending"
    assigned_to: str | None = None
    result: Any = None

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


class TaskBoard:
    """Trusted-local task lifecycle, not external worker authentication."""
    def __init__(self, eligible: Callable[[str, str], bool] | None = None):
        self._tasks: dict[str, Task] = {}
        self._eligible = eligible
        self._lock = RLock()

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
        self._tasks[task.task_id] = copy.deepcopy(task)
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
        t.status = "running"
        t.assigned_to = agent
        return copy.deepcopy(t)

    def _finish(self, task_id, status, result, agent):
        t = self._get(task_id)
        if not _named(agent) or t.assigned_to != agent:
            raise HiveError("task transition requires its claimant")
        proposed = _task_json(result)
        if t.status in ("completed", "failed"):
            if t.status == status and _task_json(t.result) == proposed:
                return copy.deepcopy(t)
            raise HiveError("terminal task outcome cannot be rewritten")
        if t.status != "running":
            raise HiveError("task is not running")
        t.status = status
        t.result = copy.deepcopy(result)
        return copy.deepcopy(t)

    @_board_lock
    def complete(self, task_id: str, result: Any = None, *, agent: str | None = None) -> Task:
        return self._finish(task_id, "completed", result, agent)

    @_board_lock
    def fail(self, task_id: str, reason: str, *, agent: str | None = None) -> Task:
        if not _named(reason):
            raise HiveError("task failure reason required")
        return self._finish(task_id, "failed", {"error": reason}, agent)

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
    def __init__(self, roles: RoleRegistry | None = None, preflight: Preflight | None = None):
        self.roles = roles or RoleRegistry()
        self.preflight = preflight or Preflight(required=["local_model"])
        self.blackboard = SharedBlackboard()
        self._specialists: dict[str, Specialist] = {}
        self.tasks = TaskBoard(self._eligible_for_task)
        self.activity = IdempotentActivityLog()
        self.leases = WorktreeLeases()
        self._checkpoints: list[dict[str, Any]] = []
        self.minority_opinions: list[dict[str, Any]] = []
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
              "facts": len(self.blackboard.facts)}
        self._checkpoints.append(cp)
        return copy.deepcopy(cp)

    def resume(self, checkpoint_id: str) -> dict[str, Any]:
        cp = next((c for c in self._checkpoints if c["id"] == checkpoint_id), None)
        if not cp:
            raise HiveError("unknown checkpoint")
        self.tasks.verify_resume(cp["tasks"])
        return {"resumed": True, "label": cp["label"], "state": copy.deepcopy(cp["state"]),
                "task_count": len(cp["tasks"]), "scope": "matching_local_checkpoint_only"}

    def consensus(self, proposals: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Evidence-based vote; preserves minority opinions rather than deleting them."""
        if not proposals: return {"decision": None, "status": "no_proposals", "minority": []}
        votes = {k: float(v.get("votes", 0)) for k, v in proposals.items()}
        total = sum(max(0.0, x) for x in votes.values())
        if total <= 0: return {"decision": None, "status": "no_support", "minority": [{"proposal": k, "reason": "no votes"} for k in proposals]}
        best = max(votes, key=votes.get)
        share = votes[best] / total
        minority = [{"proposal": k, "votes": votes[k], "evidence": proposals[k].get("evidence")} for k in proposals if k != best]
        self.minority_opinions.extend(minority)
        if share > 0.5:
            return {"decision": best, "status": "consensus", "share": share, "minority": minority, "evidence": proposals[best].get("evidence")}
        return {"decision": None, "status": "unresolved_disagreement", "minority": minority}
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
