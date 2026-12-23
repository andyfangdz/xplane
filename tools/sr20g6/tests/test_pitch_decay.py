"""Matched input, data quality and damping analysis tests."""
from copy import deepcopy
from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pitch_decay as p
from maneuver_checks import c, t


def flight(direction):
    entry = dict(time=0., phase="climb_100", active=1, coupled=1, conflict=0, version=137,
                 sim_rate=1, ground_rate=1, actual_rate=1., prop_override=1, throttle_override=1,
                 lock=1, servos=0, path_override=0, paused=0, wind_mps=0., flaps=0., trim=.16,
                 throttle=1., running=1, warning=0, stalled=0., bank=0., cg_offset_m=p.offset_m(3150, "mid"),
                 kg=3150*t.KG, kias=100., elevator=-.1, alt_ft=6100.)
    trace = [entry] + [dict(entry, time=i*.1, phase="pulse", elevator=-.1+direction) for i in range(1, 16)]
    for i in range(1, 901):
        time = i*.1
        speed = 100.-time*.014 - direction*85*math.sin(time*math.pi/12)*math.exp(-time/70.)
        trace.append(dict(entry, time=1.5+time, phase="release", kias=speed, alt_ft=6100.+10.*time))
    return dict(mode="stability", version=137, acf="SR20", status="observation_pending_log_review",
                script_sha256="example", restore_errors=[], before={c.LOCK: 0}, after={c.LOCK: 0, t.PAUSED: 1},
                request={"data": {"aircraft": {"path": "SR20"}}}, stations=[335*t.KG, 295*t.KG, 0.],
                fuel=[168*t.KG, 168*t.KG], trace=trace, summary={"points": {"100": {"elevator": {"mean": -.1}}}},
                args=dict(weight=3150, cg="mid", set=None, ramp=0., pulse=direction, kias=95.,
                          flaps=0, trim=.16, release_seconds=90., acf="SR20", version=137, baseline=False))


class Damping(unittest.TestCase):
    def test_unperturbed_climb_separates_drift(self):
        pair = [("push", flight(-.04)), ("pull", flight(.04))]
        original = p.evaluate(pair)
        plain = flight(0.)
        result = p.evaluate(pair, reference=("plain", plain))
        self.assertEqual(original["half_difference"], result["half_difference"])
        self.assertAlmostEqual(result["comparison"]["mean_minus_reference_rms_kt"], 0., places=10)
        self.assertAlmostEqual(result["comparison"]["reference_end_kt"], 100-90*.014)
        self.assertGreater(result["comparison"]["pull_minus_reference_kt"], 2.)
        for r in plain["trace"][16:]:
            r["kias"] += .6
        check = p.evaluate(pair, reference=("plain", plain))["comparison"]
        self.assertAlmostEqual(check["largest_difference_kt"], -.6)
        self.assertAlmostEqual(check["mean_minus_reference_rms_kt"], .6*math.sqrt(360/361))

    def test_require_matched_zero_input(self):
        pair = [("push", flight(-.04)), ("pull", flight(.04))]
        with self.assertRaises(ValueError):
            p.pulse(flight(0.))
        for kind in ("input", "aircraft", "height", "invalid", "drift", "time"):
            plain = flight(.04 if kind == "input" else 0.)
            if kind == "aircraft":
                plain["script_sha256"] = "other"
            if kind == "height":
                plain["trace"][0]["alt_ft"] += 31.
            if kind == "invalid":
                plain["trace"][0]["alt_ft"] = math.nan
            if kind == "drift":
                plain["trace"][5]["elevator"] += .004
            if kind == "time":
                plain["trace"].pop()
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                p.evaluate(pair, reference=("plain", plain))

    def test_measured_period_and_growth(self):
        a, b = flight(-.04), flight(.04)
        report = p.evaluate([("a", a), ("b", b)])
        change = report["half_difference"]
        self.assertGreater(len(change["periods_s"]), 2)
        self.assertTrue(all(abs(s-24) < .5 for s in change["periods_s"]))
        self.assertGreater(len(change["cycle_ratios"]), 2)
        self.assertTrue(all(abs(s-math.exp(-24/70)) < .02 for s in change["cycle_ratios"]))
        self.assertLess(change["final_to_first"], .5)
        self.assertEqual(report["push"]["height_gain_ft"], 900.)
        self.assertEqual(p.turning_points([0., .1, 0., .08, -.01]), [])
        self.assertIsNone(p.response([0.]*361)["final_to_first"])

    def test_late_deviation_is_not_in_original_screen(self):
        card = flight(.04)
        self.assertIsNone(p.pulse(card)["first_outside_s"])
        card["trace"][315]["kias"] = 105.5
        result = p.pulse(card)
        self.assertEqual(result["first_outside_s"], 30.)
        self.assertEqual(result["peak_speed_s"], 30.)
        self.assertEqual(result["max_kias"], 105.5)
        self.assertLess(result["max_first_18"], 105.)

    def test_bad_input_or_clock(self):
        card = flight(-.04)
        for key, value in (("time", -1.), ("lock", 0), ("trim", .18), ("elevator", -.08),
                           ("warning", 1), ("coupled", 0), ("kias", float("nan")),
                           ("sim_rate", 2), ("throttle_override", 0), ("ground_rate", 2)):
            wrong = deepcopy(card)
            wrong["trace"][600][key] = value
            with self.assertRaises(ValueError):
                p.pulse(wrong)
        with self.assertRaises(ValueError):
            p.evaluate([("a", card), ("b", card)])
        with self.assertRaises(ValueError):
            p.pulse(dict(card, trace=card["trace"][:-1]))
        for i in (6, 45):
            wrong = deepcopy(card)
            wrong["trace"][i]["time"] = wrong["trace"][i-1]["time"]
            with self.assertRaises(ValueError):
                p.pulse(wrong)


if __name__ == "__main__":
    unittest.main()
