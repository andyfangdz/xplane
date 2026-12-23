"""Cabin lens replay rejects dark, swapped and permanently lit indicators."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import climate_lamps as lamps


class TestClimateLamps(unittest.TestCase):
    def setUp(self):
        self.levels = {k: {l: 161. if l in lights else 32. for l in lamps.LENSES}
                       for k, lights in lamps.ON.items()}

    def test_window(self):
        frame = Mock(size=(1296, 759), mode="RGBA")
        frame.getpixel.side_effect = lambda pt: (99, 100, 101, 0) if abs(pt[0]-742) < 4 else (0, 0, 0, 0)
        self.assertEqual(lamps.sample(frame)["recirc"], 100.)
        self.assertEqual(frame.getpixel.call_count, 6*49)
        frame.size = (1024, 768)
        with self.assertRaises(ValueError):
            lamps.sample(frame)

    def test_six_independent_lenses(self):
        self.assertEqual(lamps.separate(self.levels)["lit"], [161., 161.])
        for row in self.levels.values():
            for name in row:
                old = row[name]
                row[name] = 193.-old
                with self.assertRaises(ValueError):
                    lamps.separate(self.levels)
                row[name] = old

    def test_missing_pose_or_low_contrast(self):
        self.levels["maximum"]["ac"] = 92.
        with self.assertRaises(ValueError):
            lamps.separate(self.levels)
        del self.levels["maximum"]
        with self.assertRaises(ValueError):
            lamps.separate(self.levels)
