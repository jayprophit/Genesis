"""Genesis Ghost: deterministic operational self-model and local audit overlay.

Trace hashes and identity-head membership validate local chronology, not
consciousness, observational truth, external identity authentication or immutable
custody. A caller who replaces both state and its trusted external pin is not
contained by this local hash chain.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
import copy
import hashlib
import re
import time

from .identity import PersistentIdentity, IdentityError, _timestamp, canonical

_DIGEST=re.compile(r"sha256:[0-9a-f]{64}")


class GhostError(ValueError):
    pass


def _canonical(value: Any) -> str:
    try:
        # Use the same bounded typed JSON canonicalization as identity.
        # For already valid JSON the canonical bytes remain unchanged.
        return canonical(value)
    except (IdentityError,TypeError,ValueError,RecursionError,UnicodeError) as exc:
        raise GhostError("finite JSON observation required") from exc


@dataclass(frozen=True)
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
        return {"sequence":self.sequence,"observed_at":self.observed_at,"identity_head":self.identity_head,
                "memory_digest":self.memory_digest,"interoception_digest":self.interoception_digest,
                "world_digest":self.world_digest,"extra_digest":self.extra_digest,"previous_hash":self.previous_hash}

    def to_dict(self):
        return dict(self.body(),trace_hash=self.trace_hash)


class Ghost:
    GENESIS_HASH="0"*64

    def __init__(self,identity: PersistentIdentity,traces: list[GhostTrace] | None=None):
        if not isinstance(identity,PersistentIdentity) or not identity.verify():
            raise GhostError("verified PersistentIdentity required")
        self._identity_id=identity.identity_id
        if traces is not None and (not isinstance(traces,list) or not all(isinstance(t,GhostTrace) for t in traces)):
            raise GhostError("malformed ghost trace list")
        self._traces=copy.deepcopy(traces or [])
        if not self.verify(identity):
            raise GhostError("ghost trace chain invalid")

    @property
    def identity_id(self):
        return self._identity_id

    @property
    def traces(self):
        return tuple(self._traces)

    def _digest(self,value):
        try:
            return "sha256:"+hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()
        except UnicodeError as exc:
            raise GhostError("observation encoding invalid") from exc

    def observe(self,identity: PersistentIdentity,*,memory_state: dict,interoception: dict,world_state: dict,extra: dict|None=None):
        if not isinstance(identity,PersistentIdentity) or not self.verify(identity):
            raise GhostError("identity mismatch or ghost chain invalid")
        if not all(isinstance(x,dict) for x in (memory_state,interoception,world_state)) or (extra is not None and not isinstance(extra,dict)):
            raise GhostError("observation structures must be objects")
        previous=self._traces[-1].trace_hash if self._traces else self.GENESIS_HASH
        ts=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        try:_timestamp(ts)
        except IdentityError as exc:raise GhostError("invalid observation timestamp") from exc
        if ts<identity.current.timestamp or (self._traces and ts<self._traces[-1].observed_at):
            raise GhostError("observation clock regressed")
        body={"sequence":len(self._traces)+1,"observed_at":ts,"identity_head":identity.current.hash,
              "memory_digest":self._digest(memory_state),"interoception_digest":self._digest(interoception),
              "world_digest":self._digest(world_state),"extra_digest":self._digest({} if extra is None else extra),"previous_hash":previous}
        trace=GhostTrace(**body,trace_hash=self._digest(body))
        self._traces.append(trace)
        return trace

    def verify(self,identity: PersistentIdentity|None=None):
        heads=None
        if identity is not None:
            if not isinstance(identity,PersistentIdentity) or identity.identity_id!=self.identity_id or not identity.verify():
                return False
            heads={v.hash:(v.version,v.timestamp) for v in identity.versions}
        previous=self.GENESIS_HASH;last_ts=None;last_version=0
        try:
            for i,t in enumerate(self._traces,1):
                if type(t.sequence) is not int or t.sequence!=i or t.previous_hash!=previous:
                    return False
                ts=_timestamp(t.observed_at)
                if last_ts is not None and ts<last_ts:return False
                if not isinstance(t.identity_head,str) or not re.fullmatch(r"[0-9a-f]{64}",t.identity_head):return False
                if any(not isinstance(v,str) or not _DIGEST.fullmatch(v) for v in
                       (t.memory_digest,t.interoception_digest,t.world_digest,t.extra_digest,t.trace_hash)):
                    return False
                if heads is not None:
                    bound=heads.get(t.identity_head)
                    if not bound or bound[0]<last_version or ts<bound[1]:return False
                    last_version=bound[0]
                if t.trace_hash!=self._digest(t.body()):return False
                previous=t.trace_hash;last_ts=ts
            return True
        except (IdentityError,GhostError,TypeError,ValueError):
            return False

    def export(self):
        if not self.verify():raise GhostError("ghost trace integrity failed")
        return {"schema":"genesis.ghost/1","identity_id":self.identity_id,
                "traces":[t.to_dict() for t in self._traces],
                "head_hash":self._traces[-1].trace_hash if self._traces else self.GENESIS_HASH}

    @classmethod
    def restore(cls,data,identity: PersistentIdentity,*,expected_head: str | None = None):
        """Restore local continuity; supply an independent pin to detect truncation.

        Omitting the pin preserves the local structural verification API. It
        does not protect against a consistent rollback of the entire trace.
        """
        if expected_head is not None and (not isinstance(expected_head,str) or
                                           (expected_head!=cls.GENESIS_HASH and not _DIGEST.fullmatch(expected_head))):
            raise GhostError("invalid independent ghost head")
        if type(data) is not dict or set(data)!={"schema","identity_id","traces","head_hash"} or data["schema"]!="genesis.ghost/1":
            raise GhostError("unsupported ghost schema")
        if not isinstance(identity,PersistentIdentity) or data["identity_id"]!=identity.identity_id:
            raise GhostError("ghost identity mismatch")
        names={f.name for f in fields(GhostTrace)}
        if type(data["traces"]) is not list or any(type(row) is not dict or set(row)!=names for row in data["traces"]):
            raise GhostError("malformed ghost traces")
        ghost=cls(identity,[GhostTrace(**row) for row in data["traces"]])
        expected=ghost._traces[-1].trace_hash if ghost._traces else ghost.GENESIS_HASH
        if data["head_hash"]!=expected:raise GhostError("ghost head mismatch")
        if expected_head is not None and expected_head!=expected:
            raise GhostError("independent ghost head mismatch")
        return ghost


__all__=["Ghost","GhostTrace","GhostError"]
