"""Selector tests without private flight data."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_egt_windows as windows


def cruise(n=31):
    sample = dict(gph=11., kias=135., pa_ft=4500., bank=.1, map_inhg=22.,
                  rpm=2500., oat_c=15., fpm=0., oil_f=165.)
    fields = (*windows.COLUMNS, "bank")
    return np.rec.fromarrays([np.full(n, sample.get(k, 1400.)) for k in fields], names=fields)


class Comparisons(unittest.TestCase):
    def test_no_join_across_gap(self):
        a = cruise(30)
        values = windows.blocks([(0, a), (0, a), (1, a)])
        self.assertTrue(all(not len(rows) and not numbers for rows, numbers in values.values()))

    def test_change_selection_ignores_temperature(self):
        a, b, c = cruise(), cruise(), cruise()
        a.gph[:], b.gph[:], c.gph[:] = [np.linspace(12, x, 31) for x in (11, 9, 14)]
        b.egt2_f[14] = np.nan
        data = windows.blocks([(0, a), (0, b), (0, c)])
        self.assertEqual(data["drop"][1], [0])
        self.assertEqual(data["add"][1], [0])
        self.assertTrue(np.isnan(data["drop"][0][0, 14, 9]))
        self.assertEqual(data["drop"][0][0, -1, 0], 9.)
        self.assertEqual(data["add"][0][0, -1, 0], 14.)

    def test_clock_aware_split_discards_ambiguous_training_files(self):
        a = [(1, 200, 210), (2, 100, 110), (1, 100, 201), (2, 150, 151)]
        self.assertEqual(windows.split(a)[:, 1].tolist(), [1, 0, -1, 1])

    def test_no_overlapping_holds_or_interpolation(self):
        a = cruise(92)
        a.egt3_f[28] = np.nan
        x, indices = windows.blocks([(7, a)])["hold"]
        self.assertEqual(indices, [7, 7])
        self.assertEqual(x.shape, (2, 12))
        self.assertTrue(np.isnan(x[0, 10]))
        self.assertEqual(x[1, 10], 1400.)
        a.rpm[::15] += 61
        self.assertEqual(len(windows.starts(a)), 0)

    def test_reject_fast_drop_and_reversal(self):
        f = np.linspace(13., 10., 31)
        self.assertIsNotNone(windows.strongest(f[None, :], 1.))
        f[10] += .6
        self.assertIsNone(windows.strongest(f[None, :], 1.))
        f[:10], f[10:] = 13., 11.
        self.assertIsNone(windows.strongest(f[None, :], 1.))
