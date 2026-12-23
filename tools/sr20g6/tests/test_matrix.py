"""Offline checks for the POH validation matrix."""
import math
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import matrix  # noqa: E402
import trial  # noqa: E402


class Cards(unittest.TestCase):
    def test_fit_and_hold_sets_are_fixed(self):
        groups = [c["group"] for c in matrix.CARDS]
        self.assertEqual((groups.count("fit"), groups.count("hold")), (10, 21))
        self.assertEqual(len({c["name"] for c in matrix.CARDS}), 31)
        # A fit card may not be a hold card under another name.
        self.assertEqual(len({tuple(c["argv"]) for c in matrix.CARDS}), 31)

    def test_extra_rows_do_not_change_the_original_scores(self):
        self.assertEqual(matrix.group_cards("all"),matrix.CARDS)
        self.assertEqual(len(matrix.group_cards("fit")),10)
        self.assertEqual(len(matrix.group_cards("hold")),21)
        extra = matrix.group_cards("coverage")
        self.assertEqual(len(extra),51)
        self.assertEqual(sum(c["argv"][1] == "cruise" for c in extra),34)
        self.assertTrue(all(c["argv"][-1] == 0 for c in extra))
        self.assertEqual(len({tuple(c["argv"]) for c in matrix.BY_NAME.values()}),82)
        standard = {c["name"] for c in matrix.BY_NAME.values() if c["argv"][-1] == 0}
        self.assertEqual(len(standard),76)
        self.assertEqual(standard,{c["name"] for c in matrix.standard_day()})

    def test_every_card_has_a_handbook_value(self):
        for card in matrix.CARDS + matrix.COVERAGE:
            flags = dict(zip(card["argv"][::2], card["argv"][1::2]))
            oat = 15 - .0019812 * flags["--alt"] + flags["--isa"]
            with self.subTest(card["name"]):
                if flags["--case"] == "climb":
                    target = trial.climb_targets(flags["--weight"], flags["--alt"], oat, flags["--flaps"])
                    self.assertGreater(target["fpm"], 150)
                    self.assertLess(target["fpm"], 1100)
                else:
                    rows = [r for r in trial.rows("cruise") if r["pa_ft"] == flags["--alt"]
                            and r["rpm"] == flags["--rpm"] and r["map_inhg"] == flags["--map"]
                            and r["isa_delta_c"] == flags["--isa"]]
                    self.assertEqual(len(rows), 1)

    def test_cards_span_both_weights_all_flaps_and_off_standard_days(self):
        climbs = [dict(zip(c["argv"][::2], c["argv"][1::2])) for c in matrix.CARDS if c["argv"][1] == "climb"]
        self.assertEqual({c["--weight"] for c in climbs}, {2600, 3150})
        self.assertEqual({c["--flaps"] for c in climbs}, {0, 50, 100})
        self.assertTrue(any(c["argv"][-1] > 0 for c in matrix.CARDS) and any(c["argv"][-1] < 0 for c in matrix.CARDS))


class Physics(unittest.TestCase):
    def test_level_flight_recovers_the_polar_point(self):
        v, rho = 70., matrix.density(6000, 3.1)
        q = .5 * rho * v * v
        cl, cd = .31, .0295
        weight, drag = cl * q * matrix.WING_M2, cd * q * matrix.WING_M2
        got = matrix.physics(dict(tas_mps=v, pa_ft=6000, oat_c=3.1, kg=weight / matrix.G, fpm=0., alpha=0.,
                                  thrust_n=drag, shaft_w=drag * v / .85, rpm=2500))
        self.assertAlmostEqual(got["cl"], cl, 6)
        self.assertAlmostEqual(got["cd"], cd, 6)
        self.assertAlmostEqual(got["eta"], .85, 6)
        self.assertAlmostEqual(got["j"], v / (2500 / 60 * 74 * .0254), 9)

    def test_climb_takes_the_weight_component_out_of_drag(self):
        v, fpm = 50., 700.
        mean = dict(tas_mps=v, pa_ft=2000, oat_c=11., kg=1400., fpm=fpm, alpha=0., thrust_n=2500., shaft_w=140000.,
                    rpm=2700)
        q = .5 * matrix.density(2000, 11.) * v * v
        gamma = math.asin(fpm * .00508 / v)
        got = matrix.physics(mean)
        self.assertAlmostEqual(got["cd"] * q * matrix.WING_M2, 2500. - 1400. * matrix.G * math.sin(gamma), 6)
        self.assertAlmostEqual(got["cl"] * q * matrix.WING_M2, 1400. * matrix.G * math.cos(gamma), 6)


class Table(unittest.TestCase):
    def row(self, name, group, delta, metric="fpm", status="within_tolerance_pending_log_review", **more):
        return dict(name=name, group=group, status=status, metric=metric, observed=500 + delta, expected=500.,
                    delta=delta, power_delta_pp=None if metric == "fpm" else .2, eta=.8, cl=.7, cd=.06,
                    rejections=[], **more)

    def test_summary_separates_fit_from_hold_and_skips_rejected_cards(self):
        text = matrix.table([
            self.row("a", "fit", 30.), self.row("b", "fit", -10.),
            self.row("c", "hold", 40., status="out_of_tolerance"),
            self.row("d", "hold", 900., status="rejected"),
            dict(name="e", group="hold", status="setup_failed", error="no simulator"),
        ])
        self.assertIn("fit fpm: n=2 mean +10.0 fpm, rms 22.4, worst +30.0", text)
        self.assertIn("hold fpm: n=1 mean +40.0 fpm, rms 40.0, worst +40.0", text)
        self.assertIn("| e | hold | setup_failed |", text)
        self.assertIn("| d | hold | rejected |", text)

    def test_a_tuned_card_is_marked_as_a_diagnostic(self):
        text = matrix.table([self.row("a", "fit", 5., settings={"x": 1.}, changes={"x": 1.})])
        self.assertIn("pass (diag)", text)
        self.assertIn('{"x": 1.0}', text)
        self.assertNotIn("fit fpm:", text)

    def test_supplement_and_mixed_builds(self):
        a = self.row("a","coverage",7.,version=137,acf="G")
        b = self.row("b","coverage",3.,version=138,acf="A")
        self.assertIn("coverage fpm: n=1",matrix.table([a]))
        self.assertNotIn("coverage fpm:",matrix.table([a,b]))
        self.assertIn("Mixed versions",matrix.table([a,b]))


if __name__ == "__main__":
    unittest.main()
