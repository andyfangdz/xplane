"""Clock, step, polarity and aggregation checks for the voltage comparison."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_bus as bus


def data(n=60):
    a = np.recarray(n, dtype=[(k, "<f8") for k in bus.FIELDS])
    for k, value in zip(bus.FIELDS, (0., 24.5, 23.8, -5., 0., 70., 20., 0.)):
        a[k] = value
    return a


def loaded():
    a = data()
    a.amps[15:39] -= 5.
    a.v1[15:39] -= .2
    a.v2[15:39] -= .3
    return a


class BusComparison(unittest.TestCase):
    def test_duration_measured_continuously(self):
        self.assertFalse(list(bus.plateaus(data(14))))
        a = data(16)
        self.assertEqual([k for k, _ in bus.plateaus(a)], ["cool"])
        a.amps[8] = np.nan
        self.assertFalse(list(bus.plateaus(a)))
        a = data()
        a.rpm, a.kias, a.oil_f, a.gs_kt = 2500., 133., 184., 138.
        self.assertEqual([k for k, _ in bus.plateaus(a)], ["cruise"])
        a.rpm[0] = 1930.
        self.assertFalse(list(bus.plateaus(a)))

    def test_inflight_voltage_order_uses_no_target_for_the_drop(self):
        a = data(122)
        a.kias, a.gs_kt, a.rpm = 115., 125., 2500.
        a.v1, a.v2, a.amps = 27.6, 28.7, .6
        a.v2[30:60] = 25.8
        a.v1[60:] = 24.4
        a.amps[90:] = -3.
        result = dict(bus.airborne_order(a))
        self.assertEqual(set(result), {"both_high", "v2_lower", "v1_low"})
        self.assertAlmostEqual(result["v2_lower"]["separation"], 1.8)
        self.assertEqual(result["v1_low"]["seconds"], 32)
        a.gs_kt[48] = np.nan
        self.assertNotIn("v2_lower", dict(bus.airborne_order(a)))

    def test_load_and_unload_keep_signed_changes(self):
        steps = list(bus.load_changes(loaded()))
        self.assertEqual([k for k, _ in steps], ["load", "unload"])
        for sign, (_, trial) in zip((-1, 1), steps):
            self.assertEqual(trial["amp_change"], sign*5.)
            self.assertAlmostEqual(trial["v1_mv_per_a"], 40.)
            self.assertAlmostEqual(trial["v2_mv_per_a"], 60.)
            self.assertAlmostEqual(trial["v1_abs_error_v"], .01)
        a = loaded()
        a.v1[:] = 24.5
        a.v2[15:39] = 24.
        trial = list(bus.load_changes(a))[0][1]
        self.assertEqual(trial["v1_mv_per_a"], 0.)
        self.assertLess(trial["v2_mv_per_a"], 0.)

    def test_invalid_windows_do_not_pair(self):
        for channel, value in (("rpm", 100.), ("gs_kt", 8.), ("v1", np.nan),
                               ("v2", 21.), ("amps", -15.)):
            with self.subTest(channel=channel):
                a = loaded()
                a[channel][12] = value
                self.assertEqual([k for k, _ in bus.load_changes(a)], ["unload"])
        a = loaded()
        self.assertFalse(list(bus.load_changes(a[:15])))
        self.assertEqual([k for k, _ in bus.load_changes(a[15:])], ["unload"])

    def test_keep_files_distinct_without_reporting_identity(self):
        a = loaded()
        b = data()
        b.oil_f[:] = 165.
        b.amps[:] = -12.
        result = bus.measure([("private1", 0, a), ("private2", 0, b), ("private1", 0, a)])
        text = json.dumps(result, allow_nan=False)
        self.assertNotIn("private", text)
        self.assertEqual(result["coverage"], dict(files=2, systems=2, runs=3, seconds=180))
        self.assertEqual(result["all_files"]["load"]["events"], 2)
        self.assertEqual(result["all_files"]["load"]["files"], 1)
        self.assertEqual(result["all_files"]["warm"]["files"], 1)
        with self.assertRaises(ValueError):
            bus.measure([])

    def test_no_reuse_or_weighting_by_segment_count(self):
        a = loaded()
        a.amps[25:] = -5.
        a.v1[25:] = 24.5
        a.v2[25:] = 23.8
        self.assertEqual([k for k, _ in bus.load_changes(a)], ["load"])
        result = bus.summarize([(1, 1, dict(v=0.))]*40+[(1, 2, dict(v=2.))])
        self.assertEqual(result["p10_median_p90"]["v"][1], 1.)


if __name__ == "__main__":
    unittest.main()
