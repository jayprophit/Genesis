"""Shared Aetherius platform services foundation (stdlib only).

These shared primitives are intended to be reused by all 41 platform categories
rather than reimplementing identity, permissions, storage, messaging, search,
payments, notifications, scheduling and marketplace primitives per app.

Honest scope: this is a local in-process foundation with practice payments only.
No real payment rails, bank connections, custody, live trading or network calls.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from threading import RLock
from .identity import canonical, IdentityError


class ServiceError(ValueError):
    pass


class PermissionGate:
    """RBAC/ABAC-style permission checks with explicit grants."""

    def __init__(self):
        self.roles: dict[str, set[str]] = {}
        self.role_grants: dict[str, set[str]] = {}
        self.user_roles: dict[str, set[str]] = {}

    def define_role(self, role: str, actions: list[str]) -> None:
        self.role_grants[role] = set(actions)

    def assign(self, user: str, role: str) -> None:
        if role not in self.role_grants:
            raise ServiceError("unknown role")
        self.user_roles.setdefault(user, set()).add(role)

    def grant(self, user: str, action: str) -> None:
        self.roles.setdefault(user, set()).add(action)

    def revoke(self, user: str, action: str) -> None:
        self.roles.get(user, set()).discard(action)

    def allowed(self, user: str, action: str, owner: str | None = None) -> bool:
        if owner == user and action.endswith(".own"):
            return True
        if action in self.roles.get(user, set()):
            return True
        return any(action in self.role_grants.get(r, set()) for r in self.user_roles.get(user, set()))

    def require(self, user: str, action: str, owner: str | None = None) -> None:
        if not self.allowed(user, action, owner):
            raise ServiceError(f"permission denied: {user} cannot {action}")


class StorageService:
    """Tenant-isolated content-addressed key/value storage."""

    def __init__(self):
        self._objects: dict[tuple[str, str], tuple[str, bytes]] = {}
        self.audit: list[tuple[str, str]] = []

    def put(self, tenant: str, key: str, data: bytes) -> str:
        if not tenant or not key:
            raise ServiceError("tenant and key required")
        digest = hashlib.sha256(data).hexdigest()
        self._objects[(tenant, key)] = (digest, bytes(data))
        self.audit.append(("put", tenant + "/" + key))
        return digest

    def get(self, tenant: str, key: str) -> bytes:
        try:
            return self._objects[(tenant, key)][1]
        except KeyError:
            raise ServiceError("object not found or not in tenant") from None

    def delete(self, tenant: str, key: str) -> None:
        if (tenant, key) not in self._objects:
            raise ServiceError("object not found")
        del self._objects[(tenant, key)]
        self.audit.append(("delete", tenant + "/" + key))

    def export_tenant(self, tenant: str) -> dict[str, str]:
        return {k: v[0] for (t, k), v in sorted(self._objects.items()) if t == tenant}


class EventBus:
    """Trusted-local, in-process events with isolated subscriber copies.

    Receipt reports callback returns/errors only, not verified side effects.
    No automatic replay, durable queue or authenticated sender claim.
    """
    def __init__(self):
        self._subscribers: dict[str, list[Callable[[dict[str, Any]], None]]] = {}
        self._events: list[dict[str, Any]] = []
        self._lock = RLock()

    @staticmethod
    def _named(value):
        return type(value) is str and bool(value.strip()) and value == value.strip()

    @property
    def subscribers(self):
        with self._lock:
            return {topic: list(handlers) for topic, handlers in self._subscribers.items()}

    @property
    def events(self):
        with self._lock:
            return copy.deepcopy(self._events)

    def subscribe(self, topic: str, handler: Callable[[dict[str, Any]], None]) -> None:
        if not self._named(topic) or not callable(handler):
            raise ServiceError("event subscription requires topic and callable handler")
        with self._lock:
            self._subscribers.setdefault(topic, []).append(handler)

    def publish(self, topic: str, payload: dict[str, Any], sender: str) -> dict[str, Any]:
        if not self._named(topic) or not self._named(sender) or type(payload) is not dict:
            raise ServiceError("event requires topic, sender and object payload")
        try:
            canonical({"topic":topic,"sender":sender,"payload":payload})
        except IdentityError as exc:
            raise ServiceError("event requires bounded typed JSON") from exc
        with self._lock:
            event = {"topic":topic,"payload":copy.deepcopy(payload),"sender":sender,
                     "seq":len(self._events)+1}
            handlers = tuple(self._subscribers.get(topic, []))
            record = dict(copy.deepcopy(event), delivery={"status":"dispatching","attempted":0,
                          "returned":0,"failed":[],"side_effects_verified":False})
            self._events.append(record)
        failures = []
        returned = 0
        for index, handler in enumerate(handlers):
            try:
                handler(copy.deepcopy(event))
            except Exception as exc:
                # Never expose handler exception text or re-execute callbacks.
                failures.append({"handler_index":index,"error_type":type(exc).__name__})
            else:
                returned += 1
        receipt = {"status":"partial_failure" if failures else ("returned" if handlers else "no_subscribers"),
                   "attempted":len(handlers),"returned":returned,"failed":failures,
                   "side_effects_verified":False}
        with self._lock:
            record["delivery"] = receipt
            return copy.deepcopy(record)


class SearchService:
    """Lexical + tag search shared across catalogues, courses, jobs, docs."""

    def __init__(self):
        self.docs: dict[str, dict[str, Any]] = {}

    def index(self, doc_id: str, title: str, text: str, tags: list[str] | None = None,
              tenant: str | None = None) -> None:
        if not doc_id or not title:
            raise ServiceError("doc_id and title required")
        self.docs[doc_id] = {"title": title, "text": text, "tags": set(tags or []), "tenant": tenant}

    def search(self, query: str, tag: str | None = None, tenant: str | None = None) -> list[str]:
        terms = [t.lower() for t in query.split() if t.strip()]
        scored = []
        for doc_id, doc in self.docs.items():
            if tenant is not None and doc.get("tenant") not in (tenant, None):
                continue
            if tag and tag not in doc["tags"]:
                continue
            hay = (doc["title"] + " " + doc["text"] + " " + " ".join(doc["tags"])).lower()
            score = sum(hay.count(t) for t in terms) if terms else 1
            if score:
                scored.append((score, doc_id))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [doc_id for _, doc_id in scored]


@dataclass
class LedgerEntry:
    seq: int
    debit: str
    credit: str
    amount: int
    idempotency_key: str | None = None


class PracticePayments:
    """Double-entry practice-currency ledger; no real money or payment rails."""

    def __init__(self):
        self.accounts: dict[str, int] = {}
        self.entries: list[LedgerEntry] = []
        self._idempotent: dict[str, LedgerEntry] = {}

    def open_account(self, account: str, initial: int = 0) -> None:
        if account in self.accounts:
            raise ServiceError("account already exists")
        if initial < 0:
            raise ServiceError("negative balance not allowed")
        self.accounts[account] = int(initial)

    def transfer(self, debit: str, credit: str, amount: int, idempotency_key: str | None = None) -> LedgerEntry:
        if amount <= 0:
            raise ServiceError("amount must be positive")
        if debit not in self.accounts or credit not in self.accounts:
            raise ServiceError("unknown account")
        if debit == credit:
            raise ServiceError("debit and credit must differ")
        if idempotency_key and idempotency_key in self._idempotent:
            return self._idempotent[idempotency_key]
        if self.accounts[debit] < amount:
            raise ServiceError("insufficient practice funds")
        self.accounts[debit] -= amount
        self.accounts[credit] += amount
        entry = LedgerEntry(len(self.entries) + 1, debit, credit, amount, idempotency_key)
        self.entries.append(entry)
        if idempotency_key:
            self._idempotent[idempotency_key] = entry
        return entry

    def balance(self, account: str) -> int:
        return self.accounts[account]


class NotificationService:
    """Consent-gated notifications queue."""

    def __init__(self):
        self.consent: dict[str, set[str]] = {}
        self.queue: list[dict[str, Any]] = []

    def set_consent(self, user: str, channel: str, enabled: bool) -> None:
        s = self.consent.setdefault(user, set())
        s.add(channel) if enabled else s.discard(channel)

    def send(self, user: str, channel: str, message: str) -> bool:
        if channel not in self.consent.get(user, set()):
            return False
        self.queue.append({"user": user, "channel": channel, "message": message})
        return True


class SchedulingService:
    """Resource calendar with deterministic conflict rejection."""

    def __init__(self):
        self.bookings: list[dict[str, Any]] = []

    def book(self, resource: str, start: int, end: int, owner: str) -> dict[str, Any]:
        if start >= end:
            raise ServiceError("invalid slot")
        for b in self.bookings:
            if b["resource"] == resource and start < b["end"] and b["start"] < end:
                raise ServiceError("slot conflict")
        booking = {"id": f"bk-{len(self.bookings)+1}", "resource": resource,
                   "start": start, "end": end, "owner": owner}
        self.bookings.append(booking)
        return booking


class MarketplaceService:
    """Minimal shared marketplace vertical: listings, inventory, cart, practice checkout."""

    def __init__(self, payments: PracticePayments):
        self.payments = payments
        self.listings: dict[str, dict[str, Any]] = {}
        self.carts: dict[str, dict[str, int]] = {}
        self.orders: dict[str, dict[str, Any]] = {}

    def add_listing(self, listing_id: str, seller: str, title: str, price: int, stock: int) -> None:
        if listing_id in self.listings or price < 0 or stock < 0:
            raise ServiceError("invalid or duplicate listing")
        self.listings[listing_id] = {"seller": seller, "title": title, "price": int(price), "stock": int(stock)}

    def add_to_cart(self, buyer: str, listing_id: str, qty: int = 1) -> None:
        if listing_id not in self.listings or qty <= 0:
            raise ServiceError("invalid listing/quantity")
        cart = self.carts.setdefault(buyer, {})
        cart[listing_id] = cart.get(listing_id, 0) + qty

    def checkout(self, buyer: str, idempotency_key: str | None = None) -> dict[str, Any]:
        cart = self.carts.get(buyer) or {}
        if not cart:
            raise ServiceError("cart empty")
        total = 0
        for lid, qty in cart.items():
            item = self.listings[lid]
            if item["stock"] < qty:
                raise ServiceError("insufficient stock: " + lid)
            total += item["price"] * qty
        # reserve stock then transfer in practice currency
        for lid, qty in cart.items():
            self.listings[lid]["stock"] -= qty
        order_id = f"order-{len(self.orders)+1}"
        try:
            for lid, qty in sorted(cart.items()):
                item = self.listings[lid]
                self.payments.transfer(buyer, item["seller"], item["price"] * qty,
                                       idempotency_key=f"{idempotency_key or order_id}:{lid}")
        except Exception:
            for lid, qty in cart.items():
                self.listings[lid]["stock"] += qty
            raise
        order = {"id": order_id, "buyer": buyer, "items": dict(cart), "total": total, "status": "paid_practice"}
        self.orders[order_id] = order
        self.carts[buyer] = {}
        return order


class PlatformServices:
    """Aggregate shared services used by all Aetherius platforms."""

    def __init__(self):
        self.permissions = PermissionGate()
        self.storage = StorageService()
        self.events = EventBus()
        self.search = SearchService()
        self.payments = PracticePayments()
        self.notifications = NotificationService()
        self.scheduling = SchedulingService()
        self.marketplace = MarketplaceService(self.payments)

    def describe(self) -> dict[str, Any]:
        return {"services": ["identity/permissions", "storage", "messaging/events", "search",
                             "payments-practice", "notifications", "scheduling", "marketplace"],
                "real_money_enabled": False, "network_enabled": False}


__all__ = ["ServiceError", "PermissionGate", "StorageService", "EventBus", "SearchService",
           "PracticePayments", "LedgerEntry", "NotificationService", "SchedulingService",
           "MarketplaceService", "PlatformServices"]
