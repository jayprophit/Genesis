"""Advanced toy simulators (SIMULATED research only; stdlib Python).

Implements deterministic, test-covered toy models for:
  - WBE-style LIF connectome (spiking neural population)
  - event-driven neuromorphic neuron with STDP
  - superfluid-light field (1D Gross-Pitaevskii-inspired split step)
  - virtual nano-agent swarm (chemotaxis-like task control)

These are synthetic simulations, not biological/quantum hardware claims, not
medical devices and not connected to any robot, chip or live sensor.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any


def _finite_float(v: float, name: str) -> float:
    if not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(name + " must be finite")
    return float(v)


@dataclass
class LIFConnectome:
    n_neurons: int = 8
    threshold: float = 1.0
    leak: float = 0.1
    dt: float = 0.1
    refractory_steps: int = 1
    weights: list[list[float]] = field(default_factory=list)
    potentials: list[float] = field(default_factory=list)
    refractory: list[int] = field(default_factory=list)
    last_spikes: list[int] = field(default_factory=list)
    steps: int = 0
    spike_history: list[list[int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not 1 <= self.n_neurons <= 128:
            raise ValueError("n_neurons must be 1..128")
        if self.threshold <= 0 or self.leak <= 0 or self.dt <= 0 or self.refractory_steps < 0:
            raise ValueError("invalid LIF parameters")
        if not self.weights:
            self.weights = [[(0.2 if abs(i - j) == 1 else 0.0) for j in range(self.n_neurons)]
                            for i in range(self.n_neurons)]
        if len(self.weights) != self.n_neurons or any(len(row) != self.n_neurons for row in self.weights):
            raise ValueError("weights shape mismatch")
        self.potentials = [0.0] * self.n_neurons
        self.refractory = [0] * self.n_neurons
        self.last_spikes = [0] * self.n_neurons

    def step(self, currents: list[float] | None = None) -> list[int]:
        cur = list(currents) if currents is not None else [0.0] * self.n_neurons
        if len(cur) != self.n_neurons:
            raise ValueError("currents length mismatch")
        prev = self.last_spikes
        new = [0] * self.n_neurons
        for i in range(self.n_neurons):
            if self.refractory[i] > 0:
                self.refractory[i] -= 1
                self.potentials[i] = 0.0
                continue
            syn = sum(self.weights[i][j] * prev[j] for j in range(self.n_neurons))
            v = self.potentials[i] + self.dt * (-self.leak * self.potentials[i] + cur[i] + syn)
            if v >= self.threshold:
                new[i] = 1
                self.potentials[i] = 0.0
                self.refractory[i] = self.refractory_steps
            else:
                self.potentials[i] = v
        self.last_spikes = new
        self.steps += 1
        self.spike_history.append(new)
        return list(new)

    def run(self, steps: int, currents: list[float] | None = None) -> int:
        if steps < 0 or steps > 10000:
            raise ValueError("steps out of range")
        total = 0
        for _ in range(steps):
            total += sum(self.step(currents))
        return total

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy({"n": self.n_neurons, "threshold": self.threshold, "leak": self.leak,
                              "dt": self.dt, "refractory_steps": self.refractory_steps,
                              "weights": self.weights, "potentials": self.potentials,
                              "refractory": self.refractory, "last_spikes": self.last_spikes,
                              "steps": self.steps, "spike_history": self.spike_history})

    @classmethod
    def restore(cls, snap: dict[str, Any]) -> "LIFConnectome":
        if not isinstance(snap, dict) or snap.get("n") != len(snap.get("potentials", [])):
            raise ValueError("invalid snapshot")
        obj = cls(int(snap["n"]), float(snap["threshold"]), float(snap["leak"]), float(snap["dt"]),
                  int(snap["refractory_steps"]), weights=[list(r) for r in snap["weights"]])
        obj.potentials = list(snap["potentials"]); obj.refractory = list(snap["refractory"])
        obj.last_spikes = list(snap["last_spikes"]); obj.steps = int(snap["steps"])
        obj.spike_history = [list(x) for x in snap.get("spike_history", [])]
        return obj


@dataclass
class NeuromorphicSTDP:
    n_neurons: int = 4
    threshold: float = 1.0
    tau_mem_ms: float = 5.0
    tau_stdp_ms: float = 5.0
    learning_rate: float = 0.1
    weights: list[list[float]] = field(default_factory=list)
    potentials: list[float] = field(default_factory=list)
    last_spike_time: list[float | None] = field(default_factory=list)
    time_ms: float = 0.0
    events: int = 0

    def __post_init__(self) -> None:
        if not 2 <= self.n_neurons <= 64 or self.threshold <= 0 or self.tau_mem_ms <= 0 or self.tau_stdp_ms <= 0 or self.learning_rate <= 0:
            raise ValueError("invalid neuromorphic parameters")
        if not self.weights:
            self.weights = [[0.05 if i != j else 0.0 for j in range(self.n_neurons)] for i in range(self.n_neurons)]
        if len(self.weights) != self.n_neurons or any(len(r) != self.n_neurons for r in self.weights):
            raise ValueError("weights shape mismatch")
        self.potentials = [0.0] * self.n_neurons
        self.last_spike_time = [None] * self.n_neurons

    def step(self, dt_ms: float, inputs: list[float]) -> list[int]:
        dt = _finite_float(dt_ms, "dt_ms")
        if not 0 < dt <= 100 or len(inputs) != self.n_neurons:
            raise ValueError("invalid step")
        decay = math.exp(-dt / self.tau_mem_ms)
        spikes: list[int] = []
        for i in range(self.n_neurons):
            self.potentials[i] = self.potentials[i] * decay + float(inputs[i])
            if self.potentials[i] >= self.threshold:
                spikes.append(i)
                self.potentials[i] = 0.0
        self.time_ms += dt
        for post in spikes:
            for pre in range(self.n_neurons):
                last = self.last_spike_time[pre]
                if last is None:
                    continue
                delta_t = self.time_ms - last
                if delta_t <= 0 or delta_t > 4 * self.tau_stdp_ms:
                    continue
                # Deterministic exponential STDP window; causal pre->post potentiates.
                dw = self.learning_rate * math.exp(-delta_t / self.tau_stdp_ms)
                self.weights[post][pre] = max(-1.0, min(1.0, self.weights[post][pre] + dw))
            self.last_spike_time[post] = self.time_ms
        self.events += len(spikes)
        return spikes

    def weight_sum(self) -> float:
        return sum(sum(r) for r in self.weights)


@dataclass
class SuperfluidLightField:
    """1D complex field toy using split kinetic/potential step, normalised."""
    n: int = 16
    dt: float = 0.05
    mass: float = 1.0
    coupling: float = 0.1
    psi: list[complex] = field(default_factory=list)
    time: float = 0.0

    def __post_init__(self) -> None:
        if not 4 <= self.n <= 256 or self.dt <= 0 or self.mass <= 0 or self.coupling < 0:
            raise ValueError("invalid field parameters")
        if not self.psi:
            self.psi = [complex(math.exp(-((i - self.n / 2) ** 2) / 8.0), 0.0) for i in range(self.n)]
        if len(self.psi) != self.n:
            raise ValueError("psi length mismatch")
        self._normalize()

    def _normalize(self) -> None:
        norm = math.sqrt(sum(abs(x) ** 2 for x in self.psi))
        if norm <= 0:
            raise ValueError("zero-norm field")
        self.psi = [x / norm for x in self.psi]

    def step(self) -> float:
        n = self.n; dt = self.dt
        # kinetic + weak harmonic+nonlinear potential in real space (periodic neighbour)
        out: list[complex] = []
        for j in range(n):
            left = self.psi[(j - 1) % n]; right = self.psi[(j + 1) % n]
            kinetic = (left - 2 * self.psi[j] + right) / (2 * self.mass)
            density = abs(self.psi[j]) ** 2
            harmonic = 0.02 * ((j - n / 2) ** 2) / max(1, n * n)
            potential = harmonic + self.coupling * density
            out.append(self.psi[j] + dt * (-1j) * (kinetic + potential * self.psi[j]))
        self.psi = out
        self.time += dt
        self._normalize()
        return self.norm()

    def norm(self) -> float:
        return math.sqrt(sum(abs(x) ** 2 for x in self.psi))

    def observable(self) -> dict[str, float]:
        density = [abs(x) ** 2 for x in self.psi]
        mean_pos = sum(i * d for i, d in enumerate(density))
        variance = sum((i - mean_pos) ** 2 * d for i, d in enumerate(density))
        return {"norm": self.norm(), "mean_position": mean_pos, "spread": math.sqrt(max(0.0, variance)), "time": self.time}

    def snapshot(self) -> dict[str, Any]:
        return {"n": self.n, "dt": self.dt, "mass": self.mass, "coupling": self.coupling,
                "psi": [[z.real, z.imag] for z in self.psi], "time": self.time}

    @classmethod
    def restore(cls, snap: dict[str, Any]) -> "SuperfluidLightField":
        if not isinstance(snap, dict) or len(snap.get("psi", [])) != snap.get("n"):
            raise ValueError("invalid snapshot")
        obj = cls(int(snap["n"]), float(snap["dt"]), float(snap["mass"]), float(snap["coupling"]))
        obj.psi = [complex(p[0], p[1]) for p in snap["psi"]]
        obj.time = float(snap["time"])
        return obj


@dataclass
class VirtualNanoSwarm:
    n_agents: int = 5
    bounds: float = 10.0
    speed: float = 0.2
    sense_radius: float = 4.0
    separation: float = 0.4
    seed: int = 42
    positions: list[list[float]] = field(default_factory=list)
    target: list[float] = field(default_factory=lambda: [0.0, 0.0])
    time: float = 0.0
    rng_state: int = 42

    def __post_init__(self) -> None:
        if not 2 <= self.n_agents <= 64 or self.bounds <= 0 or self.speed <= 0 or self.sense_radius <= 0 or self.separation < 0:
            raise ValueError("invalid swarm parameters")
        if not self.positions:
            self.positions = [[self.bounds / 2 + i * 0.5, self.bounds / 2] for i in range(self.n_agents)]
        if len(self.positions) != self.n_agents or any(len(p) != 2 for p in self.positions):
            raise ValueError("positions shape mismatch")
        self.rng_state = int(self.seed) & 0x7FFFFFFF or 1

    def _rand(self) -> float:
        # deterministic LCG in [0,1)
        self.rng_state = (1103515245 * self.rng_state + 12345) & 0x7FFFFFFF
        return self.rng_state / 0x7FFFFFFF

    def step(self, dt: float = 0.1) -> float:
        if not 0 < dt <= 1.0:
            raise ValueError("dt out of range")
        new_positions: list[list[float]] = []
        for i, (x, y) in enumerate(self.positions):
            dx = self.target[0] - x; dy = self.target[1] - y
            dist = math.hypot(dx, dy)
            if dist <= self.sense_radius and dist > 1e-9:
                vx, vy = dx / dist, dy / dist
            else:
                vx = self._rand() * 2 - 1; vy = self._rand() * 2 - 1
                mag = math.hypot(vx, vy) or 1.0; vx /= mag; vy /= mag
            # separation from nearby agents
            sx = sy = 0.0
            for j, (ox, oy) in enumerate(self.positions):
                if i == j:
                    continue
                oxv, oyv = x - ox, y - oy
                od = math.hypot(oxv, oyv)
                if 1e-9 < od < self.separation:
                    sx += oxv / od; sy += oyv / od
            x2 = x + (vx * self.speed + sx * 0.1) * dt
            y2 = y + (vy * self.speed + sy * 0.1) * dt
            lim = self.bounds
            new_positions.append([max(0.0, min(lim, x2)), max(0.0, min(lim, y2))])
        self.positions = new_positions
        self.time += dt
        return self.task_error()

    def task_error(self) -> float:
        return sum(math.hypot(x - self.target[0], y - self.target[1]) for x, y in self.positions) / self.n_agents

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy({"n": self.n_agents, "bounds": self.bounds, "speed": self.speed,
                              "sense": self.sense_radius, "separation": self.separation, "seed": self.seed,
                              "positions": self.positions, "target": self.target, "time": self.time,
                              "rng_state": self.rng_state})

    @classmethod
    def restore(cls, snap: dict[str, Any]) -> "VirtualNanoSwarm":
        if not isinstance(snap, dict) or len(snap.get("positions", [])) != snap.get("n"):
            raise ValueError("invalid snapshot")
        obj = cls(int(snap["n"]), float(snap["bounds"]), float(snap["speed"]), float(snap["sense"]),
                  float(snap["separation"]), int(snap["seed"]), [list(p) for p in snap["positions"]],
                  list(snap["target"]))
        obj.time = float(snap["time"]); obj.rng_state = int(snap["rng_state"])
        return obj


__all__ = ["LIFConnectome", "NeuromorphicSTDP", "SuperfluidLightField", "VirtualNanoSwarm"]
