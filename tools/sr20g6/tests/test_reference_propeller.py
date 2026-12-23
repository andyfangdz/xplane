"""Synthetic private comparisons with predeclared pressure and speed bounds."""
from copy import deepcopy
from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_propeller as p
from test_approach_power import runout


def sweep(stop):
    return [dict(kias=78., ktas=79., pa_ft=800., oat_c=21., rpm=2100+100*(level-12.)-50*(stop-6.5),
                 fpm=-400+50*(level-12.), gph=5., relative_deg=-1., map_inhg=level)
            for level in (10.5, 12., 13.5, 15.)]


class Propeller(unittest.TestCase):
    def setUp(self):
        self.series = {stop: sweep(stop) for stop in p.power.STOPS}
        self.point = dict(kias=78., ktas=78., pa_ft=100., oat_c=24., rpm=2100., map_inhg=12.6,
                          map_span_inhg=.5, fpm=-400., gph=5.5, speed_trend_kt_s=-.2)

    def test_shared_matching_and_held_out_rpm(self):
        result = p.compare(self.point, self.series)
        self.assertAlmostEqual(result["s65_rpm"], 60.)
        self.assertAlmostEqual(result["s80_rpm"], -15.)
        self.assertAlmostEqual(result["s80_abs_rpm"], 15.)
        self.assertAlmostEqual(result["s80_change_rpm"], -75.)
        self.assertAlmostEqual(result["s80_fpm"], 30.)
        self.assertAlmostEqual(result["s70_gph"], -.5)
        changed = p.compare(dict(self.point, rpm=2500., gph=math.nan), self.series)
        self.assertEqual(changed["s80_change_rpm"], result["s80_change_rpm"])
        self.assertNotIn("s70_gph", changed)

    def test_requires_coverage_at_all_four_settings(self):
        for change in (dict(speed_trend_kt_s=-.6), dict(map_span_inhg=1.2),
                       dict(ktas=85.), dict(map_inhg=10.4), dict(rpm=math.nan)):
            self.assertIsNone(p.compare(dict(self.point, **change), self.series))
        self.series[8.][1]["pa_ft"] = 4500.
        self.assertIsNone(p.compare(self.point, self.series))

    def test_exact_edges_and_order(self):
        rows = self.series[6.5]
        self.assertEqual(p.at_pressure(rows, 10.5)["rpm"], 1950.)
        self.assertEqual(p.at_pressure(rows, 15.)["rpm"], 2400.)
        self.assertIsNone(p.at_pressure(rows, 15.01))
        for invalid in (rows[:3], rows[::-1], [rows[0]]+rows[:3]):
            with self.assertRaises(ValueError):
                p.at_pressure(invalid, 12.)

    def test_loads_and_order_reversal(self):
        checked = p.power.review([runout(case, stop) for case in p.power.CASES for stop in p.power.STOPS]
                                 +[runout(reverse=True)])
        series = p.tables(checked)
        self.assertEqual(set(series), {2600, 3150})
        self.assertEqual(set(series[2600]), set(p.power.STOPS))
        self.assertEqual(p.at_pressure(series[2600][6.5], 12.)["rpm"], 2150.)
        for kind in ("missing", "order", "partial"):
            broken = deepcopy(checked)
            if kind == "missing":
                broken["missing"] = ["point"]
            if kind == "order":
                broken["runs"][0]["points"].reverse()
            if kind == "partial":
                broken["runs"].pop(0)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                p.tables(broken)


if __name__ == "__main__":
    unittest.main()
