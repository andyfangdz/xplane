"""Sign, timing and survey bounds for the supplementary closing-rate estimate."""
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import arrival_surface as surface


def pavement(grade=0., side=0., crown=0.):
    lanes = {y: [170 + x*grade + y*side + crown*x*y for x in surface.DISTANCES]
             for y in surface.OFFSETS}
    return dict(runway="22", lanes_ft=lanes)


def pass_over():
    rw = surface.RUNWAYS["KCDW"]
    lat, lon = rw.point(2000, -4)
    td = dict(latitude=lat, longitude=lon, along=2000., cross=-4., gear=[0, 1, 0],
              local_x=0., local_z=0., local_vx=30.48*rw.unit_east,
              local_vz=-30.48*rw.unit_north, gear_y_n=25, g=1.4, time=10.)
    trace = [dict(time=9.9, gear=[0, 0, 0]), td, dict(time=10.1, g=1.5)]
    return dict(trace=trace, touchdown=deepcopy(td), flaps_pct=100), dict(t=9.97, vy=-1.016, peak_g=1.5)


class Surface(unittest.TestCase):
    def test_downhill_reduces_speed_and_cross_slope_reverses_with_drift(self):
        for slope in (-.01, 0., .01):
            for drift in (-2., 0., 2.):
                result = surface.estimate(pavement(slope, .02), 789.4, 6, 100, drift, 190)
                want = 190 + 60*(100*slope + drift*.02)
                self.assertTrue(result["covered"])
                self.assertAlmostEqual(result["closing_fpm"], want)
                for w in result["windows"]:
                    self.assertAlmostEqual(w["closing_fpm"], want)
                    self.assertAlmostEqual(w["grade_pct"], slope*100)
                for v in result["lane_window_range_fpm"]:
                    self.assertAlmostEqual(v, want)

    def test_signed_lane_interpolation_and_width_sensitivity(self):
        p = pavement(crown=.0001)
        p["lanes_ft"] = {str(k): v for k, v in p["lanes_ft"].items()}
        for y in (-10, -5, 0, 3, 10):
            res = surface.estimate(p, 700, y, 100, 0, 150)
            self.assertAlmostEqual(res["closing_fpm"], 150+.6*y)
            self.assertAlmostEqual(res["lane_window_range_fpm"][0], 144)
            self.assertAlmostEqual(res["lane_window_range_fpm"][1], 156)
        p["lanes_ft"]["0"][41] += .5
        result = surface.estimate(p, 1000, 0, 100, 0, 150)
        self.assertAlmostEqual(result["windows"][0]["closing_fpm"], 210)
        self.assertAlmostEqual(result["windows"][1]["closing_fpm"], 150)

    def test_no_extrapolation(self):
        for x, y in ((49, 0), (3951, 0), (2000, 11), (2000, -10.01)):
            r = surface.estimate(pavement(), x, y, 100, 0, 100)
            self.assertFalse(r["covered"])
            self.assertNotIn("closing_fpm", r)
        for x in (50, 3950):
            self.assertTrue(surface.estimate(pavement(), x, 0, 100, 0, 100)["covered"])

    def test_corrupt_data(self):
        for bad in ([], [math.nan]*len(surface.DISTANCES)):
            p = pavement()
            p["lanes_ft"][-10] = bad
            with self.assertRaises(ValueError):
                surface.estimate(p, 300, 1, 100, 0, 200)
        for v in (0, -20, float("nan")):
            with self.assertRaises(ValueError):
                surface.estimate(pavement(), 1000, 1, v, 0, 200)

    def test_grid_projection_at_all_three_fields(self):
        for rw in surface.RUNWAYS.values():
            r = dict(local_vx=.3048*(92*rw.unit_east - 5*rw.unit_north),
                     local_vz=.3048*(-92*rw.unit_north - 5*rw.unit_east))
            u, v = surface.speeds(rw, r)
            self.assertAlmostEqual(u, 92)
            self.assertAlmostEqual(v, -5)

    def test_earlier_frame_and_split_clock(self):
        card, impact = pass_over()
        for delta in (-.03, 0., .07):
            r = surface.arrival(card, dict(impact, t=10+delta), dict(KCDW=pavement(-.005)))
            self.assertAlmostEqual(r["along_ft"], 2000+delta*100, places=4)
            self.assertAlmostEqual(r["corrected_sink_fpm"], 200.)
            self.assertAlmostEqual(r["closing_fpm"], 170.)
            self.assertAlmostEqual(r["station_sensitivity_fpm"], 0.)

    def test_curvature_and_grade_are_independent(self):
        card, impact = pass_over()
        td = card["trace"][1]
        td["local_x"] = -637100. / td["local_vx"]
        card["touchdown"] = td
        res = surface.arrival(card, impact, dict(KCDW=pavement(.01)))
        self.assertAlmostEqual(res["local_sink_fpm"], 200.)
        self.assertAlmostEqual(res["corrected_sink_fpm"], 200+.1*60/.3048)
        self.assertAlmostEqual(res["correction_fpm"], 60.)

    def test_mismatch_rejected(self):
        card, impact = pass_over()
        with self.assertRaises(ValueError):
            surface.arrival(card, dict(impact, t=11), dict(KCDW=pavement()))
        with self.assertRaises(ValueError):
            surface.arrival(card, impact, dict(KCDW=dict(pavement(), runway="16")))
        card["touchdown"]["along"] += 6
        with self.assertRaises(ValueError):
            surface.arrival(card, impact, dict(KCDW=pavement()))
        card["trace"][1]["along"] += 6
        with self.assertRaises(ValueError):
            surface.arrival(card, impact, dict(KCDW=pavement()))
