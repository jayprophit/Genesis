"""Deterministic persistent 2D world simulation with checkpoints, replay and counterfactuals.

This is a lightweight engineering simulation of persistent world state, not a 3D
JEPA/Unreal/photorealistic world and not a biological simulation.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class WorldState:
    tick: int = 0
    width: int = 8
    height: int = 8
    agents: dict[str, tuple[int, int]] = field(default_factory=dict)
    objects: dict[str, str] = field(default_factory=dict)  # cell "x,y" -> object type
    energy: dict[str, float] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)

    def snapshot(self) -> dict[str, Any]:
        return {"tick": self.tick, "width": self.width, "height": self.height,
                "agents": {k: list(v) for k, v in sorted(self.agents.items())},
                "objects": dict(sorted(self.objects.items())),
                "energy": dict(sorted(self.energy.items())),
                "events": list(self.events)}

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "WorldState":
        return cls(tick=data["tick"], width=data["width"], height=data["height"],
                   agents={k: tuple(v) for k, v in data["agents"].items()},
                   objects=dict(data.get("objects", {})), energy=dict(data.get("energy", {})),
                   events=list(data.get("events", [])))


class PersistentWorld:
    MOVES = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0), "stay": (0, 0)}

    def __init__(self, width: int = 8, height: int = 8):
        if width < 2 or height < 2:
            raise ValueError("world too small")
        self.state = WorldState(width=width, height=height)

    def add_agent(self, agent_id: str, x: int, y: int, energy: float = 10.0) -> None:
        self._check(x, y)
        if agent_id in self.state.agents:
            raise ValueError("duplicate agent")
        self.state.agents[agent_id] = (x, y)
        self.state.energy[agent_id] = float(energy)

    def add_object(self, name: str, x: int, y: int, kind: str = "resource") -> None:
        self._check(x, y)
        self.state.objects[f"{x},{y}"] = kind + ":" + name

    def _check(self, x: int, y: int) -> None:
        if not (0 <= x < self.state.width and 0 <= y < self.state.height):
            raise ValueError("position outside world bounds")

    def step(self, actions: dict[str, str]) -> dict[str, Any]:
        s = self.state
        s.tick += 1
        log = []
        for aid in sorted(s.agents):
            action = actions.get(aid, "stay")
            if action not in self.MOVES:
                raise ValueError("unknown action " + action)
            dx, dy = self.MOVES[action]
            x, y = s.agents[aid]
            nx, ny = x + dx, y + dy
            if not (0 <= nx < s.width and 0 <= ny < s.height):
                log.append({"agent": aid, "action": action, "result": "blocked"})
                continue
            occupied = any(other != aid and pos == (nx, ny) for other, pos in s.agents.items())
            if occupied:
                log.append({"agent": aid, "action": action, "result": "collision"})
                continue
            s.agents[aid] = (nx, ny)
            s.energy[aid] = max(0.0, s.energy.get(aid, 10.0) - 0.5)
            cell = f"{nx},{ny}"
            picked = None
            if cell in s.objects:
                picked = s.objects.pop(cell)
                s.energy[aid] += 2.0
            log.append({"agent": aid, "action": action, "result": "moved", "to": [nx, ny], "picked": picked})
        s.events.extend(log)
        return {"tick": s.tick, "events": log}

    def checkpoint(self) -> dict[str, Any]:
        snap = self.state.snapshot()
        raw = json.dumps(snap, sort_keys=True, separators=(",", ":"))
        return {"state": snap, "hash": hashlib.sha256(raw.encode()).hexdigest()}

    @classmethod
    def restore(cls, checkpoint: dict[str, Any]) -> "PersistentWorld":
        raw = json.dumps(checkpoint["state"], sort_keys=True, separators=(",", ":"))
        if hashlib.sha256(raw.encode()).hexdigest() != checkpoint.get("hash"):
            raise ValueError("world checkpoint hash mismatch")
        world = cls(checkpoint["state"]["width"], checkpoint["state"]["height"])
        world.state = WorldState.restore(checkpoint["state"])
        return world

    def replay(self, actions_log: list[dict[str, str]]) -> "PersistentWorld":
        world = PersistentWorld.restore(self.checkpoint())
        for actions in actions_log:
            world.step(actions)
        return world

    def counterfactual(self, actions: dict[str, str]) -> "PersistentWorld":
        branch = PersistentWorld.restore(self.checkpoint())
        branch.step(actions)
        return branch


__all__ = ["WorldState", "PersistentWorld"]
