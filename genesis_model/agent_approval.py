"""Agent-Bridge approval hook (local policy simulation; stdlib only).

High-risk actions require owner-issued, request-scoped, one-time approval tokens.
Hard invariants are never bypassable. Audit entries are hash-chained for tamper
detection. No external Agent-Bridge service or real payment/chain action runs here.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from functools import wraps
from threading import RLock
from typing import Any

RISKS = ("low", "medium", "high", "critical")
HARD_INVARIANTS = frozenset({
    "disable_hard_invariants", "bypass_owner_consent", "export_secrets",
    "publish_private_unencrypted", "self_grant_capabilities",
})
HIGH_RISK_ACTIONS = frozenset({
    "real_payment", "custody", "live_trading", "mainnet_write", "token_issuance",
    "robotics_actuation", "medical_action", "identity_disclosure",
})


@dataclass
class AgentIdentity:
    agent_id: str
    capabilities: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class ApprovalRequest:
    request_id: str
    agent_id: str
    action: str
    risk: str
    capability: str | None = None


@dataclass(frozen=True)
class ApprovalToken:
    token_id: str
    request_id: str
    action: str
    owner_id: str
    expires_at: int
    used: bool = False


def _locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


def _identifier(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


class AgentApprovalHook:
    def __init__(self, owner_ids: set[str], clock: int = 0):
        if (not isinstance(owner_ids, (set, frozenset)) or not owner_ids
                or not all(_identifier(owner) for owner in owner_ids)):
            raise ValueError("at least one valid owner id required")
        if type(clock) is not int or clock < 0:
            raise ValueError("clock must be a nonnegative integer")
        self._lock = RLock()
        self._owner_ids = frozenset(owner_ids)
        self._tick = clock
        self._agents: dict[str, AgentIdentity] = {}
        self._requests: dict[str, ApprovalRequest] = {}
        self._tokens: dict[str, ApprovalToken] = {}
        self._seq = 0
        self.audit: list[dict[str, Any]] = []

    @property
    def owner_ids(self):
        return self._owner_ids

    @property
    @_locked
    def agents(self):
        return {key: AgentIdentity(value.agent_id, set(value.capabilities))
                for key, value in self._agents.items()}

    @property
    @_locked
    def requests(self):
        return {key: replace(value) for key, value in self._requests.items()}

    @property
    @_locked
    def tokens(self):
        return {key: replace(value) for key, value in self._tokens.items()}

    @property
    @_locked
    def tick(self):
        return self._tick

    @tick.setter
    @_locked
    def tick(self, value):
        if type(value) is not int or value < self._tick:
            raise ValueError("clock must be a nondecreasing integer")
        self._tick = value

    @_locked
    def register_agent(self, agent_id: str, capabilities: list[str] | None = None) -> None:
        if not _identifier(agent_id) or agent_id in self._agents:
            raise ValueError("agent id required and unique")
        if capabilities is not None and (not isinstance(capabilities, list) or
                not all(isinstance(c, str) and re.fullmatch(r"[a-z][a-z0-9_.:-]*", c) for c in capabilities)):
            raise ValueError("canonical capability identifiers required")
        self._agents[agent_id] = AgentIdentity(agent_id, set(capabilities or []))

    @_locked
    def grant_capability(self, owner_id: str, agent_id: str, capability: str) -> None:
        """Explicit trusted-local owner policy change; not remote authentication."""
        if owner_id not in self._owner_ids:
            raise PermissionError("owner approval required")
        agent = self._agents.get(agent_id)
        if agent is None or not isinstance(capability, str) or not re.fullmatch(r"[a-z][a-z0-9_.:-]*", capability):
            raise ValueError("unknown agent or invalid capability")
        agent.capabilities.add(capability)
        self._log("capability_granted", owner_id=owner_id, agent_id=agent_id, capability=capability)

    @_locked
    def revoke_capability(self, owner_id: str, agent_id: str, capability: str) -> None:
        """Explicit trusted-local owner policy change; not remote authentication."""
        if owner_id not in self._owner_ids:
            raise PermissionError("owner approval required")
        agent = self._agents.get(agent_id)
        if agent is None or capability not in agent.capabilities:
            raise ValueError("unknown agent or capability")
        agent.capabilities.remove(capability)
        self._log("capability_revoked", owner_id=owner_id, agent_id=agent_id, capability=capability)

    def _log(self, event: str, **kw: Any) -> None:
        prev = self.audit[-1]["hash"] if self.audit else "GENESIS"
        entry = {"event": event, **kw, "prev": prev}
        raw = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()
        entry["hash"] = hashlib.sha256(raw).hexdigest()
        self.audit.append(entry)

    @_locked
    def request(self, agent_id: str, action: str, risk: str, capability: str | None = None) -> ApprovalRequest:
        if agent_id not in self._agents:
            raise ValueError("unknown agent")
        if risk not in RISKS:
            raise ValueError("unknown risk")
        if not isinstance(action, str) or not re.fullmatch(r"[a-z][a-z0-9_.:-]*", action):
            raise ValueError("canonical action identifier required")
        if capability is not None and (not isinstance(capability, str) or
                                       not re.fullmatch(r"[a-z][a-z0-9_.:-]*", capability)):
            raise ValueError("canonical capability identifier required")
        if action in HIGH_RISK_ACTIONS and risk in ("low", "medium"):
            # Risk cannot be downgraded for recognised high-risk actions.
            risk = "high"
        self._seq += 1
        rid = f"req-{self._seq}"
        req = ApprovalRequest(rid, agent_id, action, risk, capability)
        self._requests[rid] = req
        self._log("request", request_id=rid, agent_id=agent_id, action=action, risk=risk, capability=capability)
        return replace(req)

    @_locked
    def approve(self, owner_id: str, request_id: str, ttl: int = 10) -> ApprovalToken:
        if owner_id not in self.owner_ids:
            raise PermissionError("owner approval required")
        req = self._requests.get(request_id)
        if not req:
            raise ValueError("request not found")
        if type(ttl) is not int or ttl <= 0:
            raise ValueError("ttl must be a positive integer")
        self._seq += 1
        tok = ApprovalToken(f"tok-{self._seq}", request_id, req.action, owner_id, self.tick + ttl)
        self._tokens[tok.token_id] = tok
        self._log("owner_approved", token_id=tok.token_id, request_id=request_id, owner_id=owner_id)
        return replace(tok)

    @_locked
    def evaluate(self, request_id: str, token_id: str | None = None) -> dict[str, Any]:
        req = self._requests.get(request_id)
        if not req:
            return {"allowed": False, "reason": "unknown_request"}
        self._log("evaluate", request_id=request_id, token_id=token_id)
        if req.action in HARD_INVARIANTS or req.action.startswith("hard_invariant"):
            self._log("denied", request_id=request_id, reason="hard_invariant")
            return {"allowed": False, "reason": "hard_invariant"}
        agent = self._agents.get(req.agent_id)
        if agent is None:
            return {"allowed": False, "reason": "unknown_agent"}
        # A one-time owner token authorises the request, not a new capability.
        # Check the current capability set before evaluating any risk or
        # consuming the token, including after a capability was revoked.
        if req.capability is not None and req.capability not in agent.capabilities:
            self._log("denied", request_id=request_id, reason="missing_capability",
                      agent_id=req.agent_id, capability=req.capability)
            return {"allowed": False, "reason": "missing_capability"}
        if req.risk == "low":
            self._log("allowed", request_id=request_id, reason="low_risk")
            return {"allowed": True, "reason": "low_risk"}
        if req.risk == "medium":
            self._log("allowed", request_id=request_id, reason="medium_with_capability")
            return {"allowed": True, "reason": "medium_with_capability"}
        # high / critical: owner token required, request-scoped, unexpired, one-time.
        if not token_id or token_id not in self._tokens:
            self._log("denied", request_id=request_id, reason="owner_token_required")
            return {"allowed": False, "reason": "owner_token_required"}
        tok = self._tokens[token_id]
        if tok.used:
            self._log("denied", request_id=request_id, reason="token_replayed")
            return {"allowed": False, "reason": "token_replayed"}
        if tok.request_id != request_id or tok.action != req.action:
            self._log("denied", request_id=request_id, reason="token_scope_mismatch")
            return {"allowed": False, "reason": "token_scope_mismatch"}
        if self.tick >= tok.expires_at:
            self._log("denied", request_id=request_id, reason="token_expired")
            return {"allowed": False, "reason": "token_expired"}
        if tok.owner_id not in self.owner_ids:
            self._log("denied", request_id=request_id, reason="token_not_owner")
            return {"allowed": False, "reason": "token_not_owner"}
        self._tokens[token_id] = replace(tok, used=True)
        self._log("allowed", request_id=request_id, reason="owner_token_consumed", token_id=token_id)
        return {"allowed": True, "reason": "owner_approved_once"}

    @_locked
    def verify_audit(self) -> bool:
        prev = "GENESIS"
        for e in self.audit:
            if e.get("prev") != prev:
                return False
            body = {k: v for k, v in e.items() if k != "hash"}
            raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            if hashlib.sha256(raw).hexdigest() != e.get("hash"):
                return False
            prev = e["hash"]
        return True


__all__ = ["AgentApprovalHook", "AgentIdentity", "ApprovalRequest", "ApprovalToken", "HARD_INVARIANTS", "HIGH_RISK_ACTIONS"]
