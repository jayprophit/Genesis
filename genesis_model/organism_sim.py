"""Deterministic digital-organism simulation (engineering simulation, not life).

Models energy/homeostasis, circadian sleep-wake, memory consolidation flag,
immune anomaly quarantine, interoception and checkpoint restore. No biological
or consciousness claim is made.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class OrganismState:
    tick: int = 0
    energy: float = 80.0
    temperature: float = 37.0
    asleep: bool = False
    awake: bool = True
    quarantine: list[str] = field(default_factory=list)
    consolidated_cycles: int = 0
    health: float = 100.0
    threats_seen: int = 0
    wake_events: int = 0
    sleep_events: int = 0

    def snapshot(self) -> dict[str, Any]:
        return self.__dict__.copy()

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "OrganismState":
        return cls(**{k: list(v) if isinstance(v, list) else v for k, v in data.items()})


class DigitalOrganism:
    ENERGY_SETPOINT = (35.0, 90.0)
    TEMP_SETPOINT = (36.2, 37.8)

    def __init__(self, state: OrganismState | None = None):
        self.state = state or OrganismState()

    @property
    def circadian_hour(self) -> int:
        return self.state.tick % 24

    def interoception(self) -> dict[str, Any]:
        s = self.state
        return {"energy": round(s.energy, 2), "temperature": round(s.temperature, 2),
                "asleep": s.asleep, "health": round(s.health, 2),
                "immune_quarantine": list(s.quarantine), "circadian_hour": self.circadian_hour,
                "homeostasis_ok": self.ENERGY_SETPOINT[0] <= s.energy <= self.ENERGY_SETPOINT[1]
                and self.TEMP_SETPOINT[0] <= s.temperature <= self.TEMP_SETPOINT[1]}

    def step(self, *, compute_load: float = 1.0, ambient_temp: float = 22.0,
             threat: str | None = None) -> dict[str, Any]:
        s = self.state
        s.tick += 1
        hour = self.circadian_hour
        # circadian sleep window 22..05; forced sleep at low energy
        in_window = hour >= 22 or hour < 5
        if not s.asleep and (in_window or s.energy < 20.0):
            s.asleep = True; s.awake = False; s.sleep_events += 1
        elif s.asleep and 5 <= hour < 22 and s.energy > 55.0:
            s.asleep = False; s.awake = True; s.wake_events += 1
        load = max(0.0, float(compute_load))
        if s.asleep:
            s.energy = min(100.0, s.energy + 4.0)
            # sleep-based consolidation every full sleep hour
            if hour == 23:
                s.consolidated_cycles += 1
            s.temperature += (36.5 - s.temperature) * 0.2
        else:
            s.energy = max(0.0, s.energy - (1.5 + 1.8 * load))
            s.temperature += (36.8 + 0.1 * load - s.temperature) * 0.25
        # homeostatic thermal regulation towards ambient-neutral setpoint
        s.temperature += (37.0 - s.temperature) * 0.05
        # immune anomaly response: isolate threat, pay energy, recover health later
        if threat:
            s.threats_seen += 1
            if threat not in s.quarantine:
                s.quarantine.append(threat)
            s.energy = max(0.0, s.energy - 5.0)
            s.health = max(0.0, s.health - 8.0)
        elif s.quarantine:
            # one quarantine item cleared per healthy awake tick
            s.quarantine.pop(0)
            s.health = min(100.0, s.health + 4.0)
        else:
            s.health = min(100.0, s.health + 1.0)
        # self-healing when resting
        if s.asleep and s.health < 100:
            s.health = min(100.0, s.health + 2.0)
        return self.interoception()

    def checkpoint_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.state.snapshot(), sort_keys=True).encode()).hexdigest()

    def export(self) -> dict[str, Any]:
        return {"state": self.state.snapshot(), "hash": self.checkpoint_hash()}

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "DigitalOrganism":
        org = cls(OrganismState.restore(data["state"]))
        if data.get("hash") and org.checkpoint_hash() != data["hash"]:
            raise ValueError("organism checkpoint hash mismatch")
        return org


__all__ = ["OrganismState", "DigitalOrganism"]
