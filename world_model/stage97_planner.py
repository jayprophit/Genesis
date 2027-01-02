"""Bounded model-predictive action proposals over Stage 96 spatial beliefs.

This planner is a small synthetic-grid experiment, not a general JEPA planner,
robot controller, or authorization to execute actions.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

from . import jepa
from .stage96_memory import GRID

MAX_HORIZON = 10
_GOAL_DISTANCE_COST = 1.0
_STEP_COST = 1.0


def _grid_state(value: Any, label: str) -> tuple[int, int]:
    if (not isinstance(value, (tuple, list)) or len(value) != 2
            or any(type(coord) is not int or not 0 <= coord < GRID for coord in value)):
        raise ValueError(f"{label} must be a pair of integer grid coordinates")
    return value[0], value[1]


def _transition(predictor, state: tuple[int, int], action: int):
    predicted = _grid_state(predictor.predict(state, action), "predicted state")
    expected_move = jepa.grid_step(state, action, GRID)
    if predicted not in {state, expected_move}:
        raise ValueError("predicted state must be the current cell or the action's adjacent cell")
    distribution = predictor.predict_distribution(state, action)
    if not isinstance(distribution, dict) or set(distribution) != {"stay", "move"}:
        raise ValueError("predict_distribution must return stay and move probabilities")
    probabilities = (distribution["stay"], distribution["move"])
    if any(type(p) not in (int, float) or not math.isfinite(p) or not 0 <= p <= 1
           for p in probabilities):
        raise ValueError("transition probabilities must be finite values between 0 and 1")
    stay_probability, move_probability = probabilities
    if not math.isclose(stay_probability + move_probability, 1.0, abs_tol=1e-9):
        raise ValueError("stay and move probabilities must sum to 1")
    if predicted == state:
        if move_probability != 0:
            raise ValueError("predictor move probability conflicts with predicted state")
        return ((state, 1.0),), stay_probability
    if move_probability == 0:
        raise ValueError("predictor move probability conflicts with predicted state")
    branches = []
    if stay_probability:
        branches.append((state, stay_probability))
    if move_probability:
        branches.append((predicted, move_probability))
    return tuple(branches), stay_probability


def plan_actions(
    predictor,
    start,
    goal,
    *,
    horizon: int = 6,
    risk_weight: float = 2.0,
) -> dict:
    """Return a bounded action proposal minimizing expected grid cost.

    The planner never executes actions or updates predictor memory. Its path is
    the most-likely branch; per-first-action expected costs retain the
    predictor's stay/move uncertainty.
    """
    start = _grid_state(start, "start")
    goal = _grid_state(goal, "goal")
    if type(horizon) is not int or not 1 <= horizon <= MAX_HORIZON:
        raise ValueError(f"horizon must be an integer from 1 to {MAX_HORIZON}")
    if (type(risk_weight) not in (int, float) or not math.isfinite(risk_weight)
            or risk_weight < 0):
        raise ValueError("risk_weight must be a finite non-negative number")
    if not callable(getattr(predictor, "predict", None)) or not callable(
        getattr(predictor, "predict_distribution", None)
    ):
        raise TypeError("predictor must provide predict and predict_distribution")

    @lru_cache(maxsize=None)
    def value(state: tuple[int, int], remaining: int) -> float:
        if state == goal or remaining == 0:
            return _GOAL_DISTANCE_COST * (
                abs(state[0] - goal[0]) + abs(state[1] - goal[1])
            )
        return min(action_value(state, action, remaining) for action in range(jepa.ACTION_COUNT))

    def action_value(state: tuple[int, int], action: int, remaining: int) -> float:
        branches, stay_probability = _transition(predictor, state, action)
        expected_future = sum(
            probability * value(next_state, remaining - 1)
            for next_state, probability in branches
        )
        return _STEP_COST + risk_weight * stay_probability + expected_future

    action_scores = []
    if start != goal:
        for action in range(jepa.ACTION_COUNT):
            branches, stay_probability = _transition(predictor, start, action)
            action_scores.append({
                "action": action,
                "expected_cost": action_value(start, action, horizon),
                "stay_probability": stay_probability,
                "predicted_states": [
                    {"state": list(state), "probability": probability}
                    for state, probability in branches
                ],
            })
        best_first = min(action_scores, key=lambda score: (score["expected_cost"], score["action"]))
        selected_action = best_first["action"]
        expected_cost = best_first["expected_cost"]
    else:
        selected_action = None
        expected_cost = 0.0

    actions = []
    modal_path = [list(start)]
    state = start
    for remaining in range(horizon, 0, -1):
        if state == goal:
            break
        action = min(
            range(jepa.ACTION_COUNT),
            key=lambda candidate: (action_value(state, candidate, remaining), candidate),
        )
        branches, _ = _transition(predictor, state, action)
        next_state, _ = max(
            branches,
            key=lambda branch: (branch[1], tuple(-coord for coord in branch[0])),
        )
        actions.append(action)
        state = next_state
        modal_path.append(list(state))

    return {
        "schema": "genesis.world-model.stage97-plan/v1",
        "start": list(start),
        "goal": list(goal),
        "horizon": horizon,
        "risk_weight": float(risk_weight),
        "action": selected_action,
        "actions": actions,
        "modal_path": modal_path,
        "expected_cost": expected_cost,
        "action_scores": action_scores,
        "executed": False,
        "limitations": [
            "5x5 synthetic grid only",
            "binary stay/move transition belief; no learned calibrated dynamics guarantee",
            "modal path is not a guaranteed trajectory",
            "proposal only; no action execution or safety authorization",
        ],
    }
