"""Protect the original takeoff score and check both estimates of climb."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_review as review
import takeoff


def card():
    pilot = takeoff.pilot_settings(3150, "later", "whole")
    trace = []
    applied = dict(pitch=0., yaw=0., roll=0.)
    previous = 0.
    for i, speed in enumerate((70., 71., 71.3, 79.), 1):
        row = dict(time=.1*i, sim_rate=1, ground_rate=1, paused=False, kias=speed,
                   error_deg=0., lateral_m=.1, R=0., P=0., bank=.2, pitch=1., Q=.1,
                   height_ft=50 if i == 4 else .2)
        for axis, value in applied.items():
            row["stick_"+axis] = value
        if i < 4:
            commands = row["commands"] = takeoff.pilot(row, .2 if i > 1 else None, 6.,
                                                       row["time"]-previous, 81., .33, .17)
            for axis, value in commands.items():
                if abs(value-applied[axis]) > .004:
                    applied[axis] = value
        previous = row["time"]
        trace.append(row)
    return dict(version=138, weight_lb=3150, restore_errors=[], rotation_kias=71., pilot=pilot,
                pilot_profile="later", light_rotation="whole", pilot_variant=False,
                release=dict(time=0.), trace=trace,
                script_sha256=hashlib.sha256(Path(takeoff.__file__).read_bytes()).hexdigest())


class Rotation(unittest.TestCase):
    def test_exact_replay_and_variant_exclusion(self):
        original = card()
        before = deepcopy(original)
        self.assertEqual(review.check_pilot(original), .2)
        self.assertEqual(before, original)
        for change in (dict(pilot_variant=True), dict(pilot=dict(original["pilot"], climb_pitch=7.3)),
                       dict(rotation_kias=71.1), dict(script_sha256="stale"),
                       dict(restore_errors=["brakes"]), dict(screen={"speed": 4}),
                       dict(set=["pressure"]), dict(interpolate_cue=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review.check_pilot(original | change)
        for key in ("stick_pitch", "stick_yaw", "stick_roll", "sim_rate", "ground_rate", "time"):
            bad = card()
            bad["trace"][2][key] += .1
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.check_pilot(bad)
        original["trace"][1]["commands"]["yaw"] += .0001
        with self.assertRaises(ValueError):
            review.check_pilot(original)

    def test_descent_on_falling_surface_can_increase_separation(self):
        # 40 m/s south of a point north of the tangent origin.
        a = dict(time=12., ft=50., local_x=0., local_z=-31859., vertical_mps=.1,
                 elevation_m=100., y_agl=.10)
        b = dict(a, time=12.2, ft=50.+8/.3048, local_z=-31851., elevation_m=99.98, y_agl=.12)
        row = review.velocity(a, b)
        self.assertAlmostEqual(row["radial_mps"], -.2)
        self.assertAlmostEqual(row["corrected_mps"], -.1)
        self.assertAlmostEqual(row["elevation_mps"], -.1)
        self.assertAlmostEqual(row["separation_mps"], .1)
        self.assertAlmostEqual(row["surface_grade_pct"], -.5)
        for bad in (dict(time=12.), dict(time=12.51), dict(ft=49.), dict(local_z=float("nan"))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                review.velocity(a, b | bad)
        with self.assertRaises(ValueError):
            review.snapshot([a, b], 0, 11.)
