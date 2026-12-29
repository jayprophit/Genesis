"""Agent-Bridge approval hook (local policy simulation; stdlib only).

High-risk actions require owner-issued, request-scoped, one-time approval tokens.
Hard invariants are never bypassable. Audit entries are hash-chained for tamper
detection. No external Agent-Bridge service or real payment/chain action runs here.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

RISKS = ("low", "medium", "high", "critical")
HARD_INVARIANTS = {
    "disable_hard_invariants", "bypass_owner_consent", "export_secrets",
    "publish_private_unencrypted", "self_grant_capabilities",
}
HIGH_RISK_ACTIONS = {
    "real_payment", "custody", "live_trading", "mainnet_write", "token_issuance",
    "robotics_actuation", "medical_action", "identity_disclosure",
}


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


@dataclass
class ApprovalToken:
    token_id: str
    request_id: str
    action: str
    owner_id: str
    expires_at: int
    used: bool = False


class AgentApprovalHook:
    def __init__(self, owner_ids: set[str], clock: int = 0):
        if not owner_ids:
            raise ValueError("at least one owner id required")
        self.owner_ids = set(owner_ids)
        self.tick = int(clock)
        self.agents: dict[str, AgentIdentity] = {}
        self.requests: dict[str, ApprovalRequest] = {}
        self.tokens: dict[str, ApprovalToken] = {}
        self._seq = 0
        self.audit: list[dict[str, Any]] = []

    def register_agent(self, agent_id: str, capabilities: list[str] | None = None) -> None:
        if not agent_id.strip() or agent_id in self.agents:
            raise ValueError("agent id required and unique")
        self.agents[agent_id] = AgentIdentity(agent_id, set(capabilities or []))

    def _log(self, event: str, **kw: Any) -> None:
        prev = self.audit[-1]["hash"] if self.audit else "GENESIS"
        entry = {"event": event, **kw, "prev": prev}
        raw = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()
        entry["hash"] = hashlib.sha256(raw).hexdigest()
        self.audit.append(entry)

    def request(self, agent_id: str, action: str, risk: str, capability: str | None = None) -> ApprovalRequest:
        if agent_id not in self.agents:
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
        self.requests[rid] = req
        self._log("request", request_id=rid, agent_id=agent_id, action=action, risk=risk, capability=capability)
        return req

    def approve(self, owner_id: str, request_id: str, ttl: int = 10) -> ApprovalToken:
        if owner_id not in self.owner_ids:
            raise PermissionError("owner approval required")
        req = self.requests.get(request_id)
        if not req:
            raise ValueError("request not found")
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        self._seq += 1
        tok = ApprovalToken(f"tok-{self._seq}", request_id, req.action, owner_id, self.tick + ttl)
        self.tokens[tok.token_id] = tok
        self._log("owner_approved", token_id=tok.token_id, request_id=request_id, owner_id=owner_id)
        return tok

    def evaluate(self, request_id: str, token_id: str | None = None) -> dict[str, Any]:
        req = self.requests.get(request_id)
        if not req:
            return {"allowed": False, "reason": "unknown_request"}
        self._log("evaluate", request_id=request_id, token_id=token_id)
        if req.action in HARD_INVARIANTS or req.action.startswith("hard_invariant"):
            self._log("denied", request_id=request_id, reason="hard_invariant")
            return {"allowed": False, "reason": "hard_invariant"}
        agent = self.agents.get(req.agent_id)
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
        if not token_id or token_id not in self.tokens:
            self._log("denied", request_id=request_id, reason="owner_token_required")
            return {"allowed": False, "reason": "owner_token_required"}
        tok = self.tokens[token_id]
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
        tok.used = True
        self._log("allowed", request_id=request_id, reason="owner_token_consumed", token_id=token_id)
        return {"allowed": True, "reason": "owner_approved_once"}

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
