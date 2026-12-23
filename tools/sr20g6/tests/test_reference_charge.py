"""Synthetic clock segments for the offline BAT 1 comparison."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest("NumPy required for recorder analysis")
import reference_charge as c


def start():
    a = np.zeros(260, dtype=[(name, float) for name in c.FIELDS]).view(np.recarray)
    a.oil_f, a.oat_c = 62., 18.
    a.v1, a.v2, a.amps = 24., 25., -11.
    a.rpm[25:] = 1090.
    a.v1[36:44], a.v1[44:] = 26.8, 27.68
    a.amps[36:] = np.linspace(12., 2., len(a)-36)
    return a


class Charge(unittest.TestCase):
    def test_align_by_last_discharge_and_cut_off_at_generator_loss(self):
        a = start()
        a.v1[220] = 23.4
        (prior, delay, trace), = c.starts(a)
        self.assertEqual((len(prior), delay, len(trace)), (5, 11, 184))
        self.assertTrue(c.eligible(prior, delay, trace))
        self.assertEqual(trace.amps[0], 12.)
        trace.amps[3] = 99.
        currents = c.current(trace)
        self.assertEqual(currents[0], trace.amps[2])
        self.assertEqual(np.isfinite(currents).sum(), (c.TIMES <= 180).sum())

    def test_reject_running_taxi_unstable_or_missing_input(self):
        for field, where, value in (
            ("rpm", slice(0, 25), 720.), ("gs_kt", 44, 10.), ("gs_kt", 27, np.nan),
            ("rpm", 29, np.nan), ("v1", 22, 25.5), ("v2", 20, np.nan),
            ("v1", 53, 23.), ("amps", 44, -9.),
        ):
            a = start()
            a[field][where] = value
            self.assertEqual(len(list(c.starts(a))), 0, field)

    def test_weather_delay_and_discharge_exclusions(self):
        for field, value in (("oil_f", 170.), ("oat_c", 35.), ("oat_c", np.nan), ("rpm", 1800.)):
            a = start()
            a[field][30:36] = value
            (args,) = c.starts(a)
            self.assertFalse(c.eligible(*args), field)
        (prior, delay, trace), = c.starts(start())
        self.assertFalse(c.eligible(prior, 1, trace))
        self.assertFalse(c.eligible(prior, delay, trace[:120]))
        trace.amps[11] = -3.
        self.assertFalse(c.eligible(prior, delay, trace))

    def test_summary_refits_without_each_system_and_omits_identifiers(self):
        params = (24., 8., 2., 1400.)
        curve = c.response(*params).ravel()
        self.assertTrue(np.all(np.diff(curve) < 0.))
        self.assertTrue(np.all(curve >= .33))
        rows = [("example-"+group, curve.copy()) for group in ("1", "2") for _ in range(5)]
        rows[0][1][-1] = np.nan
        for group in (rows[:0], rows[:5], rows[4:6]):
            with self.assertRaises(ValueError):
                c.aggregate(group)
        summary = c.aggregate(rows)
        self.assertNotIn("example-", str(summary))
        self.assertEqual(summary["fit"], params)
        self.assertEqual(summary["fitted"]["n"], 10*len(c.TIMES)-1)
        self.assertEqual(summary["windows"][-1]["n"], 9)
        self.assertEqual(len(summary["folds"]), 2)
        for fold in summary["folds"]:
            self.assertEqual(fold["n"], 5)
            self.assertEqual(fold["withheld"]["mae"], 0.)
            self.assertGreater(fold["baseline"]["mae"], 0.)
