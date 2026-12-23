"""Checks for temperature profile transfer and paired EGT changes."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_channels as p


RATIOS = (1., 1.02, 1.01, 1.017)


def data(n=117):
    return [dict(t=i, kias=135., pa_ft=4000., rpm=2500., gph=12., bank=0., map_inhg=23.,
                 fpm=0., oat_c=12., new_run=False, gs_kt=137., oil_f=175.,
                 **{f"egt{k}_f": 1360.+k for k in range(1, 5)}) for i in range(n)]


def file(group, n):
    return (n*30, n*30+22, (320.-group, 320.+group, 320., 320.))


class Channels(unittest.TestCase):
    def test_common_temperature_cancels(self):
        values = [tuple((1100.+7*i)*r for r in RATIOS) for i in range(31)]
        result = p.change(values, RATIOS)
        self.assertGreater(result["span"], 3.)
        self.assertAlmostEqual(result["residual"], 0.)
        self.assertAlmostEqual(p.error(values[-1], p.scaled(values[-1], RATIOS)), 0.)
        self.assertAlmostEqual(sum(p.profile(values)), 0.)

    def test_shift_on_one_channel(self):
        values = [[1320.]*4 for _ in range(31)]
        for v in values[-3:]:
            v[2] += 25.
        delta = p.change(values, (1.,)*4)
        self.assertEqual(delta["residual"], 25.)
        self.assertEqual(delta["common_change"], 6.25)
        values[5][0] = math.nan
        with self.assertRaises(ValueError):
            p.change(values, RATIOS)
        with self.assertRaises(ValueError):
            p.scaled([1.]*4, [0.]*4)
        with self.assertRaises(ValueError):
            p.center([3.]*3)

    def test_never_uses_later_files_or_held_out_device_in_fits(self):
        groups = {k: [file(k, n) for n in reversed(range(24 if k != 3 else 44))] for k in (1, 2, 3)}
        # First recorder's last training file overlaps the test period.
        groups[1][12] = (330, 367, (201., 490., 342., 265.))
        result = p.transfer(groups, RATIOS)[1]
        self.assertEqual(result["counts"], dict(total=24, early=11, later=12, others=[24, 44]))
        self.assertEqual(result["test"]["statistics"]["early"]["median"], 0.)
        # A half vote for -/+2 and a half vote for -/+3.
        self.assertEqual(result["test"]["statistics"]["other"]["median"], .75)
        for n in range(12):
            groups[1][n] = file(8, 23-n)
        result = p.transfer(groups, RATIOS)[1]
        self.assertEqual(result["test"]["statistics"]["early"]["median"], 3.5)
        self.assertEqual(result["test"]["statistics"]["other"]["median"], 2.75)

    def test_require_enough_data_per_device(self):
        with self.assertRaises(ValueError):
            p.transfer({1: [], 2: []}, RATIOS)
        result = p.transfer({1: [], 2: [file(2, 0)], 3: []}, RATIOS)
        self.assertTrue(all(v["insufficient"] for v in result.values()))

    def test_contiguous_pair_without_looking_at_temperatures(self):
        rows = data()
        for row in rows[45:]:
            row["gph"] -= min(30, row["t"]-45)*.04
        _, event, baseline = p.bands(rows)
        self.assertEqual(len(event), 31)
        self.assertGreater(p.power.fall([r["gph"] for r in event]), 1.)
        self.assertEqual(baseline[-1]["t"], event[0]["t"]-6)
        baseline[0]["egt1_f"] = math.nan
        self.assertIsNone(p.response(baseline, RATIOS))
        self.assertIs(baseline[0], p.bands(rows)[2][0])
        rows[44]["new_run"] = rows[77]["new_run"] = True
        self.assertIsNone(p.bands(rows)[2])

    def test_actual_endpoint_drop_scales_signed_changes(self):
        rows = data(31)
        with self.assertRaises(ValueError):
            p.direction(rows)
        for i, row in enumerate(rows):
            row["gph"] -= .05*i
            for n in range(4):
                row[f"egt{n+1}_f"] += i*(n-1)
        for v, expected in zip(p.direction(rows), (-20., 0., 20., 40.)):
            self.assertAlmostEqual(v, expected)
        with self.assertRaises(ValueError):
            p.direction(rows[:-1])

    def test_controls_need_stable_fuel_and_nearby_conditions(self):
        rows = data()
        event = rows[44:75]
        for r in rows[:44]:
            r["rpm"] = 2600.
        self.assertEqual(p.matched_control(rows, event)[0]["t"], 80)
        for r in rows[75:]:
            r["gph"] += .4*(r["t"] % 2)
        self.assertIsNone(p.matched_control(rows, event))
        with self.assertRaises(ValueError):
            p.change([[1200.]*4]*29, RATIOS)

    def test_missing_outside_temperature_cannot_match_a_control(self):
        rows = data()
        event = rows[44:75]
        for time in (12, 92):
            rows[time]["oat_c"] = math.nan
        self.assertIsNone(p.matched_control(rows, event))
        for time in (12, 92):
            rows[time]["oat_c"] = 12.
        event[1]["oat_c"] = event[-1]["oat_c"] = math.nan
        self.assertIsNone(p.matched_control(rows, event))

    def test_rejects_missing_and_implausible_channels(self):
        rows = data(15)
        self.assertIsNone(p.temperatures(rows, "cht"))
        self.assertEqual(p.temperatures(rows, "egt"), (1361., 1362., 1363., 1364.))
        rows[7]["egt3_f"] = 300.
        self.assertIsNone(p.temperatures(rows, "egt"))


if __name__ == "__main__":
    unittest.main()
