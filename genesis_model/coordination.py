"""Multi-agent coordination primitives: registry, task auction, votes, deadlock, reputation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentCard:
    agent_id: str
    capabilities: set[str]
    reputation: float = 0.5
    active: bool = True


class SpecialistRegistry:
    def __init__(self):
        self.agents: dict[str, AgentCard] = {}

    def register(self, agent_id: str, capabilities: list[str], reputation: float = 0.5) -> AgentCard:
        if not agent_id or agent_id in self.agents:
            raise ValueError("invalid or duplicate agent id")
        card = AgentCard(agent_id, set(capabilities), float(reputation))
        self.agents[agent_id] = card
        return card

    def discover(self, capability: str) -> list[AgentCard]:
        return sorted((a for a in self.agents.values() if a.active and capability in a.capabilities),
                      key=lambda a: (-a.reputation, a.agent_id))

    def revoke(self, agent_id: str) -> None:
        self.agents[agent_id].active = False

    def update_reputation(self, agent_id: str, verified_success: bool, weight: float = 0.2) -> float:
        a = self.agents[agent_id]
        target = 1.0 if verified_success else 0.0
        a.reputation = max(0.0, min(1.0, (1 - weight) * a.reputation + weight * target))
        return a.reputation


class TaskAuction:
    """Sealed-bid task allocation with capability gate and bounded score."""

    def __init__(self, registry: SpecialistRegistry):
        self.registry = registry

    def run(self, capability: str, bids: dict[str, float], max_price: float | None = None) -> dict[str, Any]:
        eligible = {a.agent_id for a in self.registry.discover(capability)}
        valid = {}
        for aid, bid in bids.items():
            if aid not in eligible:
                continue
            if bid < 0 or (max_price is not None and bid > max_price):
                continue
            rep = self.registry.agents[aid].reputation
            valid[aid] = (rep / (1.0 + bid), bid, rep)
        if not valid:
            return {"status": "no_bid", "winner": None}
        winner = sorted(valid.items(), key=lambda kv: (-kv[1][0], kv[1][1], kv[0]))[0][0]
        return {"status": "awarded", "winner": winner, "score": valid[winner][0], "eligible": sorted(eligible)}


class Consensus:
    """Weighted deterministic vote; returns explicit quorum/failure, ties refuse."""

    def __init__(self, registry: SpecialistRegistry | None = None):
        self.registry = registry

    def vote(self, proposal_id: str, votes: dict[str, str], options: list[str], quorum: float = 0.5) -> dict[str, Any]:
        if not votes or quorum <= 0 or quorum > 1:
            return {"proposal": proposal_id, "status": "invalid"}
        totals = {o: 0.0 for o in options}
        for aid, choice in votes.items():
            if choice not in totals:
                continue
            w = self.registry.agents[aid].reputation if (self.registry and aid in self.registry.agents) else 1.0
            totals[choice] += w
        total = sum(totals.values())
        if total <= 0:
            return {"proposal": proposal_id, "status": "no_votes"}
        ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
        if ranked[0][1] == ranked[1][1] if len(ranked) > 1 else False:
            return {"proposal": proposal_id, "status": "tie", "totals": totals}
        winner, w = ranked[0]
        approved = (w / total) >= quorum
        return {"proposal": proposal_id, "status": "accepted" if approved else "rejected",
                "winner": winner if approved else None, "share": w / total, "totals": totals}


def detect_deadlock(wait_for: dict[str, str]) -> list[str]:
    """Return one cycle path if agents wait on each other, else []."""
    state: dict[str, int] = {}
    path: list[str] = []

    def visit(node: str) -> list[str]:
        if state.get(node) == 1:
            idx = path.index(node)
            return path[idx:] + [node]
        if state.get(node) == 2:
            return []
        state[node] = 1; path.append(node)
        nxt = wait_for.get(node)
        if nxt is not None:
            found = visit(nxt)
            if found:
                return found
        path.pop(); state[node] = 2
        return []

    for node in sorted(wait_for):
        found = visit(node)
        if found:
            return found
    return []


@dataclass
class ArbitrationResult:
    winner: str
    reason: str
    rejected: list[str] = field(default_factory=list)


def arbitrate_conflict(claims: dict[str, tuple[bool, float]]) -> ArbitrationResult:
    """claims: agent -> (verified, confidence). Verified claims outrank unverified."""
    if not claims:
        raise ValueError("no claims")
    ranked = sorted(claims.items(), key=lambda kv: (not kv[1][0], -kv[1][1], kv[0]))
    winner = ranked[0][0]
    return ArbitrationResult(winner, "verified+predictable" if ranked[0][1][0] else "unverified", [a for a, _ in ranked[1:]])


__all__ = ["AgentCard", "SpecialistRegistry", "TaskAuction", "Consensus", "detect_deadlock",
           "ArbitrationResult", "arbitrate_conflict"]
