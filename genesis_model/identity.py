"""Persistent local Genesis identity: chronological state history and integrity.

Caller-owned JSON and synthetic fixtures only. A hash chain detects inconsistent
history; an independently supplied expected head is required for migration.
This is not authenticated human ownership, consciousness, legal identity or a
defence against an attacker who controls both the history and its external pin.
"""
from __future__ import annotations

import copy
from datetime import datetime
import hashlib
import json
import math
import re
import time
import uuid
from dataclasses import dataclass, fields
from typing import Any

GENESIS = "0" * 64
_HASH = re.compile(r"[0-9a-f]{64}")
_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_RESERVED = {"identity_id", "owner", "created"}


class IdentityError(ValueError):
    pass


def _text(value, name):
    if not isinstance(value,str) or not value.strip() or value!=value.strip() or len(value)>4096:
        raise IdentityError(f"{name} must be a bounded nonempty string")
    return value


def _timestamp(value):
    if not isinstance(value,str) or not _UTC.fullmatch(value):
        raise IdentityError("canonical UTC timestamp required")
    try:
        datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise IdentityError("invalid UTC timestamp") from exc
    return value


def _now(timestamp):
    return _timestamp(time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()) if timestamp is None else timestamp)


def _json_value(value, depth=0):
    if depth>64:
        raise IdentityError("state nesting exceeds limit")
    if value is None or type(value) in (str,bool,int):
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) is list:
        for child in value:_json_value(child,depth+1)
        return
    if type(value) is dict and all(type(k) is str for k in value):
        for child in value.values():_json_value(child,depth+1)
        return
    raise IdentityError("identity state requires finite typed JSON")


def canonical(value: Any) -> str:
    _json_value(value)
    try:
        result=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
        if len(result.encode("utf-8"))>4*1024*1024:
            raise IdentityError("identity state exceeds bounded JSON size")
        return result
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise IdentityError("invalid canonical identity JSON") from exc


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _protected(state):
    value=state.get("protected_fields",[])
    if not isinstance(value,list) or not all(isinstance(k,str) and k and k==k.strip() for k in value) or len(set(value))!=len(value):
        raise IdentityError("protected fields must be unique strings")
    return set(value)


def _state(value):
    if type(value) is not dict or set(value)&_RESERVED:
        raise IdentityError("identity state must be an object without reserved identity fields")
    canonical(value)
    _protected(value)
    return copy.deepcopy(value)


@dataclass(frozen=True)
class IdentityVersion:
    version: int
    timestamp: str
    state: dict[str, Any]
    reason: str
    prev_hash: str
    hash: str

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self.__dict__)


class PersistentIdentity:
    """Immutable external snapshots, internally hash-chained local history."""

    def __init__(self, identity_id: str, owner: str, versions: list[IdentityVersion] | None = None):
        self._identity_id=_text(identity_id,"identity id")
        self._owner=_text(owner,"owner")
        if versions is not None and (not isinstance(versions,list) or not all(isinstance(v,IdentityVersion) for v in versions)):
            raise IdentityError("malformed identity versions")
        self._versions=copy.deepcopy(versions or [])

    @property
    def identity_id(self):
        return self._identity_id

    @property
    def owner(self):
        return self._owner

    @property
    def versions(self):
        return tuple(copy.deepcopy(self._versions))

    @classmethod
    def create(cls, owner: str, initial_state: dict[str, Any], timestamp: str | None = None,
               identity_id: str | None = None) -> "PersistentIdentity":
        ident="gen-"+str(uuid.uuid4()) if identity_id is None else identity_id
        inst=cls(ident,owner)
        inst._append(initial_state,"created",_now(timestamp))
        return inst

    @property
    def current(self) -> IdentityVersion:
        if not self._versions:
            raise IdentityError("identity has no versions")
        return copy.deepcopy(self._versions[-1])

    def _body(self,version,timestamp,state,reason,prev):
        return canonical({"identity_id":self.identity_id,"owner":self.owner,"version":version,
                          "timestamp":timestamp,"state":state,"reason":reason,"prev_hash":prev})

    def _append(self,new_state,reason,ts):
        new_state=_state(new_state)
        _text(reason,"reason")
        _timestamp(ts)
        if self._versions and ts<self._versions[-1].timestamp:
            raise IdentityError("identity timestamp regressed")
        prev=self._versions[-1].hash if self._versions else GENESIS
        version=len(self._versions)+1
        body=self._body(version,ts,new_state,reason,prev)
        rec=IdentityVersion(version,ts,new_state,reason,prev,sha256_hex(body.encode("utf-8")))
        self._versions.append(rec)
        return copy.deepcopy(rec)

    def update(self, changes: dict[str, Any], reason: str, timestamp: str | None = None,
               approved: bool = False) -> IdentityVersion:
        if not self.verify():
            raise IdentityError("existing identity integrity check failed")
        if type(approved) is not bool:
            raise IdentityError("approval flag must be explicit boolean")
        if type(changes) is not dict or not changes or set(changes)&_RESERVED:
            raise IdentityError("changes must be nonempty and exclude protected identity fields")
        canonical(changes)
        protected=_protected(self._versions[-1].state)|{"protected_fields"}
        if not approved and protected.intersection(changes):
            raise IdentityError("protected state change requires approval")
        new_state=copy.deepcopy(self._versions[-1].state)
        for k,v in changes.items():
            if v is None:new_state.pop(k,None)
            else:new_state[k]=copy.deepcopy(v)
        # Approval is a trusted caller flag in this local primitive, not proof
        # of authenticated owner authority.
        return self._append(new_state,reason,_now(timestamp))

    def verify(self) -> bool:
        prev=GENESIS
        last_ts=None
        try:
            for i,rec in enumerate(self._versions,1):
                if type(rec.version) is not int or rec.version!=i or rec.prev_hash!=prev:
                    return False
                ts=_timestamp(rec.timestamp)
                if last_ts is not None and ts<last_ts:return False
                _state(rec.state);_text(rec.reason,"reason")
                if not isinstance(rec.hash,str) or not _HASH.fullmatch(rec.hash):return False
                if sha256_hex(self._body(i,ts,rec.state,rec.reason,prev).encode("utf-8"))!=rec.hash:return False
                prev=rec.hash;last_ts=ts
            return bool(self._versions)
        except (IdentityError,TypeError,ValueError,OverflowError,RecursionError):
            return False

    def export(self) -> dict[str, Any]:
        if not self.verify():raise IdentityError("identity integrity check failed")
        return {"schema":"genesis.identity/1","identity_id":self.identity_id,
                "owner":self.owner,"versions":[v.to_dict() for v in self._versions]}

    @classmethod
    def load(cls,data: dict[str, Any]) -> "PersistentIdentity":
        if (type(data) is not dict or set(data)!={"schema","identity_id","owner","versions"}
                or data["schema"]!="genesis.identity/1" or type(data["versions"]) is not list or not data["versions"]):
            raise IdentityError("unsupported or malformed identity schema")
        names={f.name for f in fields(IdentityVersion)}
        if any(type(row) is not dict or set(row)!=names for row in data["versions"]):
            raise IdentityError("identity version shape invalid")
        inst=cls(data["identity_id"],data["owner"],[IdentityVersion(**copy.deepcopy(row)) for row in data["versions"]])
        if not inst.verify():raise IdentityError("identity integrity check failed")
        return inst

    def migration_bundle(self):
        return {"identity":self.export(),"head_hash":self.current.hash,"migration_id":str(uuid.uuid4())}

    @classmethod
    def restore_from_migration(cls,bundle,expected_head=None):
        if not isinstance(expected_head,str) or not _HASH.fullmatch(expected_head):
            raise IdentityError("independently supplied expected identity head required")
        if type(bundle) is not dict or set(bundle)!={"identity","head_hash","migration_id"}:
            raise IdentityError("malformed migration bundle")
        _text(bundle["migration_id"],"migration id")
        ident=cls.load(bundle["identity"])
        if ident.current.hash!=bundle.get("head_hash") or ident.current.hash!=expected_head:
            raise IdentityError("migration head mismatch")
        return ident

    def compare_history(self,other):
        """Compare verified local branch histories; never silently merge."""
        if not isinstance(other,PersistentIdentity) or not self.verify() or not other.verify():
            raise IdentityError("verified identity histories required")
        if (self.identity_id,self.owner)!=(other.identity_id,other.owner):
            return "different_identity"
        a=[v.hash for v in self._versions];b=[v.hash for v in other._versions]
        if a==b:return "same"
        if a==b[:len(a)]:return "ancestor"
        if b==a[:len(b)]:return "descendant"
        return "diverged"

    def check_personality_regression(self,baseline_state,max_trait_drift=0.25):
        """Report missing protected fields, typed changes and finite numeric drift."""
        baseline=_state(baseline_state)
        if type(max_trait_drift) not in (int,float) or max_trait_drift<0 or max_trait_drift>1 or not math.isfinite(max_trait_drift):
            raise IdentityError("finite bounded trait drift limit required")
        if not self.verify():raise IdentityError("identity integrity check failed")
        current=self._versions[-1].state
        protected=_protected(baseline);violations=[]
        for key,old in baseline.items():
            if key=="protected_fields":continue
            if key not in current:
                if key in protected or type(old) in (int,float):violations.append(f"{key}: missing trait or protected value")
                continue
            new=current[key]
            if key in protected:
                if canonical(old)!=canonical(new):violations.append(f"{key}: protected value changed")
            elif type(old) in (int,float):
                if type(new) not in (int,float):
                    violations.append(f"{key}: trait type changed")
                elif abs(new-old)>max_trait_drift+1e-12:
                    violations.append(f"{key}: drift exceeds limit")
        return violations


__all__=["PersistentIdentity","IdentityVersion","IdentityError","GENESIS"]
