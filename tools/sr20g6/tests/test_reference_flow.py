"""Synthetic flow subsets, inversions and out-of-range behavior."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_flow as f
from test_reference_propeller import sweep


class Flow(unittest.TestCase):
    def setUp(self):
        self.series = {s: [dict(r, gph=r["map_inhg"]-7.-.25*(s-6.5)) for r in sweep(s)]
                       for s in f.p.power.STOPS}
        self.obs = dict(kias=78., ktas=78., pa_ft=800., oat_c=21., rpm=2050., map_inhg=12.,
                        map_span_inhg=.3, fpm=-400., gph=5.2, speed_trend_kt_s=.2)

    def values(self, **kwargs):
        point = dict(self.obs, **kwargs)
        return dict(f.alternatives(point, self.series, f.p.compare(point, self.series)))

    def test_same_population_and_flow_difference(self):
        rows = self.values()
        self.assertIn("tight", rows)
        self.assertNotIn("common", rows)
        self.assertIn("common", self.values(gph=5.1))
        self.assertNotIn("tight", self.values(gph=5.4))
        self.assertNotIn("close", self.values(gph=5.6))
        self.assertNotIn("sink", self.values(fpm=-501.))
        self.assertFalse(self.values(gph=math.nan))
        self.assertFalse(self.values(gph=0.))
        self.assertFalse(self.values(fpm=math.nan))
        z = rows["flow"]
        self.assertAlmostEqual(z["flow_remainder"]+z["flow_scaled_delta"], -.2)
        self.assertAlmostEqual(z["flow_per_revolution_pct"], 100*(5./2100.*2050./5.2-1))

    def test_inverse_comparisons_and_no_extrapolation(self):
        rows = self.values()
        self.assertAlmostEqual(rows["at_gph"]["new_map_inhg"], .2)
        self.assertAlmostEqual(rows["at_gph"]["new_rpm"], 70.)
        self.assertAlmostEqual(rows["at_rpm"]["new_map_inhg"], -.5)
        self.assertAlmostEqual(rows["at_rpm"]["new_fpm"], -25.)
        self.assertAlmostEqual(rows["at_rpm"]["new_gph"], -.7)
        self.assertNotIn("at_rpm", self.values(rpm=1800.))
        self.assertNotIn("at_gph", self.values(gph=8.01))
        self.assertNotIn("at_gph", self.values(gph=.1))
        self.assertAlmostEqual(self.values(gph=8.)["at_gph"]["new_map_inhg"], 3.)
        self.series[6.5][0]["pa_ft"] = 3000.
        self.assertNotIn("at_rpm", self.values(rpm=1950.))

    def test_invalid_tables(self):
        rows = self.series[6.5]
        for seq in (rows[::-1], rows[:2], rows[:3]+[dict(rows[-1], rpm=2250.)],
                    [dict(rows[0], rpm=math.nan)]+rows[1:]):
            with self.assertRaises(ValueError):
                f.inverse(seq, 'rpm', 2000.)


if __name__ == "__main__":
    unittest.main()
