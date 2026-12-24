"""The crank-order reader finds shaft speed and tells four cylinders from six."""
from pathlib import Path
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sound_orders

RATE = 16000


def engine(rpm, lines, seconds=4):
    t = np.arange(seconds * RATE) / RATE
    noise = np.random.default_rng(1).normal(0, .002, len(t))
    return noise + sum(a * np.sin(2 * np.pi * order * rpm / 60 * t + order) for order, a in lines.items())


class Orders(unittest.TestCase):
    def test_four_cylinders_with_a_three_blade_propeller(self):
        x = engine(2700, {2: .1, 3: .2, 4: .1, 4.5: .03, 6: .05})
        result = sound_orders.measure(x, RATE, 2300, 2900)
        self.assertAlmostEqual(result["rpm"], 2700, delta=3)
        orders = result["orders"]
        self.assertAlmostEqual(orders["3.0"] - orders["2.0"], 6, delta=.7)
        self.assertAlmostEqual(orders["4.5"] - orders["2.0"], -10.5, delta=1.3)  # between two bins
        self.assertLess(orders["5.0"], -30)

    def test_six_cylinders_have_no_order_two(self):
        orders = sound_orders.measure(engine(2500, {3: .2, 6: .1, 9: .05}), RATE, 2200, 2800)["orders"]
        self.assertLess(orders["2.0"], orders["3.0"] - 25)

    def test_reads_a_stereo_file_and_refuses_a_short_one(self):
        x = engine(1000, {2: .2})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.wav"
            with wave.open(str(path), "wb") as file:
                file.setnchannels(2)
                file.setsampwidth(2)
                file.setframerate(RATE)
                file.writeframes((np.repeat(x, 2) * 32767).astype("<i2").tobytes())
            y, rate = sound_orders.read(path)
        self.assertEqual(rate, RATE)
        self.assertLess(np.abs(y - x).max(), 1e-3)
        with self.assertRaises(ValueError):
            sound_orders.measure(x[:RATE // 2], RATE, 900, 1100)


if __name__ == "__main__":
    unittest.main()
