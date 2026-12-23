"""Directional thresholds, time bounds and power readback for roll and yaw."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lateral_review as review


def roll():
    return [dict(bank=-30+60*i/40, time=i*.1, throttle=.63, beta=1., rudder=0.,
                 kias=78., P=15, rpm=2350., fpm=0., warning=0, stalled=0.,
                 aileron=1. if i else 0.) for i in range(41)]


def slip():
    return {i: [dict(time=j*.1, rudder=i/4., throttle=.51, bank=-i, beta=i, fpm=-100*i,
                     elevation_m=1800.-100*i*j*.1*.00508, tas_mps=45.,
                     aileron=-.2*i, kias=78, hdg=(359+i)%360, stalled=0., warning=0)
                for j in range(91)] for i in range(5)}


def stabilized():
    return [dict(bank=-30., pitch=0., time=i/10., throttle=1., beta=.1, kias=81.,
                 P=0., Q=3., R=-3.*3.**.5, warning=0, stalled=0.) for i in range(40)]


class Lateral(unittest.TestCase):
    def test_replay_checks_the_entire_three_second_turn(self):
        def check(rows):
            review.steady_entry(rows, rows[-1], {"time": 4.}, "takeoff", -1, 1.)
        check(stabilized())
        with self.assertRaises(ValueError):
            check(stabilized()[-30:])
        for key, val in (("Q", 6.), ("P", -2.1), ("bank", -28.), ("throttle", .8),
                         ("kias", 84.4), ("warning", 1), ("time", .5)):
            with self.subTest(key=key):
                rows = stabilized()
                rows[15][key] = val
                with self.assertRaises(ValueError):
                    check(rows)

    def test_bracket_retains_original_limit(self):
        rows = roll()
        def result():
            return review.reversal(rows, 1, "approach", False, .63)
        self.assertEqual(result()["seconds"], 4.)
        self.assertFalse(result()["failures"])
        self.assertTrue(result()["margin_under_one_sample"])
        rows[-1]["time"] += .02
        self.assertTrue(result()["straddles"])
        self.assertEqual(result()["failures"], ["roll time"])
        rows[20]["throttle"] = .61
        with self.assertRaises(ValueError):
            result()

    def test_first_sample_above_target_and_rudder(self):
        rows = roll()
        with self.assertRaises(ValueError):
            review.reversal(rows, 1, "approach", True, .63)
        for r in rows[1:]:
            r["rudder"] = -.05
        self.assertFalse(review.reversal(rows, 1, "approach", True, None)["failures"])
        rows[-2]["bank"] = 31
        with self.assertRaises(ValueError):
            review.reversal(rows, 1, "approach", True, None)

    def test_actual_aileron_readback_after_first_sample(self):
        for sign in (-1, 1):
            rows = roll()
            for row in rows[1:]:
                row.update(ail_l=12.5*sign, ail_r=-12.5*sign, rud_deg=-sign,
                           shaft_w=74569.9872, beta=-3.*sign, P=17.*sign)
            values = review.roll_surfaces(rows, sign)
            self.assertEqual(values["samples"], 40)
            self.assertEqual(values["max_aileron_error_deg"], 0.)
            self.assertEqual(values["peak_rudder_deg"], 1.)
            self.assertEqual(values["mean_rate"], 17.)
            self.assertEqual(values["mean_adverse_beta"], 3.)
            self.assertAlmostEqual(values["mean_hp"], 100.)
            rows[9]["ail_r"] = -10.*sign
            self.assertEqual(review.roll_surfaces(rows, sign)["max_aileron_error_deg"], 2.5)
            rows[10]["rud_deg"] = float("nan")
            with self.assertRaises(ValueError):
                review.roll_surfaces(rows, sign)

    def test_slip_crosses_north_and_tracks_aileron_limit(self):
        rows = slip()
        def result():
            return review.slip(rows, dict(hdg=359., throttle=.51), 1, 100)
        self.assertAlmostEqual(result()["aileron_margin"], .2)
        self.assertEqual(result()["drift"], 4)
        self.assertAlmostEqual(result()["energy_loss_fpm"], 400.)
        self.assertFalse(result()["failures"])
        for r in rows[4]:
            r.update(beta=-1., aileron=-1.)
        self.assertEqual(result()["failures"], ["reversal", "aileron stop"])
        rows[4][50]["rudder"] -= .1
        with self.assertRaises(ValueError):
            result()

    def test_descent_into_speed_preserves_energy_height(self):
        rows = [dict(time=i/10., elevation_m=300.-i*.1, tas_mps=(1600.+2*9.80665*i*.1)**.5)
                for i in range(50)]
        rates = review.energy_rate(rows)
        self.assertAlmostEqual(rates["energy_fpm"], 0.)
        self.assertAlmostEqual(rates["kinetic_fpm"], 1/.00508)
        self.assertGreater(rates["tas_change_mps"], 0.)
        self.assertAlmostEqual(review.energy_rate(rows[:1]+rows[2:])["energy_fpm"], 0.)
        with self.assertRaises(ValueError):
            review.energy_rate(rows[:1]+rows[3:])
        rows[25]["tas_mps"] = float("nan")
        with self.assertRaises(ValueError):
            review.energy_rate(rows)

    def test_slip_exposes_stops_before_and_inside_the_window(self):
        rows = slip()
        for i in (0, 1, 2, 10, 39, 40):
            rows[4][i]["aileron"] = -1.
        rows[4][40]["hdg"] = 359.
        measured = review.slip(rows, dict(hdg=359., throttle=.51), 1, 100)
        self.assertFalse(measured["failures"])
        self.assertGreater(measured["aileron_margin"], .19)
        self.assertAlmostEqual(measured["window_sample_margin"], 0.)
        self.assertEqual(measured["stop_samples"], 6)
        self.assertEqual(measured["window_stop_samples"], 1)
        self.assertAlmostEqual(measured["steps"][4]["longest_stop_observed_s"], .2)
        self.assertAlmostEqual(measured["steps"][4]["heading_span"], 4.)

    def test_repeats_have_separate_coverage(self):
        self.assertEqual(len(list(review.cases())), 12)
        centered = list(review.cases(centered=True))
        self.assertEqual(len(centered), 8)
        for name in ("takeoff", "approach"):
            self.assertEqual(centered.count(("roll", name, True, None)), 3)
        with self.assertRaises(ValueError):
            list(review.cases(fixed=True, centered=True))
        cases = list(review.cases(fixed=True))
        self.assertEqual(len(cases), 14)
        for name, lever in (("takeoff", 1.), ("approach", .63), ("approach", .30)):
            self.assertEqual(cases.count(("roll", name, False, lever)), 3)
