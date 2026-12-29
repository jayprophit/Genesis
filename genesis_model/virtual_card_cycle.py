"""Benign digital-card perception/action trace; no device or robotics interface.

The fixture works entirely on three labels in memory. It is a bounded functional
analogue for audit trails and prediction-vs-observation separation, not physical
sensing, motion control, biological learning, or production authorisation.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from genesis_model.agent_approval import AgentApprovalHook

CARDS = ("blue", "green", "red")
ACTIONS = ("noop",) + tuple("toggle_" + card for card in CARDS)
CAPABILITY = "virtual_card_selection"
MAX_TICKS = 256
EVENT_ORDER = ("observation", "decision", "command_copy", "prediction",
               "virtual_action", "observation_after", "feedback")


@dataclass(frozen=True)
class CardObservation:
    step_id: int
    body_id: str
    phase: str
    selected: tuple[str, ...]
    source: str = "simulated_card_state"


@dataclass(frozen=True)
class CommandCopy:
    step_id: int
    body_id: str
    action: str
    approval_request_id: str


@dataclass(frozen=True)
class CardPrediction:
    step_id: int
    body_id: str
    predicted_selected: tuple[str, ...]
    origin: str = "predicted_self_generated"


@dataclass(frozen=True)
class CardFeedback:
    step_id: int
    body_id: str
    signed_count_error: int
    units: str = "selected_cards"


@dataclass(frozen=True)
class CardTick:
    observation: CardObservation
    decision: str
    command_copy: CommandCopy
    prediction: CardPrediction
    applied_selected: tuple[str, ...]
    external_card: str | None
    observation_after: CardObservation
    feedback: CardFeedback
    event_order: tuple[str, ...] = EVENT_ORDER


def _cards(value):
    if (not isinstance(value, tuple) or not all(type(x) is str and x in CARDS for x in value)
            or value != tuple(sorted(set(value)))):
        raise ValueError("canonical virtual card set required")
    return value


def _toggle(cards: tuple[str, ...], card: str) -> tuple[str, ...]:
    return tuple(sorted(set(cards) ^ {card}))


def compare_card_feedback(prediction: CardPrediction, observed: CardObservation) -> CardFeedback:
    """Compare matching tagged simulated records, never a missing or stale observation."""
    if (type(prediction) is not CardPrediction or type(observed) is not CardObservation
            or prediction.origin != "predicted_self_generated"
            or observed.source != "simulated_card_state" or observed.phase != "after"
            or type(prediction.step_id) is not int or prediction.step_id < 1
            or type(observed.step_id) is not int or observed.step_id != prediction.step_id
            or not isinstance(prediction.body_id, str) or not prediction.body_id
            or observed.body_id != prediction.body_id):
        raise ValueError("matching post-action virtual observation required")
    predicted, actual = _cards(prediction.predicted_selected), _cards(observed.selected)
    return CardFeedback(prediction.step_id, prediction.body_id, len(actual) - len(predicted))


class VirtualCardCycle:
    """Record a bounded, deterministic card-toggle interaction under local policy."""

    def __init__(self, hook: AgentApprovalHook, agent_id: str, body_id: str,
                 selected: tuple[str, ...] = (), *, max_ticks: int = MAX_TICKS):
        if type(hook) is not AgentApprovalHook or agent_id not in hook.agents:
            raise ValueError("registered local agent required")
        if not isinstance(body_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", body_id):
            raise ValueError("canonical virtual body identity required")
        if type(max_ticks) is not int or not 1 <= max_ticks <= MAX_TICKS:
            raise ValueError("virtual tick budget out of bounds")
        self._hook, self._agent_id, self._body_id = hook, agent_id, body_id
        self._selected = _cards(selected)
        self._max_ticks = max_ticks
        self._history: list[CardTick] = []

    @property
    def selected(self) -> tuple[str, ...]:
        return self._selected

    @property
    def history(self) -> tuple[CardTick, ...]:
        return tuple(self._history)

    def step(self, action: str, *, external_card: str | None = None) -> CardTick:
        if len(self._history) >= self._max_ticks:
            raise ValueError("virtual tick budget exhausted")
        if type(action) is not str or action not in ACTIONS:
            raise ValueError("unsupported virtual card action")
        if external_card is not None and (type(external_card) is not str or external_card not in CARDS):
            raise ValueError("unsupported virtual fixture event")
        step_id = len(self._history) + 1
        before = CardObservation(step_id, self._body_id, "before", self._selected)
        # Explicit capability checked before the immutable command is recorded
        # and before simulated state changes. No generic action callback.
        req = self._hook.request(self._agent_id, "virtual_card." + action, "low", CAPABILITY)
        verdict = self._hook.evaluate(req.request_id)
        if verdict.get("allowed") is not True:
            raise PermissionError("virtual card permission denied")
        command = CommandCopy(step_id, self._body_id, action, req.request_id)
        anticipated = (before.selected if command.action == "noop"
                       else _toggle(before.selected, command.action.removeprefix("toggle_")))
        prediction = CardPrediction(step_id, self._body_id, anticipated)

        # Apply the authorized command to the toy state independently; external
        # fixture event is not attributed to the original command.
        applied = (self._selected if command.action == "noop"
                   else _toggle(self._selected, command.action.removeprefix("toggle_")))
        actual = applied if external_card is None else _toggle(applied, external_card)
        after = CardObservation(step_id, self._body_id, "after", actual)
        feedback = compare_card_feedback(prediction, after)
        record = CardTick(before, action, command, prediction, applied, external_card, after, feedback)
        self._selected = actual
        self._history.append(record)
        return record
