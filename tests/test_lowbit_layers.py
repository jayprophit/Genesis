import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model import lowbit_layers as ll


class LowBitLayerTests(unittest.TestCase):
    def test_ternary_absmean_quantisation(self):
        w = [0.4, -0.1, 0.9, -0.5]
        q, scale = ll.quantize_ternary(w)
        self.assertAlmostEqual(scale, 0.475)
        self.assertEqual(q, [1, 0, 1, -1])
        dq = ll.dequantize_ternary(q, scale)
        self.assertAlmostEqual(dq[0], 0.475)
        self.assertLess(ll.quantisation_error(w, "ternary"), 0.5)

    def test_binary_and_four_bit(self):
        q, s = ll.quantize_binary([0.5, -0.2, 0.0])
        self.assertEqual(q, [1, -1, 1])
        q4, s4 = ll.quantize_four_bit([0.0, 1.0, -1.0], 7)
        self.assertEqual(q4, [0, 7, -7])
        self.assertAlmostEqual(s4, 1 / 7)
        with self.assertRaises(ValueError):
            ll.quantize_ternary([])
        with self.assertRaises(ValueError):
            ll.quantize_four_bit([1.0], 0)

    def test_ste_metadata_and_packed_sizes(self):
        w = [0.1 * (i % 7 - 3) for i in range(1, 101)]
        for kind in ("ternary", "binary", "four_bit"):
            out = ll.ste_forward(w, kind)
            self.assertEqual(len(out["dequantized"]), len(w))
            self.assertIn("ste_gradient", out)
            size = ll.packed_size(w, kind)
            self.assertGreater(size["bits_per_weight"], 0)
        self.assertGreater(ll.packed_size(w, "pattern")["bytes"], 0)

    def test_deterministic_and_invalid(self):
        w = [0.3, -0.7, 0.2, 0.9]
        self.assertEqual(ll.ste_forward(w, "ternary"), ll.ste_forward(w, "ternary"))
        with self.assertRaises(ValueError):
            ll.ste_forward(w, "made-up")
        with self.assertRaises(ValueError):
            ll.quantize_ternary([float("nan")])


if __name__ == "__main__":
    unittest.main()
