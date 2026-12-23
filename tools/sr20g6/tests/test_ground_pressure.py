"""Hydraulic settling before a parked avionics exercise."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from afcs_ground import brakes_held


class GroundPressure(unittest.TestCase):
    def setUp(self):
        self.parked = dict(brake=1., cylinder=1., applied=0., valve=0,
                           speed=.0001, paused=1, throttle=0.)

    def test_entry_and_live_settle_only(self):
        p = self.parked
        for k in ("initial", "start"):
            self.assertTrue(brakes_held(p, k))
            self.assertFalse(brakes_held(dict(p, paused=0), k))
        self.assertFalse(brakes_held(p, "brake_settle"))
        self.assertTrue(brakes_held(dict(p, paused=0, applied=.8), "brake_settle"))
        self.assertTrue(brakes_held(dict(p, paused=0, applied=.196, speed=.044), "brake_settle"))
        self.assertFalse(brakes_held(dict(p, speed=.02), "start"))
        self.assertFalse(brakes_held(dict(p, speed=.10, paused=0, applied=1.), "brake_settle"))
        for k in ("aligned", "off", "restored", "hold"):
            self.assertFalse(brakes_held(p, k))
            self.assertFalse(brakes_held(dict(p, paused=0, applied=.969), k))
            self.assertTrue(brakes_held(dict(p, paused=0, applied=.97), k))

    def test_no_grace_with_other_warnings(self):
        for k, v in (("valve", 1), ("cylinder", .96), ("brake", .9),
                     ("speed", .10), ("applied", -1.), ("throttle", .01)):
            for key, paused in (("start", 1), ("brake_settle", 0)):
                self.assertFalse(brakes_held({**self.parked, "paused": paused, k: v}, key), k)
