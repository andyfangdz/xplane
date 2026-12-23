"""The sensitivity study must never manufacture a match by relaxing a limit."""
from itertools import product
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_entry as e
from test_reference_reversal import readings
from test_warm_reversal import synthetic


def extended():
    rows = readings()
    return [rows[0].copy() for _ in range(5)]+rows


class Entry(unittest.TestCase):
    def test_before_ramp(self):
        rows = extended()
        for i in range(7, 11):
            rows[i]["map_inhg"] = 12.+3*(i-6)
        [(original, data)] = e.cases(rows)
        self.assertEqual((original["earlier_map_inhg"], data["earlier_map_inhg"]), (15., 12.))
        self.assertEqual((data["rise_s"], data["rpm_minus_high_s"]), (4, 0))
        for key in ("pa", "loss", "rpm_peak", "later_map_inhg", "low_kt"):
            self.assertEqual(data[key], original[key])

    def test_no_lookback_across_gaps(self):
        rows = extended()
        rows[0]["new_run"] = True
        rows[4]["new_run"] = True
        cases = [c for block in e.g.continuous([dict(new_run=False) | r for r in rows]) for c in e.cases(block)]
        self.assertEqual(len(cases), 1)
        self.assertIsNone(cases[0][1])
        self.assertIsNone(list(e.cases(rows[1:]))[0][1])

    def test_reject_extra_seconds_without_deleting_original(self):
        for k, v in (("kias", 66.), ("pitch", math.nan), ("rpm", 2600.), ("bank", -18.),
                     ("pa_ft", math.nan), ("fpm", 0.)):
            rows = extended()
            for row in rows[:5]:
                row[k] = v
            [(old, revised)] = e.cases(rows)
            self.assertTrue(old)
            self.assertIsNone(revised)

    def test_missing_channels_never_borrowed_from_original(self):
        rows = extended()
        rows[0]["map_inhg"] = rows[1]["oat_c"] = math.nan
        [(old, revised)] = e.cases(rows)
        self.assertIn("rise_s", old)
        for k in ("earlier_map_inhg", "earlier_oat_c", "range_oat_c", "rise_s", "rpm_minus_high_s"):
            self.assertNotIn(k, revised)
        self.assertIsNone(e.rr.compare(revised, {i: old for i in e.wr.RAMPS}))

    def test_common_bounds(self):
        [(old, revised)] = e.cases(extended())
        series = {n: old.copy() for n in e.wr.RAMPS}
        series[5]["earlier_map_inhg"] = 16.
        self.assertEqual(e.intersection(series)["earlier_map_inhg"], [14., 14.])
        series[5]["earlier_map_inhg"] += .001
        self.assertIsNone(e.intersection(series)["earlier_map_inhg"])
        self.assertIsNone(e.rr.compare(revised, series))
        del series[3]["earlier_fpm"]
        with self.assertRaises(ValueError):
            e.intersection(series)
        with self.assertRaises(ValueError):
            e.intersection({})

    def test_energy_uses_airspeed_and_pressure_at_both_ends(self):
        rows = [dict(r, pa_ft=500., ktas=90.) for r in extended()]
        self.assertEqual(e.energy(rows)["energy_ft"], 0.)
        for r in rows[-5:]:
            r.update(ktas=100., pa_ft=600.)
        data = e.energy(rows)
        self.assertAlmostEqual(data["pressure_ft"], 100.)
        self.assertAlmostEqual(data["speed_ft"], (100**2-90**2)*(1852/3600)**2/(2*9.80665*.3048), places=3)
        self.assertAlmostEqual(data["energy_ft"], 100.+data["speed_ft"])
        rows[3]["ktas"] = float("nan")
        self.assertEqual(e.energy(rows), {})

    def test_overlapping_families_count_once_and_speed_subset_is_stricter(self):
        from collections import Counter
        rows = [dict(r, ktas=82., new_run=False) for r in extended()]
        [(_, data)] = e.cases(rows)
        groups = {"one": {n: data for n in e.wr.RAMPS}, "two": {n: data.copy() for n in e.wr.RAMPS}}
        groups["two"][5]["later_kias"] += 3.01
        stats = Counter()
        results = list(e.windows(rows, stats, groups))
        self.assertEqual(sum(k == "matched" for k, _ in results), 1)
        self.assertEqual(dict(results)["matched"]["families"], 2)
        self.assertEqual(dict(results)["one_speed"]["r1_energy_ft"], 0.)
        self.assertNotIn("two_speed", dict(results))
        self.assertEqual(stats["two_misses_0"], 1)

    def test_same_clock_and_all_arms(self):
        cards = [synthetic(*args) for args in product(e.wr.CASES, e.wr.HOLDS, e.wr.RAMPS)]
        groups, bounds = e.families(cards)
        self.assertEqual(len(bounds), 4)
        self.assertEqual(groups["w2600_p3"][1]["earlier_map_inhg"], 12.)
        self.assertEqual(groups["w3150_p4"][5]["rpm_peak"], 2700.)
        with self.assertRaises(ValueError):
            e.families(cards[:-1])


if __name__ == "__main__":
    unittest.main()
