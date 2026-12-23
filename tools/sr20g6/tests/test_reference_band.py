"""Sensitivity of a private comparison to pressure and the vertical reference."""
from collections import Counter
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_band as b
import test_reference_attitude as attitude
import test_attitude_card as card


def group():
    def points(center):
        return [dict(kias=center+d, q_pa=1200+d*10, relative_deg=-d*.25+4,
                     tas_mps=80*1852/3600, fuel_kg_s=.005, map_inhg=15, rpm=2400, oat_c=20, pa_ft=700)
                for d in (-4, 0, 4)]
    return dict(fast=points(130), final=points(78))


class Band(unittest.TestCase):
    def test_long_descent_cannot_use_just_the_last_ten_seconds(self):
        s = next(r for r in card.fake(2600, "fwd", warm=True)["trace"] if r["phase"] == "quick_final")
        rows = [dict(s, time=i*.1) for i in range(901)]
        self.assertEqual(b.check_descent(rows)["samples"], 901)
        for incomplete in ([], rows[1:], rows[-101:]):
            with self.assertRaisesRegex(ValueError, "90-second"):
                b.check_descent(incomplete)
        rows[100]["kias"] = 83.
        with self.assertRaisesRegex(ValueError, "left the stable band"):
            b.check_descent(rows)

    def test_units_and_slope(self):
        with self.assertRaisesRegex(ValueError, "slope"):
            b.height_rate([], "gps_ft")
        rows = attitude.flight()[45:50]
        for i, row in enumerate(rows):
            row.update(gps_ft=301-7*i, pa_ft=411-7*i)
        result = b.measure(rows)
        self.assertAlmostEqual(result["gps_rate"], -420.)
        self.assertAlmostEqual(result["gps_deg"], result["indicated_deg"])
        self.assertAlmostEqual(result["pressure_deg"], result["indicated_deg"])
        self.assertAlmostEqual(result["q_pa"], .5*b.matrix.density(397, 22)*(80*1852/3600)**2)
        rows[0].update(gps_ft=math.nan, pa_ft=math.nan)
        missing = b.measure(rows)
        self.assertTrue({"gps_deg", "pressure_deg", "q_pa"}.isdisjoint(missing))

    def test_match_uses_identical_pairs(self):
        rows = attitude.flight()
        for r in rows:
            r.update(gps_ft=330)
        original = dict(b.a.windows(rows, Counter()))
        adjusted = dict(b.windows(rows, Counter(), [group()]))
        for label in ("paired", "paired_quiet"):
            self.assertEqual(original[label], {k: adjusted[label][k] for k in original[label]})
            self.assertAlmostEqual(adjusted[label]["ias_min_deg"], 0.)
            self.assertAlmostEqual(adjusted[label]["ias_low_minus_second"],
                                   -original[label]["delta_second_deg"])
            self.assertNotIn("q_min_deg", adjusted[label])

    def test_one_unbracketed_load_disqualifies_entire_pair(self):
        one, two = group(), group()
        first, last = dict(kias=128, q_pa=1200), dict(kias=80, q_pa=1200)
        self.assertEqual(b.compare(first, last, [one, two], "kias"), [-1., -1.])
        self.assertEqual(b.compare(first, last, [one, two], "q_pa"), [0., 0.])
        two["final"][-1]["kias"] = 79.
        self.assertFalse(b.compare(first, last, [one, two], "kias"))
        self.assertFalse(b.compare(first, {}, [one], "kias"))

    def test_match_ignores_rpm_and_can_require_flow(self):
        a, b2 = group(), group()
        for band, rpm, flow, setting in ((a, 2400, 6., 13.), (b2, 2200, 5., 13.3)):
            band["final"][1].update(rpm=rpm, tas_mps=80*1852/3600, pa_ft=740, oat_c=20,
                                    map_inhg=setting, fuel_kg_s=flow*.45359237/600)
        actual = dict(kias=78., ktas=78., pa_ft=200., oat_c=22., map_inhg=13.,
                      rpm=2200, gph=5.1)
        pair = b.engine(actual, [a, b2])
        self.assertEqual((pair["choices"], pair["delta_rpm"], pair["low_rpm"]), (2, 200., 0.))
        self.assertEqual(b.engine(actual, [a, b2], require_flow=True)["delta_rpm"], 0.)
        self.assertEqual(b.engine(dict(actual, rpm=1900), [a, b2])["simulated_rpm"], 2400)
        self.assertFalse(b.engine(dict(actual, gph=math.nan), [a, b2], require_flow=True))
        self.assertIsNone(b.engine(dict(actual, map_inhg=10.), [a, b2]))

    def test_middle_omitted(self):
        rows = group()["fast"]
        self.assertAlmostEqual(b.held_out(rows, "q_pa", False), 0.)
        rows[1]["relative_deg"] += 2.
        self.assertAlmostEqual(b.held_out(rows, "q_pa", False), -2.)
        self.assertLess(b.held_out(rows, "q_pa", True), -2.)
        rows[1]["q_pa"] = 1430.
        with self.assertRaisesRegex(ValueError, "Unordered"):
            b.held_out(rows, "q_pa", True)

    def test_requires_complete_series_and_matching_atmosphere(self):
        review = b.ac.review(card.fake(*case, warm=True) for case in b.ac.CASES)
        groups, summary = b.grid(review)
        with self.assertRaisesRegex(ValueError, "both speed ranges"):
            b.grid(b.ac.review(card.fake(*case) for case in b.ac.CASES))
        self.assertEqual(len(groups), 10)
        self.assertEqual(len(summary["withheld"]), 20)
        review["flights"][0]["holds"]["final"]["q_pa"] *= 1.1
        with self.assertRaisesRegex(ValueError, "Atmosphere"):
            b.grid(review)
        review["flights"].pop()
        with self.assertRaisesRegex(ValueError, "all warm"):
            b.grid(review)


if __name__ == "__main__":
    unittest.main()
