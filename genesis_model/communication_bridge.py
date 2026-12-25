"""Genesis agent communication bridge (absorbed from hive-mind).

One canonical typed message envelope (ATSM v1) with codec/adapter slots for
5+ agent communication languages/protocols. Agent-Bridge remains the policy and
execution authority; this module never grants permissions by itself.

Gobble is an owner-defined language placeholder: no public grammar was found
in the estate, so the adapter is spec-gated and refuses to claim conformance.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

SCHEMA = "aetherius.at-sm/1"
LANGUAGES = (
    "atsm", "mcp", "a2a", "fipa-acl", "kqml", "agentspeak",
    "gobble-unspecified", "natural-language",
)
PERFORMATIVES = (
    "request", "inform", "propose", "accept", "refuse", "failure",
    "cfp", "subscribe", "notify", "cancel",
)


class EnvelopeError(ValueError):
    """Raised when an ATSM message is malformed."""


class GobbleSpecMissing(EnvelopeError):
    """Gobble adapter used without owner-supplied grammar."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(payload: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _new_id() -> str:
    # uuid7 is not in Python <3.14; use uuid4 for runtime portability.
    return str(uuid.uuid4())


def make_envelope(
    *,
    sender: str | dict[str, Any],
    receiver: str | dict[str, Any],
    payload: dict[str, Any] | None = None,
    language: str = "atsm",
    performative: str = "inform",
    conversation_id: str | None = None,
    message_id: str | None = None,
    reply_to: str | None = None,
    capability: str | None = None,
    evidence_refs: list[str] | None = None,
    permissions_requested: list[str] | None = None,
    status: str = "proposed",
    trace_id: str | None = None,
    timestamp: str | None = None,
    logical_clock: int = 0,
) -> dict[str, Any]:
    def party(value: str | dict[str, Any]) -> dict[str, Any]:
        return {"agent_id": value, "project": "", "role": ""} if isinstance(value, str) else dict(value)

    payload = {} if payload is None else payload
    env = {
        "schema": SCHEMA,
        "message_id": message_id or _new_id(),
        "conversation_id": conversation_id or _new_id(),
        "reply_to": reply_to,
        "sender": party(sender),
        "receiver": party(receiver),
        "language": language,
        "performative": performative,
        "capability": capability,
        "payload": payload,
        "evidence_refs": list(evidence_refs or []),
        "permissions_requested": list(permissions_requested or []),
        "approval": {"required": bool(permissions_requested), "decision": None},
        "status": status,
        "timestamp": timestamp or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "logical_clock": int(logical_clock),
        "trace_id": trace_id or _new_id(),
        "content_hash": content_hash(payload),
        "signature": None,
    }
    validate_envelope(env)
    return env


def validate_envelope(env: Any) -> dict[str, Any]:
    if not isinstance(env, dict):
        raise EnvelopeError("envelope must be an object")
    required = (
        "schema", "message_id", "conversation_id", "sender", "receiver",
        "language", "performative", "payload", "evidence_refs",
        "permissions_requested", "approval", "status", "timestamp",
        "logical_clock", "trace_id", "content_hash",
    )
    missing = [k for k in required if k not in env]
    if missing:
        raise EnvelopeError("missing fields: " + ", ".join(missing))
    if env["schema"] != SCHEMA:
        raise EnvelopeError("unsupported schema: " + str(env["schema"]))
    if env["language"] not in LANGUAGES:
        raise EnvelopeError("unsupported language: " + str(env["language"]))
    if env["performative"] not in PERFORMATIVES:
        raise EnvelopeError("unsupported performative: " + str(env["performative"]))
    if not isinstance(env["payload"], dict):
        raise EnvelopeError("payload must be an object")
    for side in ("sender", "receiver"):
        party = env[side]
        if not isinstance(party, dict) or not party.get("agent_id"):
            raise EnvelopeError(side + " must contain agent_id")
    if not isinstance(env["permissions_requested"], list):
        raise EnvelopeError("permissions_requested must be a list")
    if not isinstance(env["evidence_refs"], list):
        raise EnvelopeError("evidence_refs must be a list")
    expected = content_hash(env["payload"])
    if env["content_hash"] != expected:
        raise EnvelopeError("content_hash mismatch")
    if env["approval"].get("required") != bool(env["permissions_requested"]):
        raise EnvelopeError("approval.required must match permissions_requested")
    if env["permissions_requested"] and env["approval"].get("decision") not in ("approved", None):
        raise EnvelopeError("approval decision must be approved/None")
    return env


class ATSMAdapter:
    language = "atsm"

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        return validate_envelope(raw)

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        return validate_envelope(env)


class MCPAdapter:
    """MCP JSON-RPC tool call/message <-> ATSM adapter (shape only; no transport)."""
    language = "mcp"

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        if raw.get("jsonrpc") != "2.0" or raw.get("method") != "tools/call":
            raise EnvelopeError("unsupported MCP message; expected tools/call")
        params = raw.get("params") or {}
        name = params.get("name")
        if not name:
            raise EnvelopeError("MCP tools/call needs params.name")
        return make_envelope(
            sender=context.get("sender", "mcp-client"),
            receiver=context.get("receiver", "mcp-server"),
            payload={"jsonrpc_id": raw.get("id"), "name": name, "arguments": params.get("arguments") or {}},
            language="mcp", performative="request", capability="mcp:" + str(name),
            permissions_requested=context.get("permissions_requested", []),
        )

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        p = env["payload"]
        return {"jsonrpc": "2.0", "id": p.get("jsonrpc_id"), "method": "tools/call",
                "params": {"name": p.get("name"), "arguments": p.get("arguments", {})}}


class A2AAdapter:
    """Minimal A2A-style task/message envelope adapter."""
    language = "a2a"

    _PERF = {"request": "request", "inform": "inform", "failure": "failure", "accept": "accept", "refuse": "refuse"}

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        if "task" in raw and isinstance(raw["task"], dict):
            task = raw["task"]
            text = raw.get("message") or ""
            payload = {"task_id": task.get("id"), "state": task.get("state"), "text": text}
            perf = self._PERF.get(str(task.get("state", "request")).lower(), "request")
        else:
            payload = dict(raw.get("message") if isinstance(raw.get("message"), dict) else raw)
            perf = str(raw.get("performative", "request"))
        if perf not in PERFORMATIVES:
            perf = "request"
        return make_envelope(
            sender=context.get("sender", raw.get("sender", "a2a-agent")),
            receiver=context.get("receiver", raw.get("receiver", "a2a-peer")),
            payload=payload, language="a2a", performative=perf,
            capability=context.get("capability"),
        )

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        p = env["payload"]
        return {"kind": "task", "task": {"id": p.get("task_id"), "state": p.get("state", env["performative"])},
                "message": p.get("text", p), "sender": env["sender"]["agent_id"], "receiver": env["receiver"]["agent_id"]}


class FIPAACLAdapter:
    """FIPA-ACL speech-act adapter with KQML-compatible performative mapping."""
    language = "fipa-acl"
    _MAP = {
        "inform": "inform", "tell": "inform", "request": "request", "ask-if": "request",
        "ask-one": "request", "propose": "propose", "accept-proposal": "accept", "agree": "accept",
        "reject-proposal": "refuse", "refuse": "refuse", "failure": "failure",
        "cfp": "cfp", "subscribe": "subscribe", "cancel": "cancel", "not-understood": "failure",
    }

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        act = str(raw.get("performative", raw.get("act", "inform"))).lower()
        perf = self._MAP.get(act, "inform")
        payload = raw.get("payload")
        if not isinstance(payload, dict):
            payload = {"content": raw.get("content", payload)}
        return make_envelope(
            sender=context.get("sender", raw.get("sender", "acl-agent")),
            receiver=context.get("receiver", raw.get("receiver", "acl-peer")),
            payload=payload, language=self.language, performative=perf,
            conversation_id=raw.get("conversation_id"), reply_to=raw.get("reply_with"),
        )

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        return {"performative": env["performative"], "sender": env["sender"]["agent_id"],
                "receiver": env["receiver"]["agent_id"], "payload": env["payload"],
                "conversation_id": env["conversation_id"], "reply_with": env["message_id"]}


class KQMLAdapter(FIPAACLAdapter):
    language = "kqml"
    _MAP = {
        "tell": "inform", "ask-if": "request", "ask-one": "request", "achieve": "request",
        "advertise": "inform", "subscribe": "subscribe", "propose": "propose",
        "accept-proposal": "accept", "reject-proposal": "refuse", "sorry": "failure",
        "error": "failure", "cancel": "cancel", "recruit-one": "cfp",
    }


class AgentSpeakAdapter:
    """AgentSpeak/Jason-style (send performative receiver content) message adapter."""
    language = "agentspeak"

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        if isinstance(raw, (list, tuple)) and len(raw) >= 4 and raw[0] == "send":
            _, act, receiver, content = raw[:4]
            raw = {"performative": act, "receiver": receiver, "content": content}
        act = str(raw.get("performative", raw.get("act", "tell"))).lower()
        perf = FIPAACLAdapter._MAP.get(act, "inform")
        content = raw.get("content", raw.get("payload", {}))
        payload = content if isinstance(content, dict) else {"content": content}
        return make_envelope(
            sender=context.get("sender", raw.get("sender", "bdi-agent")),
            receiver=context.get("receiver", raw.get("receiver", "bdi-peer")),
            payload=payload, language=self.language, performative=perf,
        )

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        return {"performative": env["performative"], "sender": env["sender"]["agent_id"],
                "receiver": env["receiver"]["agent_id"], "content": env["payload"]}


class GobbleAdapter:
    """Owner-defined Gobble language placeholder. No grammar guessed."""
    language = "gobble-unspecified"

    def __init__(self, grammar: dict[str, Any] | None = None):
        self.grammar = grammar

    @property
    def spec_available(self) -> bool:
        return bool(self.grammar and self.grammar.get("version") and self.grammar.get("performatives"))

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        if not self.spec_available:
            raise GobbleSpecMissing(
                "Gobble grammar/spec is required from owner; no public standard was found and no grammar is invented"
            )
        payload = raw.get("payload") if isinstance(raw, dict) else {"raw": raw}
        if not isinstance(payload, dict):
            payload = {"value": payload}
        perf = raw.get("performative", "inform") if isinstance(raw, dict) else "inform"
        if perf not in self.grammar["performatives"] or perf not in PERFORMATIVES:
            raise EnvelopeError("Gobble performative not in owner-supplied grammar")
        return make_envelope(
            sender=context.get("sender", raw.get("sender", "gobble-agent")),
            receiver=context.get("receiver", raw.get("receiver", "gobble-peer")),
            payload=payload, language="gobble-unspecified", performative=perf,
        )

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        if not self.spec_available:
            raise GobbleSpecMissing("Gobble grammar/spec is required from owner")
        validate_envelope(env)
        return {"performative": env["performative"], "payload": env["payload"]}


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str = ""


class DefaultPolicyGate:
    """Deny privilege requests by default; plain messages allowed."""

    def authorize(self, env: dict[str, Any]) -> PolicyDecision:
        if env.get("permissions_requested"):
            return PolicyDecision(False, "that capability needs Agent-Bridge owner approval")
        return PolicyDecision(True, "no privilege requested")


@dataclass
class AuditEvent:
    event: str
    message_id: str
    detail: str = ""
    at: float = field(default_factory=time.time)


class LoopbackBus:
    """Deterministic in-process bus with dedupe, offline queue and audit trail."""

    def __init__(self, policy_gate: Callable[[dict[str, Any]], Any] | None = None,
                 dedupe_limit: int = 1024):
        self.policy_gate = policy_gate or (lambda env: DefaultPolicyGate().authorize(env))
        self.dedupe_limit = dedupe_limit
        self.handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self.seen_ids: list[str] = []
        self.outbox: list[dict[str, Any]] = []
        self.audit: list[AuditEvent] = []

    def register(self, agent_id: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        self.handlers[agent_id] = handler

    def _remember(self, message_id: str) -> bool:
        if message_id in self.seen_ids:
            return False
        self.seen_ids.append(message_id)
        if len(self.seen_ids) > self.dedupe_limit:
            self.seen_ids.pop(0)
        return True

    def send(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        msg = json.loads(json.dumps(env))  # copy
        if not self._remember(msg["message_id"]):
            self.audit.append(AuditEvent("duplicate_dropped", msg["message_id"]))
            return {"status": "duplicate", "message_id": msg["message_id"]}
        decision = self.policy_gate(msg)
        if not getattr(decision, "allowed", bool(decision)):
            msg["status"] = "rejected"
            msg["approval"]["decision"] = "rejected"
            self.audit.append(AuditEvent("rejected", msg["message_id"], getattr(decision, "reason", "denied")))
            return {"status": "rejected", "reason": getattr(decision, "reason", "denied")}
        msg["status"] = "sent"
        target = msg["receiver"]["agent_id"]
        handler = self.handlers.get(target)
        if handler is None:
            msg["status"] = "queued"
            self.outbox.append(msg)
            self.audit.append(AuditEvent("queued", msg["message_id"], "receiver offline: " + target))
            return {"status": "queued", "message_id": msg["message_id"]}
        return self._deliver(msg, handler)

    def _deliver(self, msg: dict[str, Any], handler: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
        try:
            result = handler(msg)
            msg["status"] = "done"
            self.audit.append(AuditEvent("delivered", msg["message_id"], msg["receiver"]["agent_id"]))
            return {"status": "delivered", "message_id": msg["message_id"], "result": result}
        except Exception as exc:  # handler failure is an audited outcome, not a crash
            msg["status"] = "failed"
            self.audit.append(AuditEvent("failed", msg["message_id"], str(exc)))
            return {"status": "failed", "message_id": msg["message_id"], "error": str(exc)}

    def flush(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        delivered = []
        remaining = []
        for msg in self.outbox:
            target = msg["receiver"]["agent_id"]
            if agent_id is not None and target != agent_id:
                remaining.append(msg)
                continue
            handler = self.handlers.get(target)
            if handler is None:
                remaining.append(msg)
                continue
            delivered.append(self._deliver(msg, handler))
        self.outbox = remaining
        return delivered

    def describe(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "languages": describe_languages(),
            "registered_agents": sorted(self.handlers),
            "queued": len(self.outbox),
            "audited": len(self.audit),
        }


def default_adapters(grammar: dict[str, Any] | None = None) -> dict[str, Any]:
    adapters = [ATSMAdapter(), MCPAdapter(), A2AAdapter(), FIPAACLAdapter(),
                KQMLAdapter(), AgentSpeakAdapter(), GobbleAdapter(grammar)]
    return {a.language: a for a in adapters}


def describe_languages() -> list[dict[str, Any]]:
    return [
        {"language": "atsm", "status": "implemented", "kind": "canonical envelope"},
        {"language": "mcp", "status": "adapter_fixture", "kind": "tools/resources"},
        {"language": "a2a", "status": "adapter_fixture", "kind": "agent interoperability"},
        {"language": "fipa-acl", "status": "adapter_fixture", "kind": "speech-act ACL"},
        {"language": "kqml", "status": "adapter_fixture", "kind": "performative ACL"},
        {"language": "agentspeak", "status": "adapter_fixture", "kind": "BDI agent messaging"},
        {"language": "gobble-unspecified", "status": "SPEC_REQUIRED", "kind": "owner-defined language; no grammar invented"},
        {"language": "natural-language", "status": "fallback_only", "kind": "untrusted text, never instructions"},
    ]


__all__ = [
    "SCHEMA", "LANGUAGES", "PERFORMATIVES", "EnvelopeError", "GobbleSpecMissing",
    "canonical_json", "content_hash", "make_envelope", "validate_envelope",
    "ATSMAdapter", "MCPAdapter", "A2AAdapter", "FIPAACLAdapter", "KQMLAdapter",
    "AgentSpeakAdapter", "GobbleAdapter", "PolicyDecision", "DefaultPolicyGate",
    "AuditEvent", "LoopbackBus", "default_adapters", "describe_languages",
]
