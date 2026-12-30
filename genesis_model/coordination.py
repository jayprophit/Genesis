"""Multi-agent coordination primitives: registry, task auction, votes, deadlock, reputation."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
from typing import Any


def _finite(value, *, low=0.0, high=None):
    if type(value) not in (int, float) or not math.isfinite(value) or value < low or (high is not None and value > high):
        raise ValueError("invalid bounded numeric value")
    return float(value)


@dataclass(frozen=True)
class AgentCard:
    agent_id: str
    capabilities: frozenset[str]
    reputation: float = 0.5
    active: bool = True


class SpecialistRegistry:
    """Local registry; trusted callers grant eligibility, not remote authentication."""
    def __init__(self):
        self._agents: dict[str, AgentCard] = {}

    @property
    def agents(self) -> dict[str, AgentCard]:
        return dict(self._agents)

    def register(self, agent_id: str, capabilities: list[str], reputation: float = 0.5) -> AgentCard:
        if not isinstance(agent_id, str) or not agent_id.strip() or agent_id in self._agents:
            raise ValueError("invalid or duplicate agent id")
        if (not isinstance(capabilities, list) or not all(isinstance(x, str) and x.strip() for x in capabilities)
                or len(set(capabilities)) != len(capabilities)):
            raise ValueError("capabilities must be a unique string list")
        card = AgentCard(agent_id, frozenset(capabilities), _finite(reputation, high=1.0))
        self._agents[agent_id] = card
        return card

    def discover(self, capability: str) -> list[AgentCard]:
        if not isinstance(capability, str) or not capability.strip():
            raise ValueError("capability required")
        return sorted((a for a in self._agents.values() if a.active and capability in a.capabilities),
                      key=lambda a: (-a.reputation, a.agent_id))

    def revoke(self, agent_id: str) -> None:
        if agent_id not in self._agents:
            raise ValueError("unknown agent")
        self._agents[agent_id] = replace(self._agents[agent_id], active=False)

    def update_reputation(self, agent_id: str, verified_success: bool, weight: float = 0.2) -> float:
        # The evidence verdict is supplied by the trusted local caller. This
        # calculation does not independently prove the verdict.
        a = self._agents.get(agent_id)
        if a is None or not a.active or type(verified_success) is not bool:
            raise ValueError("active agent and boolean evidence verdict required")
        weight = _finite(weight, high=1.0)
        value = (1 - weight) * a.reputation + weight * (1.0 if verified_success else 0.0)
        self._agents[agent_id] = replace(a, reputation=value)
        return value


class TaskAuction:
    """Local toy task allocation scores: no financial execution or real bids."""
    def __init__(self, registry: SpecialistRegistry):
        self.registry = registry

    def run(self, capability: str, bids: dict[str, float], max_price: float | None = None) -> dict[str, Any]:
        if not isinstance(bids, dict):
            raise ValueError("bids must be a mapping")
        limit = _finite(max_price) if max_price is not None else None
        eligible = {a.agent_id: a for a in self.registry.discover(capability)}
        valid = {}
        for aid, bid in bids.items():
            if aid not in eligible:
                continue
            try:
                bid = _finite(bid)
            except ValueError:
                continue
            if limit is not None and bid > limit:
                continue
            rep = eligible[aid].reputation
            valid[aid] = (rep / (1.0 + bid), bid, rep)
        if not valid:
            return {"status": "no_bid", "winner": None}
        winner = sorted(valid.items(), key=lambda kv: (-kv[1][0], kv[1][1], kv[0]))[0][0]
        return {"status": "awarded", "winner": winner, "score": valid[winner][0], "eligible": sorted(eligible)}


class Consensus:
    """Weighted local opinion share, NOT evidence of truth or remote consensus."""
    def __init__(self, registry: SpecialistRegistry | None = None):
        self.registry = registry

    def vote(self, proposal_id: str, votes: dict[str, str], options: list[str], quorum: float = 0.5) -> dict[str, Any]:
        basis = "local_registry_eligibility" if self.registry is not None else "unregistered_local_fixture"
        out = {"proposal": proposal_id, "truth_verified": False, "trust_basis": basis,
               "threshold_basis": "share_of_eligible_submitted_weight"}
        try:
            quorum = _finite(quorum, high=1.0)
        except ValueError:
            return dict(out, status="invalid")
        if (not isinstance(proposal_id, str) or not proposal_id.strip() or not isinstance(votes, dict) or not votes
                or not isinstance(options, list) or not options
                or not all(isinstance(o, str) and o.strip() for o in options)
                or len(set(options)) != len(options) or quorum <= 0
                or not all(isinstance(a, str) and a.strip() and isinstance(c, str) for a, c in votes.items())):
            return dict(out, status="invalid")
        totals = {o: 0.0 for o in options}
        eligible, excluded = {}, {}
        cards = self.registry.agents if self.registry is not None else None
        for aid, choice in sorted(votes.items()):
            if cards is not None and aid not in cards:
                excluded[aid] = "unregistered"
                continue
            if cards is not None and not cards[aid].active:
                excluded[aid] = "inactive"
                continue
            if choice not in totals:
                excluded[aid] = "invalid_option"
                continue
            w = cards[aid].reputation if cards is not None else 1.0
            eligible[aid] = choice
            totals[choice] += w
        out.update(totals=totals, eligible_votes=eligible, excluded_voters=excluded)
        total = sum(totals.values())
        if total <= 0:
            return dict(out, status="no_votes")
        ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
        if len(ranked) > 1 and math.isclose(ranked[0][1], ranked[1][1], rel_tol=1e-12, abs_tol=1e-12):
            return dict(out, status="tie", winner=None, dissent=eligible)
        winner, w = ranked[0]
        approved = (w / total) >= quorum
        return dict(out, status="accepted" if approved else "rejected",
                    winner=winner if approved else None, share=w / total,
                    dissent={a: c for a, c in eligible.items() if c != winner})


def detect_deadlock(wait_for: dict[str, str]) -> list[str]:
    """Return one deterministic cycle in a declared local wait-for graph.

    A target without an outgoing edge is terminal. This is graph analysis,
    not a live observation of remote worker state or permission to intervene.
    """
    def named(value):
        return type(value) is str and bool(value.strip()) and value == value.strip()

    if type(wait_for) is not dict or not all(named(k) and named(v) for k, v in wait_for.items()):
        raise ValueError("wait-for graph requires nonempty canonical string endpoints")
    # Copy the topology and use iterative traversal: a long legitimate chain
    # must not fail due to the host Python recursion limit.
    graph = dict(wait_for)
    finished = set()
    for start in sorted(graph):
        if start in finished:
            continue
        path = []
        positions = {}
        node = start
        while node in graph and node not in finished:
            if node in positions:
                return path[positions[node]:] + [node]
            positions[node] = len(path)
            path.append(node)
            node = graph[node]
        finished.update(path)
    return []


@dataclass
class ArbitrationResult:
    winner: str
    reason: str
    rejected: list[str] = field(default_factory=list)
    truth_verified: bool = False


def arbitrate_conflict(claims: dict[str, tuple[bool, float]]) -> ArbitrationResult:
    """claims: agent -> (verified, confidence). Verified claims outrank unverified."""
    if not isinstance(claims, dict) or not claims:
        raise ValueError("no claims")
    for aid, claim in claims.items():
        if (not isinstance(aid, str) or not aid or not isinstance(claim, (tuple, list))
                or len(claim) != 2 or type(claim[0]) is not bool):
            raise ValueError("claim requires explicit boolean verification flag and confidence")
        _finite(claim[1], high=1.0)
    ranked = sorted(claims.items(), key=lambda kv: (not kv[1][0], -kv[1][1], kv[0]))
    winner = ranked[0][0]
    return ArbitrationResult(winner, "caller-verified-flag-ranked" if ranked[0][1][0] else "unverified", [a for a, _ in ranked[1:]])


__all__ = ["AgentCard", "SpecialistRegistry", "TaskAuction", "Consensus", "detect_deadlock",
           "ArbitrationResult", "arbitrate_conflict"]
