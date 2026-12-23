"""Fuel-mass updates compared with integrated and instantaneous flow."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import meter_balance as b


class Balance(unittest.TestCase):
    @staticmethod
    def steps():
        return [dict(time=.101*i, tank_kg=43.-(i//10)*.003, fuel_kg_s=.003, gauge_kg_s=.003)
                for i in range(408)]

    def test_partial_first_second_and_step_interval(self):
        s = b.compare(self.steps())
        self.assertEqual(s["updates"], 40)
        self.assertAlmostEqual(s["mean_step_s"], 1.01)
        self.assertAlmostEqual(s["tank_kg"], 39*.003)
        self.assertAlmostEqual(s["debit_error_pct"], 0.)
        self.assertAlmostEqual(s["tank_error_pct"], 100*(1/1.01-1))
        low, high = s["error_bounds_pct"]
        self.assertLess(low, s["tank_error_pct"])
        self.assertGreater(high, s["tank_error_pct"])

    def test_trapezoids_clip_to_both_ends(self):
        a = [dict(time=i, flow=2*i+3) for i in range(6)]
        self.assertAlmostEqual(b.integrate(a, "flow", .5, 3.5), 21.)
        with self.assertRaises(ValueError):
            b.integrate(a, "flow", 0, 5.01)

    def test_gaps_mass_increase_and_invalid_flow(self):
        for field, bad in (("tank_kg", 44.), ("time", 20.), ("gauge_kg_s", 0.), ("fuel_kg_s", float("nan"))):
            s = self.steps()
            s[10][field] = bad
            with self.assertRaises(ValueError):
                b.compare(s)
        s = self.steps()
        for i in range(10, 20):
            s[i]["tank_kg"] = s[0]["tank_kg"]
        with self.assertRaises(ValueError):
            b.compare(s)


if __name__ == "__main__":
    unittest.main()
