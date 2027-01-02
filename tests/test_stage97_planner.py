import unittest

from world_model.stage96_memory import SpatialBeliefPredictor
from world_model.stage97_planner import plan_actions


class Stage97PlannerTests(unittest.TestCase):
    def test_planner_routes_around_observed_block_and_does_not_execute(self):
        predictor = SpatialBeliefPredictor(None)
        predictor.observe((0, 0), 0, (0, 0))
        blocked_before = set(predictor.blocked)
        free_before = set(predictor.free)

        plan = plan_actions(predictor, (0, 0), (2, 0), horizon=5)

        self.assertNotEqual(plan["action"], 0)
        self.assertEqual(plan["modal_path"][0], [0, 0])
        self.assertEqual(predictor.blocked, blocked_before)
        self.assertEqual(predictor.free, free_before)
        self.assertFalse(plan["executed"])
        self.assertEqual(len(plan["action_scores"]), 4)
        self.assertEqual(plan["action_scores"][0]["stay_probability"], 1.0)

    def test_planner_prefers_direct_action_for_known_clear_goal(self):
        predictor = SpatialBeliefPredictor(None)
        predictor.observe((0, 0), 1, (1, 0))

        plan = plan_actions(predictor, (0, 0), (2, 0), horizon=4)

        self.assertEqual(plan["action"], 1)
        self.assertEqual(plan["actions"][0], 1)
        self.assertEqual(plan["modal_path"][1], [1, 0])

    def test_planner_validates_horizon_probability_and_grid_state(self):
        predictor = SpatialBeliefPredictor(None)
        for horizon in (0, 11, True, 1.5):
            with self.subTest(horizon=horizon), self.assertRaises(ValueError):
                plan_actions(predictor, (0, 0), (1, 1), horizon=horizon)
        with self.assertRaises(ValueError):
            plan_actions(predictor, (5, 0), (1, 1))

        class InvalidBelief:
            def predict(self, state, action):
                return (state[0], state[1] + 1)

            def predict_distribution(self, state, action):
                return {"stay": 0.4, "move": 0.4}

        with self.assertRaisesRegex(ValueError, "sum to 1"):
            plan_actions(InvalidBelief(), (0, 0), (2, 0), horizon=2)

        class TeleportingPredictor:
            def predict(self, state, action):
                return (4, 4)

            def predict_distribution(self, state, action):
                return {"stay": 0.0, "move": 1.0}

        with self.assertRaisesRegex(ValueError, "adjacent cell"):
            plan_actions(TeleportingPredictor(), (0, 0), (2, 0), horizon=2)

    def test_planner_returns_no_action_when_already_at_goal(self):
        plan = plan_actions(SpatialBeliefPredictor(None), (1, 1), (1, 1))
        self.assertIsNone(plan["action"])
        self.assertEqual(plan["actions"], [])
        self.assertEqual(plan["modal_path"], [[1, 1]])
        self.assertEqual(plan["expected_cost"], 0)


if __name__ == "__main__":
    unittest.main()
