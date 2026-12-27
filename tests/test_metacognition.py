import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model import metacognition as mc


class MetacognitionTests(unittest.TestCase):
    def test_calibration_metrics(self):
        preds = [(0.9, True), (0.8, False), (0.1, False), (0.2, True)]
        self.assertAlmostEqual(mc.brier_score(preds), (0.01 + 0.64 + 0.01 + 0.64) / 4)
        self.assertGreaterEqual(mc.expected_calibration_error(preds), 0.0)
        self.assertLessEqual(mc.expected_calibration_error(preds), 1.0)
        with self.assertRaises(ValueError):
            mc.expected_calibration_error([(1.2, True)])

    def test_abstention(self):
        self.assertTrue(mc.should_abstain(0.5))
        self.assertFalse(mc.should_abstain(0.7, 0.7))
        with self.assertRaises(ValueError):
            mc.should_abstain(2)

    def test_active_learning_selects_uncertain(self):
        items = [{"id": "a", "confidence": 0.99}, {"id": "b", "confidence": 0.51}, {"id": "c", "confidence": 0.2}]
        self.assertEqual(mc.select_active_learning(items, 2), ["b", "c"])

    def test_contradiction_detection(self):
        claims = [
            {"id": "1", "subject": "water", "predicate": "boiling_point", "value": "100C"},
            {"id": "2", "subject": "water", "predicate": "boiling_point", "value": "90C"},
            {"id": "3", "subject": "iron", "predicate": "symbol", "value": "Fe"},
        ]
        out = mc.detect_contradictions(claims)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["values"], ["100C", "90C"])

    def test_reflection_log_and_overconfidence(self):
        log = mc.ReflectionLog()
        log.add("answer", 0.95, False, "guess")
        log.add("answer2", 0.9, False, "")
        s = log.summary()
        self.assertEqual(s["count"], 2)
        self.assertEqual(s["accuracy"], 0.0)
        issues = log.adversarial_review()
        self.assertTrue(any("overconfidence" in x for x in issues))
        self.assertTrue(any("notes" in x for x in issues))


if __name__ == "__main__":
    unittest.main()
