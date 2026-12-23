"""Match each wheel to its own brake, preserving first-contact skid rejections."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wheel_spin as ws


def sample(t, left=0., right=0., loaded=True):
    return dict(time=t, gear=[0, int(loaded), int(loaded)], gear_y_n=900. if loaded else 0.,
                g=1., groundspeed=30., radius=[0., .25, .25], omega=[0., -60., 114.],
                tire_brake=[0., .01, .14], skid=[0., left, right], left=.01, right=.14)


class Spin(unittest.TestCase):
    def setUp(self):
        self.trace = [sample(.9, loaded=False), sample(.99, .2), sample(1.05, .3),
                      sample(1.1, .18), sample(1.25, .2, .4)]
        self.impact = dict(t=1., vy=-1.)

    def test_two_events_one_open(self):
        first, second = ws.wheel(self.trace, 1, 1, 1.)
        self.assertEqual(len(first["observations"]), 2)
        self.assertEqual(first["start"]["speed_ratio"], .5)
        self.assertAlmostEqual(first["start"]["elapsed_s"], -.01)
        self.assertEqual(first["next_clear"]["skid"], .18)
        self.assertIsNone(second["next_clear"])

    def test_wheel_specific_braking(self):
        a = ws.evidence(self.trace, self.impact)
        self.assertEqual(a["loaded"], 4)
        self.assertEqual(a["samples"], 4)
        self.assertEqual(a["after_quarter"], 2)
        self.assertEqual((a["same_brake"], a["same_pedal"]), (1, 1))
        self.assertEqual((a["other_brake"], a["other_pedal"]), (3, 3))
        self.assertAlmostEqual(a["events"]["right"][0]["start"]["speed_ratio"], .95)

    def test_no_unloaded_filter_or_near_stop_division(self):
        self.trace[-1].update(groundspeed=0., gear=[0, 0, 1])
        a = ws.evidence(self.trace, self.impact)
        self.assertEqual(a["loaded"], 3)
        self.assertEqual(a["samples"], 4)
        self.assertIsNone(a["events"]["left"][1]["start"]["speed_ratio"])

    def test_invalid_contact_or_wheel(self):
        for j, i in ((0, 1), (1, 0), (2, len(self.trace))):
            with self.assertRaises(ValueError):
                ws.wheel(self.trace, j, i, 1.)
        self.trace[1]["gear_y_n"] = 0.
        with self.assertRaises(ValueError):
            ws.evidence(self.trace, self.impact)

    def test_invalid_measurements_even_when_clear(self):
        for key, bad in (("left", -1.), ("omega", [0., float("nan"), 1.]),
                         ("radius", [0., 0., .3]), ("tire_brake", [0., 0., 2.]),
                         ("gear", [0, 3, 1]), ("groundspeed", -1.)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                ws.wheel([*self.trace, dict(sample(1.3), **{key: bad})], 1, 1, 1.)


if __name__ == "__main__":
    unittest.main()
