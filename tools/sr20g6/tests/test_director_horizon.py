"""Test the horizon fit on synthetic coordinates, without aircraft assets."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_horizon as instrument


class Scene:
    size = (1296, 759)
    mode = "RGBA"

    def __init__(self, bank=0., centre=295., defect=None):
        self.slope = -math.tan(math.radians(bank))
        self.centre = centre
        self.defect = defect

    def getpixel(self, point):
        x, y = point
        u = x-586.5
        if (self.defect == "occluded" and x in (411, 723, 724)
                or self.defect == "left" and u < 0):
            return 0, 0, 0, 255
        if self.defect == "two" and abs(y-280) <= .75:
            return 255, 255, 255, 255
        if self.defect == "clutter" and (abs(y-320) < 4 or x%4 == 0 and y == 302):
            return 240, 248, 255, 255
        width = 4. if self.defect == "broad" else .95
        if abs(y-self.centre-u*self.slope) < width:
            return 187, 200, 250, 255
        return 13, 70, 205, 255


class TestHorizon(unittest.TestCase):
    def test_measures_both_banks_and_level(self):
        for bank, y, defect in ((0., 283.5, None), (6.72, 290., "clutter"),
                                (-5.45, 298., "occluded"), (9., 281., None)):
            with self.subTest(bank=bank):
                reading = instrument.horizon(Scene(bank, y, defect))
                self.assertAlmostEqual(reading["horizon_deg"], bank, delta=.07)
                self.assertAlmostEqual(reading["centre_row"], y, delta=.16)
                self.assertEqual(reading["columns"], 97 if defect == "occluded" else 100)

    def test_ambiguous_line(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            instrument.horizon(Scene(defect="two"))

    def test_missing_or_outside_fixed_view(self):
        for scene in (Scene(defect="broad"), Scene(defect="left"), Scene(14.), Scene(centre=319.)):
            with self.subTest(scene=scene), self.assertRaises(ValueError):
                instrument.horizon(scene)
        scene = Scene()
        scene.size = (1024, 768)
        with self.assertRaises(ValueError):
            instrument.horizon(scene)
