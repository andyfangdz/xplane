"""Checks of the flap-lift lattice against closed forms and the aircraft file."""
from math import degrees, pi, sqrt
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airframe
import flap_lift


class FlapLift(unittest.TestCase):
    def test_clean_wing_slope_matches_the_lifting_surface_formula(self):
        slope = flap_lift.solve(6, tail=False)["wing"] - flap_lift.solve(5, tail=False)["wing"]
        aspect = 9.19
        helmbold = 2*pi*aspect / (2 + sqrt(aspect**2 + 4)) / degrees(1)
        self.assertAlmostEqual(slope / helmbold, 1, delta=.04)

    def test_flaps_load_the_wing_and_unload_the_tail(self):
        step = flap_lift.increment(16, .8)
        self.assertAlmostEqual(step["wing"], .39, delta=.02)
        self.assertLess(step["tail"], 0)
        self.assertLess(step["wing_moment"], 0)
        self.assertGreater(step["tail_moment"], 0)

    def test_panels_are_the_aircraft_files(self):
        inner = flap_lift.PANELS["inner"]
        self.assertAlmostEqual(inner[10], airframe.SETTINGS["acf/_flap1_cratR"], places=3)
        self.assertAlmostEqual(flap_lift.PANELS["middle"][0], airframe.SETTINGS["_wing/5/_part_x"], places=3)
        self.assertAlmostEqual(flap_lift.PANELS["tail"][10], airframe.SETTINGS["acf/_elev1_cratR"], places=3)
        self.assertAlmostEqual(139.5 + 12 * flap_lift.CG[2], 146.12, delta=.01)


if __name__ == "__main__":
    unittest.main()
