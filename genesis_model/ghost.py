"""Genesis Ghost: a deterministic operational self-model and audit overlay.

The Ghost records what the persistent organism currently is, what it senses and
which identity/memory state it observed. It is an engineering self-model with a
hash-chained trace, not a claim of consciousness, sentience or legal identity.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import hashlib
import json
import time

from .identity import PersistentIdentity


class GhostError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


@dataclass
class GhostTrace:
    sequence: int
    observed_at: str
    identity_head: str
    memory_digest: str
    interoception_digest: str
    world_digest: str
    extra_digest: str
    previous_hash: str
    trace_hash: str

    def body(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence, "observed_at": self.observed_at,
            "identity_head": self.identity_head, "memory_digest": self.memory_digest,
            "interoception_digest": self.interoception_digest,
            "world_digest": self.world_digest, "extra_digest": self.extra_digest,
            "previous_hash": self.previous_hash,
        }

    def to_dict(self) -> dict[str, Any]:
        out = self.body()
        out["trace_hash"] = self.trace_hash
        return out


class Ghost:
    GENESIS_HASH = "0" * 64

    def __init__(self, identity: PersistentIdentity, traces: list[GhostTrace] | None = None):
        if not isinstance(identity, PersistentIdentity):
            raise GhostError("PersistentIdentity required")
        if not identity.verify():
            raise GhostError("identity integrity failed")
        self.identity_id = identity.identity_id
        self.traces: list[GhostTrace] = list(traces or [])
        if self.traces and not self.verify(identity):
            raise GhostError("ghost trace chain invalid")

    def _digest(self, value: Any) -> str:
        return "sha256:" + hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()

    def observe(self, identity: PersistentIdentity, *, memory_state: dict[str, Any],
                interoception: dict[str, Any], world_state: dict[str, Any],
                extra: dict[str, Any] | None = None) -> GhostTrace:
        if identity.identity_id != self.identity_id or not identity.verify():
            raise GhostError("identity mismatch or invalid")
        previous = self.traces[-1].trace_hash if self.traces else self.GENESIS_HASH
        seq = len(self.traces) + 1
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        body = {
            "sequence": seq, "observed_at": ts,
            "identity_head": identity.current.hash,
            "memory_digest": self._digest(memory_state),
            "interoception_digest": self._digest(interoception),
            "world_digest": self._digest(world_state),
            "extra_digest": self._digest(extra or {}),
            "previous_hash": previous,
        }
        trace = GhostTrace(sequence=seq, observed_at=ts, identity_head=identity.current.hash,
                           memory_digest=body["memory_digest"],
                           interoception_digest=body["interoception_digest"],
                           world_digest=body["world_digest"],
                           extra_digest=body["extra_digest"], previous_hash=previous,
                           trace_hash="sha256:" + hashlib.sha256(_canonical(body).encode()).hexdigest())
        self.traces.append(trace)
        return trace

    def verify(self, identity: PersistentIdentity | None = None) -> bool:
        if identity is not None:
            if identity.identity_id != self.identity_id or not identity.verify():
                return False
        previous = self.GENESIS_HASH
        for i, trace in enumerate(self.traces, 1):
            if trace.sequence != i or trace.previous_hash != previous:
                return False
            expected = "sha256:" + hashlib.sha256(_canonical(trace.body()).encode()).hexdigest()
            if trace.trace_hash != expected:
                return False
            previous = trace.trace_hash
        return True

    def export(self) -> dict[str, Any]:
        return {"schema": "genesis.ghost/1", "identity_id": self.identity_id,
                "traces": [t.to_dict() for t in self.traces],
                "head_hash": self.traces[-1].trace_hash if self.traces else self.GENESIS_HASH}

    @classmethod
    def restore(cls, data: dict[str, Any], identity: PersistentIdentity) -> "Ghost":
        if not isinstance(data, dict) or data.get("schema") != "genesis.ghost/1":
            raise GhostError("unsupported ghost schema")
        if data.get("identity_id") != identity.identity_id:
            raise GhostError("ghost identity mismatch")
        traces = [GhostTrace(**row) for row in data.get("traces", [])]
        ghost = cls(identity, traces)
        expected_head = ghost.traces[-1].trace_hash if ghost.traces else ghost.GENESIS_HASH
        if data.get("head_hash") != expected_head:
            raise GhostError("ghost head mismatch")
        return ghost


__all__ = ["Ghost", "GhostTrace", "GhostError"]
