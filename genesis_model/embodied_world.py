"""Genesis World embodied physics simulation foundation.

Deterministic 2D rigid-body/sensor simulation for embodied-agent development:
forces/actuator limits, integration, wall/obstacle/body collisions, range sensing,
contact events, energy accounting and checkpoint restoration.

This is an engineering simulation. Every sensor reading is explicitly marked as
simulated and not physically validated; it is not a claim of real-world robotics
or JEPA/photorealistic simulation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import copy
import hashlib
import json
import math
from typing import Any


class WorldSimulationError(ValueError):
    pass


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorldSimulationError(f"{name} must be a finite number")
    v = float(value)
    if not math.isfinite(v):
        raise WorldSimulationError(f"{name} must be finite")
    return v


def _vec(value: Any, name: str) -> tuple[float, float]:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise WorldSimulationError(f"{name} must be a 2-vector")
    return (_finite(value[0], name + "[0]"), _finite(value[1], name + "[1]"))


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


@dataclass
class Body:
    body_id: str
    mass_kg: float
    radius_m: float
    position: tuple[float, float]
    velocity: tuple[float, float] = (0.0, 0.0)
    max_force_n: float = 100.0
    linear_drag: float = 0.0
    restitution: float = 0.2
    contacts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"body_id": self.body_id, "mass_kg": self.mass_kg, "radius_m": self.radius_m,
                "position": list(self.position), "velocity": list(self.velocity),
                "max_force_n": self.max_force_n, "linear_drag": self.linear_drag,
                "restitution": self.restitution, "contacts": list(self.contacts)}


@dataclass
class Obstacle:
    obstacle_id: str
    center: tuple[float, float]
    radius_m: float

    def to_dict(self) -> dict[str, Any]:
        return {"obstacle_id": self.obstacle_id, "center": list(self.center),
                "radius_m": self.radius_m}


class EmbodiedWorld:
    def __init__(self, width_m: float, height_m: float, *, dt: float = 0.05,
                 gravity: tuple[float, float] = (0.0, 0.0)):
        self.width_m = _finite(width_m, "width_m")
        self.height_m = _finite(height_m, "height_m")
        if self.width_m <= 0 or self.height_m <= 0:
            raise WorldSimulationError("world dimensions must be positive")
        self.dt = _finite(dt, "dt")
        if self.dt <= 0:
            raise WorldSimulationError("dt must be positive")
        self.gravity = _vec(gravity, "gravity")
        self.bodies: dict[str, Body] = {}
        self.obstacles: dict[str, Obstacle] = {}
        self.tick = 0
        self.actuator_energy_j = 0.0
        self.events: list[dict[str, Any]] = []

    def add_body(self, body_id: str, mass_kg: float, radius_m: float,
                 position: tuple[float, float], velocity: tuple[float, float] = (0.0, 0.0),
                 *, max_force_n: float = 100.0, linear_drag: float = 0.0,
                 restitution: float = 0.2) -> Body:
        if not isinstance(body_id, str) or not body_id.strip():
            raise WorldSimulationError("body_id required")
        if body_id in self.bodies:
            raise WorldSimulationError("duplicate body id")
        mass = _finite(mass_kg, "mass_kg")
        radius = _finite(radius_m, "radius_m")
        if mass <= 0 or radius <= 0:
            raise WorldSimulationError("mass and radius must be positive")
        pos = _vec(position, "position")
        vel = _vec(velocity, "velocity")
        max_force = _finite(max_force_n, "max_force_n")
        drag = _finite(linear_drag, "linear_drag")
        rest = _finite(restitution, "restitution")
        if max_force < 0 or drag < 0 or not (0.0 <= rest <= 1.0):
            raise WorldSimulationError("invalid actuator/drag/restitution parameters")
        if not (radius <= pos[0] <= self.width_m - radius and radius <= pos[1] <= self.height_m - radius):
            raise WorldSimulationError("body position outside world bounds")
        b = Body(body_id, mass, radius, pos, vel, max_force, drag, rest)
        self.bodies[body_id] = b
        return b

    def add_obstacle(self, obstacle_id: str, center: tuple[float, float], radius_m: float) -> Obstacle:
        if not isinstance(obstacle_id, str) or not obstacle_id.strip():
            raise WorldSimulationError("obstacle_id required")
        if obstacle_id in self.obstacles or obstacle_id in self.bodies:
            raise WorldSimulationError("duplicate obstacle id")
        c = _vec(center, "center")
        r = _finite(radius_m, "radius_m")
        if r <= 0:
            raise WorldSimulationError("obstacle radius must be positive")
        if not (r <= c[0] <= self.width_m - r and r <= c[1] <= self.height_m - r):
            raise WorldSimulationError("obstacle outside world bounds")
        o = Obstacle(obstacle_id, c, r)
        self.obstacles[obstacle_id] = o
        return o

    def range_sensor(self, body_id: str, direction_deg: float = 0.0,
                     max_range_m: float = 5.0) -> float:
        """Distance from body surface along a ray to wall/obstacle (clamped to max range)."""
        if body_id not in self.bodies:
            raise WorldSimulationError("unknown body")
        angle = math.radians(_finite(direction_deg, "direction_deg"))
        max_range = _finite(max_range_m, "max_range_m")
        if max_range <= 0:
            raise WorldSimulationError("max_range_m must be positive")
        b = self.bodies[body_id]
        dx, dy = math.cos(angle), math.sin(angle)
        best = max_range
        # Arena walls from body centre, then subtract radius.
        if dx > 0:
            best = min(best, (self.width_m - b.radius_m - b.position[0]) / dx)
        elif dx < 0:
            best = min(best, (b.radius_m - b.position[0]) / dx)
        if dy > 0:
            best = min(best, (self.height_m - b.radius_m - b.position[1]) / dy)
        elif dy < 0:
            best = min(best, (b.radius_m - b.position[1]) / dy)
        # Circular obstacles: ray-circle intersection from centre, surface distance.
        for o in self.obstacles.values():
            ocx = o.center[0] - b.position[0]
            ocy = o.center[1] - b.position[1]
            proj = ocx * dx + ocy * dy
            if proj < 0:
                continue
            perp2 = ocx * ocx + ocy * ocy - proj * proj
            rr = o.radius_m + b.radius_m
            if perp2 <= rr * rr:
                enter = proj - math.sqrt(max(0.0, rr * rr - perp2))
                if enter >= 0:
                    best = min(best, enter)
        return max(0.0, min(max_range, best))

    def read_sensors(self, max_range_m: float = 5.0) -> dict[str, Any]:
        readings = {}
        for bid in sorted(self.bodies):
            b = self.bodies[bid]
            readings[bid] = {
                "position_m": list(b.position), "velocity_m_per_s": list(b.velocity),
                "speed_m_per_s": math.hypot(*b.velocity),
                "contacts": list(b.contacts),
                "range_forward_m": self.range_sensor(bid, 0.0, max_range_m),
                "range_right_m": self.range_sensor(bid, 90.0, max_range_m),
                "range_back_m": self.range_sensor(bid, 180.0, max_range_m),
                "range_left_m": self.range_sensor(bid, 270.0, max_range_m),
            }
        return {"provenance": {"source": "genesis.embodied_world.simulation",
                               "evidenceClass": "simulated", "physicalValidation": False},
                "tick": self.tick, "bodies": readings}

    def step(self, forces: dict[str, tuple[float, float]] | None = None) -> dict[str, Any]:
        forces = forces or {}
        if not isinstance(forces, dict):
            raise WorldSimulationError("forces must be a mapping")
        for bid in forces:
            if bid not in self.bodies:
                raise WorldSimulationError("force for unknown body: " + str(bid))
        for b in self.bodies.values():
            b.contacts = []
        step_events = []
        # Integrate forces with actuator limits.
        for bid in sorted(self.bodies):
            b = self.bodies[bid]
            f = _vec(forces.get(bid, (0.0, 0.0)), "force")
            mag = math.hypot(*f)
            saturated = False
            if mag > b.max_force_n:
                scale = b.max_force_n / mag
                f = (f[0] * scale, f[1] * scale)
                saturated = True
                step_events.append({"event": "actuator_saturated", "body": bid,
                                    "requested_force_n": mag, "applied_force_n": b.max_force_n})
            ax = f[0] / b.mass_kg + self.gravity[0] - b.linear_drag * b.velocity[0]
            ay = f[1] / b.mass_kg + self.gravity[1] - b.linear_drag * b.velocity[1]
            vx = b.velocity[0] + ax * self.dt
            vy = b.velocity[1] + ay * self.dt
            # Actuator energy expenditure: |F| * speed * dt (simulation accounting only).
            self.actuator_energy_j += math.hypot(*f) * math.hypot(vx, vy) * self.dt
            x = b.position[0] + vx * self.dt
            y = b.position[1] + vy * self.dt
            # Wall collisions (inelastic bounce).
            if x - b.radius_m < 0.0:
                x = b.radius_m; vx = abs(vx) * b.restitution; b.contacts.append("wall:left")
                step_events.append({"event": "contact", "body": bid, "with": "wall:left"})
            elif x + b.radius_m > self.width_m:
                x = self.width_m - b.radius_m; vx = -abs(vx) * b.restitution; b.contacts.append("wall:right")
                step_events.append({"event": "contact", "body": bid, "with": "wall:right"})
            if y - b.radius_m < 0.0:
                y = b.radius_m; vy = abs(vy) * b.restitution; b.contacts.append("wall:bottom")
                step_events.append({"event": "contact", "body": bid, "with": "wall:bottom"})
            elif y + b.radius_m > self.height_m:
                y = self.height_m - b.radius_m; vy = -abs(vy) * b.restitution; b.contacts.append("wall:top")
                step_events.append({"event": "contact", "body": bid, "with": "wall:top"})
            b.position = (x, y); b.velocity = (vx, vy)
            if saturated:
                b.contacts.append("actuator:saturated")
        # Static circular obstacle collisions.
        for bid in sorted(self.bodies):
            b = self.bodies[bid]
            for oid in sorted(self.obstacles):
                o = self.obstacles[oid]
                dx = b.position[0] - o.center[0]
                dy = b.position[1] - o.center[1]
                dist = math.hypot(dx, dy)
                minimum = b.radius_m + o.radius_m
                if dist < minimum:
                    nx, ny = (dx / dist, dy / dist) if dist > 1e-12 else (1.0, 0.0)
                    overlap = minimum - dist
                    b.position = (b.position[0] + nx * overlap, b.position[1] + ny * overlap)
                    vn = b.velocity[0] * nx + b.velocity[1] * ny
                    if vn < 0:
                        vx = b.velocity[0] - (1.0 + b.restitution) * vn * nx
                        vy = b.velocity[1] - (1.0 + b.restitution) * vn * ny
                        b.velocity = (vx, vy)
                    b.contacts.append("obstacle:" + oid)
                    step_events.append({"event": "contact", "body": bid, "with": "obstacle:" + oid})
        # Dynamic body-body collisions (equal restitution average impulse).
        ids = sorted(self.bodies)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, c = self.bodies[ids[i]], self.bodies[ids[j]]
                dx = c.position[0] - a.position[0]
                dy = c.position[1] - a.position[1]
                dist = math.hypot(dx, dy)
                minimum = a.radius_m + c.radius_m
                if dist < minimum:
                    nx, ny = (dx / dist, dy / dist) if dist > 1e-12 else (1.0, 0.0)
                    overlap = minimum - dist
                    total_inv = 1.0 / a.mass_kg + 1.0 / c.mass_kg
                    a.position = (a.position[0] - nx * overlap * (1.0 / a.mass_kg) / total_inv,
                                  a.position[1] - ny * overlap * (1.0 / a.mass_kg) / total_inv)
                    c.position = (c.position[0] + nx * overlap * (1.0 / c.mass_kg) / total_inv,
                                  c.position[1] + ny * overlap * (1.0 / c.mass_kg) / total_inv)
                    rvx = c.velocity[0] - a.velocity[0]
                    rvy = c.velocity[1] - a.velocity[1]
                    vn = rvx * nx + rvy * ny
                    if vn < 0:
                        e = (a.restitution + c.restitution) / 2.0
                        jimp = -(1.0 + e) * vn / total_inv
                        a.velocity = (a.velocity[0] - jimp * nx / a.mass_kg,
                                      a.velocity[1] - jimp * ny / a.mass_kg)
                        c.velocity = (c.velocity[0] + jimp * nx / c.mass_kg,
                                      c.velocity[1] + jimp * ny / c.mass_kg)
                    tag_a, tag_c = "body:" + c.body_id, "body:" + a.body_id
                    a.contacts.append(tag_a); c.contacts.append(tag_c)
                    step_events.append({"event": "contact", "body": a.body_id, "with": tag_a})
        self.tick += 1
        self.events.extend(step_events)
        return {"tick": self.tick, "events": step_events,
                "actuator_energy_j": self.actuator_energy_j}

    def snapshot(self) -> dict[str, Any]:
        data = {
            "schema": "genesis.embodied_world/v1",
            "tick": self.tick, "width_m": self.width_m, "height_m": self.height_m,
            "dt": self.dt, "gravity": list(self.gravity),
            "actuator_energy_j": self.actuator_energy_j,
            "bodies": [self.bodies[k].to_dict() for k in sorted(self.bodies)],
            "obstacles": [self.obstacles[k].to_dict() for k in sorted(self.obstacles)],
            "events": list(self.events),
        }
        data["digest_sha256"] = hashlib.sha256(_canonical(data)).hexdigest()
        return data

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "EmbodiedWorld":
        if not isinstance(data, dict) or data.get("schema") != "genesis.embodied_world/v1":
            raise WorldSimulationError("invalid embodied-world snapshot schema")
        expected = data.get("digest_sha256")
        body = {k: v for k, v in data.items() if k != "digest_sha256"}
        if expected != hashlib.sha256(_canonical(body)).hexdigest():
            raise WorldSimulationError("snapshot digest mismatch")
        w = cls(data["width_m"], data["height_m"], dt=data["dt"], gravity=tuple(data["gravity"]))
        w.tick = int(data["tick"]); w.actuator_energy_j = float(data["actuator_energy_j"])
        w.events = copy.deepcopy(data["events"])
        for o in data.get("obstacles", []):
            w.add_obstacle(o["obstacle_id"], tuple(o["center"]), o["radius_m"])
        for b in data.get("bodies", []):
            body_obj = w.add_body(b["body_id"], b["mass_kg"], b["radius_m"], tuple(b["position"]),
                                  tuple(b["velocity"]), max_force_n=b["max_force_n"],
                                  linear_drag=b["linear_drag"], restitution=b["restitution"])
            body_obj.contacts = list(b.get("contacts", []))
        return w
