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

class TaskBoard:
    def __init__(self): self.tasks: dict[str, Task] = {}
    def add(self, task: Task) -> Task:
        if task.task_id in self.tasks: raise HiveError("duplicate task")
        for dep in task.dependencies:
            if dep not in self.tasks: raise HiveError("unknown dependency " + dep)
        self.tasks[task.task_id] = task; return task
    def ready(self) -> list[Task]:
        return [t for t in self.tasks.values() if t.status == "pending" and all(self.tasks[d].status == "completed" for d in t.dependencies)]
    def claim(self, task_id: str, agent: str) -> Task:
        t = self.tasks[task_id]
        if t.status != "pending": raise HiveError("task not pending")
        if not all(self.tasks[d].status == "completed" for d in t.dependencies): raise HiveError("dependencies incomplete")
        t.status = "running"; t.assigned_to = agent; return t
    def complete(self, task_id: str, result: Any = None) -> Task:
        t = self.tasks[task_id]; t.status = "completed"; t.result = result; return t
    def fail(self, task_id: str, reason: str) -> Task:
        t = self.tasks[task_id]; t.status = "failed"; t.result = {"error": reason}; return t

@dataclass
class Role:
    role_id: str
    capabilities: set[str]
    kind: str = "specialist"  # supervisor/researcher/engineer/critic/reviewer

class RoleRegistry:
    def __init__(self): self.roles: dict[str, Role] = {}
    def register(self, role: Role) -> None:
        if role.role_id in self.roles: raise HiveError("duplicate role")
        self.roles[role.role_id] = role
    def assemble(self, needed: list[str]) -> dict[str, Any]:
        """Automatically select a collaborative team; never return only a single picker menu."""
        team = []
        for cap in needed:
            matches = [r for r in self.roles.values() if cap in r.capabilities]
            if not matches: raise HiveError("no specialist for " + cap)
            # deterministic priority: engineer/researcher before fallback
            matches.sort(key=lambda r: (r.kind not in ("engineer", "researcher", "supervisor"), r.role_id))
            team.append({"capability": cap, "role_id": matches[0].role_id, "kind": matches[0].kind})
        # ensure independent reviewer/critic if any engineering work
        if any(x["kind"] in ("engineer", "researcher") for x in team):
            independents = [r for r in self.roles.values() if r.kind in ("critic", "reviewer")]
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
        self.tasks = TaskBoard()
        self.activity = IdempotentActivityLog()
        self.leases = WorktreeLeases()
        self.specialists: dict[str, Specialist] = {}
        self.checkpoints: list[dict[str, Any]] = []
        self.minority_opinions: list[dict[str, Any]] = []
    def register_specialist(self, s: Specialist) -> None:
        if s.agent_id in self.specialists: raise HiveError("duplicate specialist")
        self.specialists[s.agent_id] = s
    def preflight_check(self, available: dict[str, bool]) -> dict[str, Any]:
        return self.preflight.run(available)
    def checkpoint(self, label: str, state: dict[str, Any]) -> dict[str, Any]:
        cp = {"id": "cp_%d" % (len(self.checkpoints) + 1), "label": label, "state": copy.deepcopy(state), "tasks": copy.deepcopy({k: vars(v) for k, v in self.tasks.tasks.items()}), "facts": len(self.blackboard.facts)}
        self.checkpoints.append(cp); return cp
    def resume(self, checkpoint_id: str) -> dict[str, Any]:
        cp = next((c for c in self.checkpoints if c["id"] == checkpoint_id), None)
        if not cp: raise HiveError("unknown checkpoint")
        for tid, td in cp["tasks"].items():
            if tid not in self.tasks.tasks:
                self.tasks.tasks[tid] = Task(**td)
            else:
                self.tasks.tasks[tid] = Task(**td)
        return {"resumed": True, "label": cp["label"], "state": copy.deepcopy(cp["state"]), "task_count": len(cp["tasks"])}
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
        if implementer_id == reviewer_id: raise HiveError("independent reviewer must differ from implementer")
        if reviewer_id not in self.specialists: raise HiveError("unknown reviewer")
        return {"independent": True, "implementer": implementer_id, "reviewer": reviewer_id, "artifact_present": artifact is not None}

# Alias names from the original architecture
SingularMind = NativeHiveMind
SmartMesh = WorktreeLeases
