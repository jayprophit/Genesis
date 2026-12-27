import random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model import lowbit_codec as lb


class LowBitCodecTests(unittest.TestCase):
    def test_ternary_roundtrip_and_ratio(self):
        rng = random.Random(1)
        vals = [rng.choice((-1, 0, 1)) for _ in range(1000)]
        data = lb.TernaryCodec.pack(vals)
        self.assertEqual(lb.TernaryCodec.unpack(data), vals)
        ratio = lb.measured_bits_per_weight(data, len(vals))
        self.assertGreater(ratio, 1.6)
        self.assertLess(ratio, 1.7)  # 1.6 payload + 7-byte header overhead

    def test_binary_and_fourbit_roundtrip(self):
        vals = [1, -1, -1, 1] * 50
        self.assertEqual(lb.BinaryCodec.unpack(lb.BinaryCodec.pack(vals)), vals)
        self.assertLess(lb.measured_bits_per_weight(lb.BinaryCodec.pack(vals), len(vals)), 1.35)
        four = list(range(16)) * 10
        self.assertEqual(lb.FourBitCodec.unpack(lb.FourBitCodec.pack(four)), four)

    def test_pattern_codec_roundtrip_with_overhead(self):
        rng = random.Random(2)
        vals = [rng.choice((-1, 0, 1)) for _ in range(500)]
        codec = lb.PatternCodec(block_size=4, codebook_size=15)
        data, cb = codec.encode(vals)
        self.assertEqual(codec.decode(data), vals)
        self.assertGreater(lb.measured_bits_per_weight(data, len(vals)), 0)
        self.assertLessEqual(len(cb), 15)

    def test_pattern_codec_profits_on_repetitive_data(self):
        vals = ([1, 0, -1, 0, 1, 1, 0, -1] * 100) + [1, 0, 1, 0] * 25
        codec = lb.PatternCodec(block_size=4, codebook_size=15)
        data, _ = codec.encode(vals)
        self.assertEqual(codec.decode(data), vals)
        self.assertLess(lb.measured_bits_per_weight(data, len(vals)), 1.5)

    def test_benchmark_synthetic_is_lossless_and_deterministic(self):
        a = lb.benchmark_synthetic(2000, seed=3)
        b = lb.benchmark_synthetic(2000, seed=3)
        self.assertEqual(a, b)
        for name, r in a["results"].items():
            self.assertTrue(r["lossless"], name)


if __name__ == "__main__":
    unittest.main()
