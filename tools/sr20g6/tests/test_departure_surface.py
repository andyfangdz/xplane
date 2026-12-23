"""Offline grade measurements are independent of the ordinary rejection."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import departure_surface as d


class ElevatedGrade(unittest.TestCase):
    @staticmethod
    def profile():
        return dict(lanes_ft={k: [4200.+.00186*x for x in d.survey.DISTANCES]
                              for k in d.survey.OFFSETS})

    def test_ground_and_rotation_rise(self):
        release = dict(elevation_m=1286., y_agl=1.)
        end = dict(ft=1700., elevation_m=1286.+3.485*.3048, y_agl=1.+.323*.3048)
        result = d.decompose(release, end, .205)
        self.assertAlmostEqual(result["height_contribution_pp"], .019)
        self.assertAlmostEqual(result["surface_pct"], .186)
        self.assertGreater(result["reported_pct"], .2)
        for value in (.186, float("nan")):
            with self.assertRaises(ValueError):
                d.decompose(release, end, value)

    def test_local_and_mean_are_separate(self):
        data = self.profile()
        x = d.pavement(data, 75., 1700.)
        for k in ("mean_pct", "before_pct", "after_pct"):
            self.assertAlmostEqual(x["center"][k], .186)
        lanes = data["lanes_ft"]
        lanes[-10][71] += .1
        y = d.pavement(data, 75., 1700.)
        self.assertEqual(y["center"], x["center"])
        self.assertAlmostEqual(y["ranges"]["before_pct"][1], .286)
        self.assertAlmostEqual(y["ranges"]["after_pct"][0], .086)
        for origin, length in ((12, 1700), (75, 3900)):
            with self.assertRaises(ValueError):
                d.pavement(data, origin, length)

    def test_keeps_first_departure_and_rejects_wrong_runway(self):
        base = dict(ft=1700., lateral_m=0., wheels_off=6, wheels=1,
                    elevation_m=1286.+3.485*.3048, y_agl=1.+.323*.3048)
        card = dict(field="KSLC", request=dict(data=dict(runway_start=dict(airport_id="KSLC", runway="16L"))),
                    release=dict(elevation_m=1286., y_agl=1., true_psi=d.survey.SALT_LAKE["16L"].heading_true_deg),
                    measured=dict(roll_bracket_ft=[1700., 1704.], slope_pct=.205),
                    trace=[base, dict(base, ft=1704., wheels_off=7),
                           dict(base, ft=1720., wheels_off=8, wheels=0)], rejections=["runway slope"])
        before = deepcopy(card)
        report = d.observe(card, {"16L": self.profile()}, 75.)
        self.assertAlmostEqual(report["difference_pp"], 0.)
        self.assertTrue(report["inside_lanes"])
        self.assertEqual(card, before)
        card["measured"]["roll_bracket_ft"] = [1704., 1720.]
        with self.assertRaisesRegex(ValueError, "first departure"):
            d.observe(card, {"16L": self.profile()}, 75.)
        with self.assertRaisesRegex(ValueError, "Wrong runway"):
            d.observe(before, {"17": self.profile()}, 75.)
