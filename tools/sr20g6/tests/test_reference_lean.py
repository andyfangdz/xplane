"""Offline checks for the anonymous Lean Assist recorder comparison."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_lean as lean


def sweep():
    return [
        dict(new_run=i == 0, rpm=2500, map_inhg=22, oil_f=175, kias=125, bank=1, fpm=-15,
             gph=13-.05*i, **{k: 1430-abs(i-peak)*3 for k, peak in zip(lean.EGT, (14, 18, 18, 21))})
        for i in range(32)
    ]


class Windows(unittest.TestCase):
    def test_peaks_and_no_identifiers_in_fixture(self):
        rows = sweep()
        r = lean.choose(rows, 32)
        self.assertEqual((r["first"], r["last"], r["span"]), (1, 4, 7))
        self.assertEqual(len(r["samples"]), 32)
        self.assertEqual(r["samples"][0], [13., 1388, 1376, 1376, 1367])
        self.assertEqual(lean.winner([2, 1, 3, 1]), 0)
        self.assertEqual(lean.winner([4, 6, 2, 6], latest=True), 0)

    def test_no_interpolation_across_gaps_or_unsuitable_power_change(self):
        for field, value in (("new_run", True), ("rpm", 2551), ("map_inhg", 22.71),
                             ("gph", 13.4), ("egt1_f", 1900), ("egt4_f", float("nan")),
                             ("kias", 80), ("oil_f", 120), ("fpm", 720), ("bank", 22)):
            rows = sweep()
            rows[13][field] = value
            with self.subTest(field=field):
                self.assertIsNone(lean.choose(rows, 32))

    def test_requires_a_rise_and_fall_in_every_channel(self):
        for col in lean.EGT:
            rows = sweep()
            for i, r in enumerate(rows):
                r[col] = 1400-i
            self.assertIsNone(lean.choose(rows, 32))
        rows = sweep()
        for i in range(16, 32):
            rows[i]["gph"] += .5
        self.assertIsNone(lean.choose(rows, 32))
        for r in rows:
            r["gph"] = 12.
        self.assertIsNone(lean.choose(rows, 32))

    def test_uses_one_strongest_event_per_file(self):
        weak, strong = sweep(), sweep()
        for i, row in enumerate(weak):
            row["egt2_f"] = 1420-abs(i-10)
        self.assertLess(lean.choose(weak, 32)["strength"], lean.choose(strong, 32)["strength"])
        self.assertEqual(lean.choose(weak+strong, 32), lean.choose(strong, 32))
        self.assertEqual(lean.choose(strong+weak, 32), lean.choose(strong, 32))
        self.assertIsNone(lean.choose(weak+strong, 60))
        with self.assertRaises(ValueError):
            lean.choose(weak, 11)

    def test_confirmed_high_matches_measurements_even_if_order_looks_right(self):
        readings = [[12., 1300., 1320., 1330., 1340.], [11., 1350., 1350., 1310., 1300.]]
        complete = [4, 1, 4, 0, 0, 0, 0, 135000, 135000, 133000, 134000]
        self.assertEqual(lean.check_high(readings, [complete, complete]),
                         dict(max_gap_f=0., above_by_five=False))
        old = list(complete)
        old[7] = 130000
        self.assertEqual(lean.check_high(readings, [old, old]),
                         dict(max_gap_f=50., above_by_five=True))
        old[0] = 3
        self.assertIsNone(lean.check_high(readings, [old, old])["max_gap_f"])
        with self.assertRaises(ValueError):
            lean.check_high(readings, [complete, complete[:7]])
        with self.assertRaises(ValueError):
            lean.check_high(readings, [complete, complete[:-1]+[135000]])
