"""Metacognition helpers: uncertainty calibration, abstention, contradiction checks,
active-learning prioritisation and reflection logs (stdlib only)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


def brier_score(predictions: list[tuple[float, bool]]) -> float:
    if not predictions:
        raise ValueError("predictions required")
    return sum((p - (1.0 if y else 0.0)) ** 2 for p, y in predictions) / len(predictions)


def expected_calibration_error(predictions: list[tuple[float, bool]], bins: int = 5) -> float:
    if not predictions or bins < 1:
        raise ValueError("predictions and bins required")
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
    if not 0.0 <= confidence <= 1.0 or not 0.0 <= threshold <= 1.0:
        raise ValueError("confidence/threshold must be 0..1")
    return confidence < threshold


def select_active_learning(items: list[dict[str, Any]], k: int = 1) -> list[str]:
    """Pick items closest to 0.5 confidence (highest uncertainty); deterministic id tie-break."""
    if k <= 0:
        raise ValueError("k must be positive")
    ranked = sorted(items, key=lambda x: (abs(0.5 - float(x["confidence"])), str(x["id"])))
    return [str(x["id"]) for x in ranked[:k]]


def detect_contradictions(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find same (subject, predicate) with different value."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for c in claims:
        for key in ("subject", "predicate", "value"):
            if key not in c:
                raise ValueError("claim missing " + key)
        grouped.setdefault((str(c["subject"]), str(c["predicate"])), []).append(c)
    out = []
    for (s, p), rows in sorted(grouped.items()):
        values = sorted({str(r["value"]) for r in rows})
        if len(values) > 1:
            out.append({"subject": s, "predicate": p, "values": values,
                        "claim_ids": [r.get("id") for r in rows]})
    return out


@dataclass
class Reflection:
    decision: str
    predicted_confidence: float
    outcome_correct: bool
    notes: str = ""
    at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


class ReflectionLog:
    def __init__(self):
        self.entries: list[Reflection] = []

    def add(self, decision: str, predicted_confidence: float, outcome_correct: bool, notes: str = "") -> Reflection:
        if not 0.0 <= predicted_confidence <= 1.0:
            raise ValueError("confidence must be 0..1")
        r = Reflection(decision, float(predicted_confidence), bool(outcome_correct), notes)
        self.entries.append(r)
        return r

    def summary(self) -> dict[str, Any]:
        if not self.entries:
            return {"count": 0, "accuracy": None, "brier": None, "ece": None}
        pairs = [(e.predicted_confidence, e.outcome_correct) for e in self.entries]
        return {"count": len(self.entries),
                "accuracy": sum(1 for _, y in pairs if y) / len(pairs),
                "brier": brier_score(pairs),
                "ece": expected_calibration_error(pairs)}

    def adversarial_review(self) -> list[str]:
        """Return prompts for self-critique; never asserts truth by itself."""
        if not self.entries:
            return ["No decisions recorded yet."]
        avg_conf = sum(e.predicted_confidence for e in self.entries) / len(self.entries)
        acc = sum(1 for e in self.entries if e.outcome_correct) / len(self.entries)
        issues = []
        if avg_conf - acc > 0.15:
            issues.append("overconfidence: predicted confidence exceeds observed accuracy by >0.15")
        if acc < 0.5:
            issues.append("low accuracy: review evidence and abstain more")
        if any(not e.notes for e in self.entries):
            issues.append("some decisions lack review notes/evidence")
        return issues or ["calibration within tolerance; continue independent verification"]


__all__ = ["brier_score", "expected_calibration_error", "should_abstain", "select_active_learning",
           "detect_contradictions", "Reflection", "ReflectionLog"]
