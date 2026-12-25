"""Persistent Genesis identity: versioned state, integrity, migration, regression checks.

Stdlib-only, no private keys or personal data required. Storage is caller-owned
JSON; tests use synthetic states. This is a durable identity/state mechanism,
not a claim of consciousness or legal identity.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any

GENESIS = "0" * 64


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class IdentityVersion:
    version: int
    timestamp: str
    state: dict[str, Any]
    reason: str
    prev_hash: str
    hash: str

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class IdentityError(ValueError):
    pass


class PersistentIdentity:
    """Append-only identity history with migration bundles and tamper detection."""

    def __init__(self, identity_id: str, owner: str, versions: list[IdentityVersion] | None = None):
        self.identity_id = identity_id
        self.owner = owner
        self.versions: list[IdentityVersion] = versions or []

    @classmethod
    def create(cls, owner: str, initial_state: dict[str, Any], timestamp: str | None = None,
               identity_id: str | None = None) -> "PersistentIdentity":
        if not owner.strip():
            raise IdentityError("owner required")
        ident = identity_id or "gen-" + str(uuid.uuid4())
        ts = timestamp or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        inst = cls(ident, owner)
        inst._append({}, initial_state, "created", ts)
        return inst

    @property
    def current(self) -> IdentityVersion:
        if not self.versions:
            raise IdentityError("identity has no versions")
        return self.versions[-1]

    def _append(self, state: dict[str, Any], new_state: dict[str, Any], reason: str, ts: str) -> IdentityVersion:
        prev = self.versions[-1].hash if self.versions else GENESIS
        version = len(self.versions) + 1
        body = canonical({"identity_id": self.identity_id, "owner": self.owner,
                          "version": version, "timestamp": ts, "state": new_state,
                          "reason": reason, "prev_hash": prev})
        rec = IdentityVersion(version, ts, new_state, reason, prev, sha256_hex(body.encode()))
        self.versions.append(rec)
        return rec

    def update(self, changes: dict[str, Any], reason: str, timestamp: str | None = None,
               approved: bool = False) -> IdentityVersion:
        if not isinstance(changes, dict) or not changes:
            raise IdentityError("changes must be a non-empty object")
        if any(k in changes for k in ("identity_id", "owner", "created")):
            raise IdentityError("protected identity fields cannot be mutated")
        protected = set(self.current.state.get("protected_fields", []))
        if not approved and protected.intersection(changes):
            raise IdentityError("protected state change requires approval")
        new_state = dict(self.current.state)
        for k, v in changes.items():
            if v is None:
                new_state.pop(k, None)
            else:
                new_state[k] = v
        ts = timestamp or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return self._append(self.current.state, new_state, reason, ts)

    def verify(self) -> bool:
        prev = GENESIS
        for i, rec in enumerate(self.versions, 1):
            if rec.version != i or rec.prev_hash != prev:
                return False
            body = canonical({"identity_id": self.identity_id, "owner": self.owner,
                              "version": rec.version, "timestamp": rec.timestamp,
                              "state": rec.state, "reason": rec.reason, "prev_hash": rec.prev_hash})
            if sha256_hex(body.encode()) != rec.hash:
                return False
            prev = rec.hash
        return bool(self.versions)

    def export(self) -> dict[str, Any]:
        return {"schema": "genesis.identity/1", "identity_id": self.identity_id,
                "owner": self.owner, "versions": [v.to_dict() for v in self.versions]}

    @classmethod
    def load(cls, data: dict[str, Any]) -> "PersistentIdentity":
        if data.get("schema") != "genesis.identity/1":
            raise IdentityError("unsupported identity schema")
        inst = cls(data["identity_id"], data["owner"],
                   [IdentityVersion(**row) for row in data.get("versions", [])])
        if not inst.verify():
            raise IdentityError("identity integrity check failed")
        return inst

    def migration_bundle(self) -> dict[str, Any]:
        return {"identity": self.export(), "head_hash": self.current.hash,
                "migration_id": str(uuid.uuid4())}

    @classmethod
    def restore_from_migration(cls, bundle: dict[str, Any], expected_head: str | None = None) -> "PersistentIdentity":
        ident = cls.load(bundle["identity"])
        if ident.current.hash != bundle.get("head_hash"):
            raise IdentityError("migration bundle head mismatch")
        if expected_head is not None and ident.current.hash != expected_head:
            raise IdentityError("unexpected identity head")
        return ident

    def check_personality_regression(self, baseline_state: dict[str, Any], max_trait_drift: float = 0.25) -> list[str]:
        """Compare numeric traits; values in protected_fields may not drift at all."""
        violations: list[str] = []
        protected = set(baseline_state.get("protected_fields", []))
        for key, old in baseline_state.items():
            if key == "protected_fields" or key not in self.current.state:
                continue
            new = self.current.state[key]
            if isinstance(old, (int, float)) and not isinstance(old, bool) and isinstance(new, (int, float)):
                drift = abs(float(new) - float(old))
                limit = 0.0 if key in protected else max_trait_drift
                if drift > limit + 1e-12:
                    violations.append(f"{key}: drift {drift:.4f} > {limit:.4f}")
            elif key in protected and old != new:
                violations.append(f"{key}: protected value changed")
        return violations


__all__ = ["PersistentIdentity", "IdentityVersion", "IdentityError", "GENESIS"]
