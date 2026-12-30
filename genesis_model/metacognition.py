"""Metacognition helpers: uncertainty calibration, abstention, contradiction checks,
active-learning prioritisation and reflection logs (stdlib only)."""
from __future__ import annotations

import copy
import json
import math
import time
from dataclasses import dataclass, field
from typing import Any
from threading import RLock
from .identity import canonical, IdentityError


def _prob(value: Any) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value):
        raise ValueError("confidence must be a finite numeric probability")
    return float(value)


def _predictions(values):
    if not isinstance(values, list) or not values:
        raise ValueError("predictions required")
    out = []
    for pair in values:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or type(pair[1]) is not bool:
            raise ValueError("prediction requires explicit boolean outcome")
        out.append((_prob(pair[0]), pair[1]))
    return out


def brier_score(predictions: list[tuple[float, bool]]) -> float:
    predictions = _predictions(predictions)
    return sum((p - (1.0 if y else 0.0)) ** 2 for p, y in predictions) / len(predictions)


def expected_calibration_error(predictions: list[tuple[float, bool]], bins: int = 5) -> float:
    predictions = _predictions(predictions)
    if type(bins) is not int or not 1 <= bins <= 1000:
        raise ValueError("bins must be an integer in 1..1000")
    buckets: list[list[tuple[float, bool]]] = [[] for _ in range(bins)]
    for p, y in predictions:
        if not 0.0 <= p <= 1.0:
            raise ValueError("confidence must be 0..1")
        idx = min(bins - 1, int(p * bins))
        buckets[idx].append((p, y))
    n = len(predictions)
    ece = 0.0
    for b in buckets:
        if not b:
            continue
        acc = sum(1 for _, y in b if y) / len(b)
        conf = sum(p for p, _ in b) / len(b)
        ece += len(b) / n * abs(acc - conf)
    return ece


def should_abstain(confidence: float, threshold: float = 0.7) -> bool:
    return _prob(confidence) < _prob(threshold)


def select_active_learning(items: list[dict[str, Any]], k: int = 1) -> list[str]:
    """Pick items closest to 0.5 confidence (highest uncertainty); deterministic id tie-break."""
    if type(k) is not int or k <= 0 or not isinstance(items, list):
        raise ValueError("k must be positive and items a list")
    seen, ranked = set(), []
    for x in items:
        if (not isinstance(x, dict) or not isinstance(x.get("id"), str) or not x["id"]
                or x["id"] in seen):
            raise ValueError("unique item id required")
        seen.add(x["id"])
        ranked.append((abs(0.5 - _prob(x.get("confidence"))), x["id"]))
    return [item_id for _, item_id in sorted(ranked)[:k]]


def detect_contradictions(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find typed value disagreements; claimed identities are not verified sources."""
    if type(claims) is not list:
        raise ValueError("claims must be a list")
    try:
        # Validate bounded typed JSON before grouping; Python JSON coercions
        # otherwise collapse non-string keys and tuple/list distinctions.
        canonical(claims)
    except IdentityError as exc:
        raise ValueError("claims require bounded typed JSON") from exc
    grouped = {}
    known_ids = set()
    def named(value):
        return type(value) is str and bool(value.strip()) and value == value.strip()

    for index, c in enumerate(claims):
        if (type(c) is not dict or "value" not in c
                or not all(named(c.get(key)) for key in ("subject", "predicate"))):
            raise ValueError("claim requires subject, predicate and value")
        claim_id = c.get("id")
        if "id" in c and (not named(claim_id) or claim_id in known_ids):
            raise ValueError("explicit claim IDs must be unique nonempty strings")
        if claim_id is not None:
            known_ids.add(claim_id)
        value = canonical(c["value"])
        grouped.setdefault((c["subject"], c["predicate"]), []).append((index, claim_id, value))
    out = []
    for (s, p), rows in sorted(grouped.items()):
        values = [json.loads(v) for v in sorted({value for _, _, value in rows})]
        if len(values) > 1:
            out.append({"subject": s, "predicate": p, "values": values,
                        "claim_ids": [claim_id for _, claim_id, _ in rows],
                        "claim_references": [{"input_index": index, "claim_id": claim_id,
                                              "value": json.loads(value)}
                                             for index, claim_id, value in rows],
                        "truth_verified": False, "source_identity_verified": False})
    return out


@dataclass(frozen=True)
class Reflection:
    decision: str
    predicted_confidence: float
    outcome_correct: bool
    notes: str = ""
    at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


class ReflectionLog:
    def __init__(self):
        self._entries: list[Reflection] = []
        self._lock = RLock()

    @property
    def entries(self) -> list[Reflection]:
        with self._lock:
            return copy.deepcopy(self._entries)

    def add(self, decision: str, predicted_confidence: float, outcome_correct: bool, notes: str = "") -> Reflection:
        if not isinstance(decision, str) or not decision.strip() or type(outcome_correct) is not bool or not isinstance(notes, str):
            raise ValueError("decision, explicit boolean outcome and notes required")
        r = Reflection(decision, _prob(predicted_confidence), outcome_correct, notes)
        with self._lock:
            self._entries.append(r)
        return copy.deepcopy(r)

    @staticmethod
    def _summary(entries) -> dict[str, Any]:
        scope = {"outcome_basis": "caller_declared_local_outcomes",
                 "persistent": False, "independent_acceptance": False}
        if not entries:
            return dict(scope, count=0, accuracy=None, brier=None, ece=None)
        pairs = [(e.predicted_confidence, e.outcome_correct) for e in entries]
        return dict(scope, count=len(entries), accuracy=sum(1 for _, y in pairs if y) / len(pairs),
                    brier=brier_score(pairs), ece=expected_calibration_error(pairs))

    def summary(self) -> dict[str, Any]:
        return self._summary(self.entries)

    @staticmethod
    def _issues(entries) -> list[str]:
        if not entries:
            return ["No decisions recorded yet."]
        avg_conf = sum(e.predicted_confidence for e in entries) / len(entries)
        acc = sum(1 for e in entries if e.outcome_correct) / len(entries)
        issues = []
        if avg_conf - acc > 0.15:
            issues.append("overconfidence: predicted confidence exceeds declared accuracy by >0.15")
        if acc < 0.5:
            issues.append("low accuracy: review evidence and abstain more")
        if any(not e.notes for e in entries):
            issues.append("some decisions lack review notes/evidence")
        return issues or ["declared calibration within tolerance; continue independent verification"]

    def adversarial_review(self) -> list[str]:
        """Return prompts for self-critique; never asserts truth by itself."""
        return self._issues(self.entries)

    def report(self) -> dict[str, Any]:
        """Metrics and review from the same detached local observation."""
        entries = self.entries
        return {"summary": self._summary(entries), "issues": self._issues(entries)}


__all__ = ["brier_score", "expected_calibration_error", "should_abstain", "select_active_learning",
           "detect_contradictions", "Reflection", "ReflectionLog"]
