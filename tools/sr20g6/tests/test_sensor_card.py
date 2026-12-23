"""Check the fault drill's aircraft guards and cleanup without X-Plane."""
from pathlib import Path
import math
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sensor_card as sensors
import engine_check as e
import trial as t


class API:
    def __init__(self):
        self.values = {k: 0 for k in sensors.FAIL.values()}
        self.writes = []
        self.fail = None

    def get_scalar(self, ref):
        return self.values[ref]

    def set_dataref(self, ref, value):
        self.writes.append((ref, value))
        self.values[ref] = value
        if value and ref == self.fail:
            raise RuntimeError("Failed after write")


class Faults(unittest.TestCase):
    @patch("sensor_card.time.sleep")
    def test_reverses_partial_application_and_does_not_own_a_foreign_fault(self, _):
        a, b = sensors.FAIL["adc1"], sensors.FAIL["adc2"]
        api = API()
        api.fail = b
        with self.assertRaisesRegex(RuntimeError, "Failed after write"):
            with sensors.failure(api, "adc1 adc2"):
                self.fail("Partial injection")
        self.assertEqual(api.writes, [(a, 6), (b, 6), (b, 0), (a, 0)])
        api.values[b] = 2
        api.writes.clear()
        with self.assertRaisesRegex(RuntimeError, "Existing"):
            with sensors.failure(api, "adc1 adc2"):
                self.fail("Existing failure")
        self.assertEqual(api.writes, [])

    @patch("sensor_card.time.sleep")
    def test_recovers_unchanged_faults_on_exception(self, _):
        a, b = sensors.FAIL["adc1"], sensors.FAIL["adc2"]
        api = API()
        with self.assertRaisesRegex(RuntimeError, "restoration incomplete"):
            with sensors.failure(api, "adc1 adc2"):
                api.values[a] = 4
                raise RuntimeError("Interrupted")
        self.assertEqual([api.values[a], api.values[b]], [4, 0])
        self.assertEqual(api.writes[-1], (b, 0))

    def test_bad_tach_requires_verified_shaft_speed(self):
        raw = {r: 1 for r in e.GUARD}
        raw.update({e.PAUSED: 0, e.GEAR: [1]*3, e.GS: 0.0, e.VIEW+"view_type": 1026,
                    e.VIEW+"view_is_external": 0, e.OVERLAY: 0, t.REFS["rpm"]: [0],
                    t.REFS["path_override"]: [0], e.SHAFT_SPEED: [65.],
                    sensors.FAIL["rpm"]: 6})
        with self.assertRaises(RuntimeError):
            e.check(raw, False)
        self.assertEqual(e.check(raw, False, tach_failed=True), "parked")
        for rad_s in (0., 30., 160., math.nan, math.inf):
            with self.subTest(speed=rad_s), self.assertRaises(RuntimeError):
                e.check({**raw, e.SHAFT_SPEED: [rad_s]}, False, tach_failed=True)
        for ref, value in ((sensors.FAIL["rpm"], 0), (e.GS, .25), (e.BRAKE, .97),
                           (t.REFS["running"], 0), (t.REFS["avionics"], 0)):
            with self.subTest(ref=ref), self.assertRaises(RuntimeError):
                e.check({**raw, ref: value}, False, tach_failed=True)
