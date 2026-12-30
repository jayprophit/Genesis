"""Genesis agent communication bridge (absorbed from hive-mind).

One canonical typed message envelope (ATSM v1) with codec/adapter slots for
5+ agent communication languages/protocols. Agent-Bridge remains the policy and
execution authority; this module never grants permissions by itself.

Gobble is an owner-defined language placeholder: no public grammar was found
in the estate, so the adapter is spec-gated and refuses to claim conformance.
"""
from __future__ import annotations

import hashlib
import copy
from datetime import datetime
import re
from collections import OrderedDict
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable
from .identity import canonical, IdentityError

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
    try:
        return canonical(value)
    except IdentityError as exc:
        raise EnvelopeError("finite typed bounded JSON required") from exc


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
        if isinstance(value, str):
            return {"agent_id": value, "project": "", "role": ""}
        if not isinstance(value, dict):
            raise EnvelopeError("party must be a string or object")
        return copy.deepcopy(value)

    payload = {} if payload is None else payload
    # Validate before copying, without normalizing invalid falsey values.
    if not isinstance(payload, dict):
        raise EnvelopeError("payload must be an object")
    canonical_json(payload)
    evidence_refs = [] if evidence_refs is None else evidence_refs
    permissions_requested = [] if permissions_requested is None else permissions_requested
    if not isinstance(evidence_refs, list) or not isinstance(permissions_requested, list):
        raise EnvelopeError("reference and permission collections must be lists")
    env = {
        "schema": SCHEMA,
        "message_id": _new_id() if message_id is None else message_id,
        "conversation_id": _new_id() if conversation_id is None else conversation_id,
        "reply_to": reply_to,
        "sender": party(sender),
        "receiver": party(receiver),
        "language": language,
        "performative": performative,
        "capability": capability,
        "payload": copy.deepcopy(payload),
        "evidence_refs": list(evidence_refs),
        "permissions_requested": list(permissions_requested),
        "approval": {"required": bool(permissions_requested), "decision": None},
        "status": status,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if timestamp is None else timestamp,
        "logical_clock": logical_clock,
        "trace_id": _new_id() if trace_id is None else trace_id,
        "content_hash": content_hash(payload),
        "signature": None,
    }
    validate_envelope(env)
    return env


def _identifier(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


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
    canonical_json(env)
    for key in ("message_id", "conversation_id", "trace_id"):
        if not _identifier(env[key]):
            raise EnvelopeError(key + " must be a nonempty identifier")
    for key in ("reply_to", "capability"):
        if env.get(key) is not None and not _identifier(env[key]):
            raise EnvelopeError(key + " must be a nonempty identifier or null")
    if type(env["logical_clock"]) is not int or env["logical_clock"] < 0:
        raise EnvelopeError("logical_clock must be a nonnegative integer")
    timestamp = env["timestamp"]
    if not isinstance(timestamp, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", timestamp):
        raise EnvelopeError("timestamp must be a canonical UTC instant")
    try:
        datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise EnvelopeError("invalid UTC instant") from exc
    if env["status"] not in ("proposed", "sent", "queued", "done", "failed", "rejected"):
        raise EnvelopeError("unknown message status")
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
        if not isinstance(party, dict) or not _identifier(party.get("agent_id")):
            raise EnvelopeError(side + " must contain agent_id")
    for key in ("permissions_requested", "evidence_refs"):
        if not isinstance(env[key], list) or not all(_identifier(v) for v in env[key]):
            raise EnvelopeError(key + " must be a list of nonempty strings")
    expected = content_hash(env["payload"])
    if env["content_hash"] != expected:
        raise EnvelopeError("content_hash mismatch")
    approval = env["approval"]
    if not isinstance(approval, dict) or type(approval.get("required")) is not bool:
        raise EnvelopeError("approval must contain an explicit boolean required flag")
    if approval["required"] != bool(env["permissions_requested"]):
        raise EnvelopeError("approval.required must match permissions_requested")
    if approval.get("decision") not in ("approved", "rejected", None):
        raise EnvelopeError("unknown approval decision")
    if approval.get("decision") == "rejected" and env["status"] != "rejected":
        raise EnvelopeError("rejected decision requires rejected status")
    return env


class ATSMAdapter:
    language = "atsm"

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        return validate_envelope(raw)

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        return validate_envelope(env)


class MCPAdapter:
    """Bounded MCP JSON-RPC tools/call shape translation, never execution.

    Unsupported extensions and authority-bearing envelope metadata cannot
    silently disappear into a bare tool call.
    """
    language = "mcp"

    @staticmethod
    def _request_fields(request_id, name, arguments):
        if (type(request_id) not in (str, int)
                or (type(request_id) is str and not _identifier(request_id))
                or not _identifier(name) or type(arguments) is not dict):
            raise EnvelopeError("MCP call requires string/integer id, tool name and object arguments")
        canonical_json({"id": request_id, "name": name, "arguments": arguments})

    def to_at_sm(self, raw: dict[str, Any], **context: Any) -> dict[str, Any]:
        if (type(raw) is not dict or set(raw) != {"jsonrpc", "id", "method", "params"}
                or raw["jsonrpc"] != "2.0" or raw["method"] != "tools/call"):
            raise EnvelopeError("unsupported MCP request shape; expected tools/call")
        canonical_json(raw)
        params = raw["params"]
        if type(params) is not dict or not {"name"} <= set(params) <= {"name", "arguments"}:
            raise EnvelopeError("unsupported MCP call params")
        name, arguments = params["name"], params.get("arguments", {})
        self._request_fields(raw["id"], name, arguments)
        return make_envelope(
            sender=context.get("sender", "mcp-client"),
            receiver=context.get("receiver", "mcp-server"),
            payload={"jsonrpc_id": raw["id"], "name": name, "arguments": arguments},
            language="mcp", performative="request", capability="mcp:" + name,
            permissions_requested=context.get("permissions_requested", []),
        )

    def from_at_sm(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        p = env["payload"]
        if (env["language"] != "mcp" or env["performative"] != "request"
                or env["status"] != "proposed" or env["permissions_requested"]
                or env["approval"].get("decision") is not None
                or set(p) != {"jsonrpc_id", "name", "arguments"}):
            raise EnvelopeError("MCP conversion requires a proposed unprivileged MCP request")
        self._request_fields(p["jsonrpc_id"], p["name"], p["arguments"])
        if env.get("capability") != "mcp:" + p["name"]:
            raise EnvelopeError("MCP capability does not match requested tool")
        return {"jsonrpc": "2.0", "id": p["jsonrpc_id"], "method": "tools/call",
                "params": {"name": p["name"], "arguments": copy.deepcopy(p["arguments"])}}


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
    """Trusted-local, single-thread bus fixture; no authenticated transport."""

    def __init__(self, policy_gate: Callable[[dict[str, Any]], Any] | None = None,
                 dedupe_limit: int = 1024, queue_limit: int = 1024):
        if type(dedupe_limit) is not int or dedupe_limit <= 0:
            raise ValueError("dedupe_limit must be a positive integer")
        if type(queue_limit) is not int or queue_limit <= 0:
            raise ValueError("queue_limit must be a positive integer")
        self.policy_gate = policy_gate if policy_gate is not None else DefaultPolicyGate().authorize
        self.dedupe_limit = dedupe_limit
        self.queue_limit = queue_limit
        self.handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._completed = OrderedDict()
        self._pending: dict[str, str] = {}
        self._outbox: list[dict[str, Any]] = []
        self._queued_count = 0
        self.audit: list[AuditEvent] = []

    @property
    def outbox(self):
        return copy.deepcopy(self._outbox)

    @property
    def seen_ids(self):
        return list(self._completed) + list(self._pending)

    def register(self, agent_id: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        if not _identifier(agent_id) or not callable(handler):
            raise ValueError("valid agent identifier and handler required")
        self.handlers[agent_id] = handler

    def _authorize(self, msg):
        try:
            decision = self.policy_gate(copy.deepcopy(msg))
        except Exception:
            return PolicyDecision(False, "policy gate failure")
        if type(decision) is bool:
            return PolicyDecision(decision, "explicit local decision")
        if isinstance(decision, PolicyDecision) and type(decision.allowed) is bool:
            return PolicyDecision(decision.allowed, decision.reason if isinstance(decision.reason, str) else "")
        return PolicyDecision(False, "policy gate returned no explicit boolean decision")

    def _finish(self, message_id):
        digest = self._pending.pop(message_id)
        self._completed[message_id] = digest
        while len(self._completed) > self.dedupe_limit:
            self._completed.popitem(last=False)

    def _reject(self, msg, reason):
        self.audit.append(AuditEvent("rejected", msg["message_id"], reason))
        self._finish(msg["message_id"])
        return {"status": "rejected", "message_id": msg["message_id"], "reason": reason}

    def send(self, env: dict[str, Any]) -> dict[str, Any]:
        validate_envelope(env)
        if env["status"] != "proposed":
            raise EnvelopeError("only proposed envelopes may be submitted")
        msg = copy.deepcopy(env)
        message_id = msg["message_id"]
        digest = content_hash(msg)
        known = self._pending.get(message_id, self._completed.get(message_id))
        if known is not None:
            status = "duplicate" if known == digest else "id_conflict"
            self.audit.append(AuditEvent("duplicate_dropped" if status == "duplicate" else status, message_id))
            return {"status": status, "message_id": message_id}
        self._pending[message_id] = digest
        decision = self._authorize(msg)
        if not decision.allowed:
            return self._reject(msg, decision.reason)
        target = msg["receiver"]["agent_id"]
        handler = self.handlers.get(target)
        if handler is None:
            if self._queued_count >= self.queue_limit:
                return self._reject(msg, "offline queue capacity reached")
            msg["status"] = "queued"
            self._outbox.append(msg)
            self._queued_count += 1
            self.audit.append(AuditEvent("queued", message_id, "receiver offline: " + target))
            return {"status": "queued", "message_id": message_id}
        return self._deliver(msg, handler)

    def _deliver(self, msg: dict[str, Any], handler: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
        message_id = msg["message_id"]
        try:
            delivered = copy.deepcopy(msg)
            delivered["status"] = "sent"
            result = handler(delivered)
            self.audit.append(AuditEvent("delivered", message_id, msg["receiver"]["agent_id"]))
            response = {"status": "delivered", "message_id": message_id, "result": result}
        except Exception as exc:
            self.audit.append(AuditEvent("failed", message_id, str(exc)))
            response = {"status": "failed", "message_id": message_id, "error": str(exc)}
        self._finish(message_id)
        return response

    def flush(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        delivered = []
        remaining = []
        # Detach the current queue so a reentrant handler can enqueue new
        # messages without losing them or delivering a pending message twice.
        batch, self._outbox = self._outbox, []
        for msg in batch:
            target = msg["receiver"]["agent_id"]
            handler = self.handlers.get(target)
            if (agent_id is not None and target != agent_id) or handler is None:
                remaining.append(msg)
                continue
            self._queued_count -= 1
            decision = self._authorize(msg)
            if not decision.allowed:
                delivered.append(self._reject(msg, decision.reason))
                continue
            delivered.append(self._deliver(msg, handler))
        self._outbox = remaining + self._outbox
        return delivered

    def describe(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "languages": describe_languages(),
            "registered_agents": sorted(self.handlers),
            "queued": self._queued_count,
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
