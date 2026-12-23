"""Synthetic checks for the offline percent-power comparison."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest("NumPy required for recorder analysis")
import reference_indication as power


class Power(unittest.TestCase):
    def test_nine_second_windows_are_independent_and_prefer_medians(self):
        x = np.tile([2500., 23., 1000., 20., 12., 62.], (28, 1))
        x[3, 5] = 86
        x[10, 0] += 50
        x[23, 4] += .8
        self.assertEqual(power.stable(x).tolist(), [x[0].tolist()])
        rows = [dict(zip(power.FIELDS, row)) for row in x[:12]]
        for i, row in enumerate(rows):
            row.update(new_run=i in (0, 5), pct=.62)
        windows = []
        blocks = list(power.chunks([(1, rows)], windows, power.Counter()))
        self.assertFalse(windows)
        self.assertEqual(len(blocks[0]), 2)
        for run in blocks[0]:
            self.assertEqual(run[0, -1], -1.)
            self.assertTrue((run[:, -2] == 62.).all())

    def test_fit_rejects_one_condition_and_scores_include_floor_values(self):
        x = np.tile([2500., 23., 1000., 20., 12., 62.], (20, 1))
        with self.assertRaises(ValueError):
            power.fit(power.design(x), x[:, -1])
        y = power.scores(np.array([0., 23.49, 23.5, 25.]), np.array([0., 23., 23., 23.]))
        self.assertEqual((y["n"], y["exact"], y["within_one"]), (4, 2, 3))
        x[0, 0] = 0.
        x[1, 3] = np.nan
        self.assertEqual(int(power.valid(x).sum()), 18)

    def test_three_withheld_units_are_separate_and_scored_by_source(self):
        rng = np.random.default_rng(44)
        x = rng.uniform([1800., 16., 0., -5., 8., 0.], [2650., 25., 7000., 32., 16., 1.], (120, 6))
        coeff = np.array([53., 28., 4., 1., 4., .9, -9., -.7, -2., -.02])
        x[:, -1] = coeff @ power.design(x)
        self.assertTrue((x[:, -1] > 1.).all())
        ids = np.repeat(np.arange(3), 40)
        with patch.object(power, "replay", return_value=np.stack((x[:, -1],)*2, axis=1)):
            r = power.calibration(None, x, ids, np.arange(120)//10)
        self.assertEqual((r["display"]["n"], r["display"]["mae"]), (120, 0.))
        self.assertEqual(r["max_difference_from_rounded_fit"], 0.)
        self.assertEqual([v["training"] for v in r["withheld"]], [80]*3)
        self.assertEqual([v["files"] for v in r["withheld"]], [4]*3)
        self.assertTrue(all(v["mae"] < .00001 for v in r["withheld"]))


if __name__ == "__main__":
    unittest.main()
