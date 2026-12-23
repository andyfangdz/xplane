"""Recompute the lever history and RPM settling without a simulator."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import governor_card as g


def card():
    weight = 3150
    station, fuel = g.m.LOADS[weight]
    args = dict(cg="mid", weight=weight, set=None, acf="trial", version=138, ramp=1.)
    entry = dict(version=138, running=1, active=1, coupled=1, lock=1, prop_override=1, throttle_override=1,
                 paused=0, servos=0, conflict=0, path_override=0, warning=0, wind_mps=0., trim=.16, flaps=0.,
                 kg=weight*g.t.KG, cg_offset_m=g.offset_m(weight, "mid"), stalled=0., kias=100., bank=0.,
                 fpm=500, pa_ft=3100, rpm=2500, g=1, beta=0., throttle=.6, time=0., mixture=1., shaft_w=140000.,
                 map_inhg=23., actual_blade=16., fuel_kg_s=.01)
    rows = [entry]
    for phase, end, duration in g.STEPS:
        ramp = duration or args["ramp"]
        initial = rows[-1]["throttle"]
        for i in range(1, int(10*(ramp+7))+1):
            lever = initial + min(i/(ramp*10), 1.)*(end-initial)
            power = 2700 if end == 1 else 2500
            rows.append(dict(entry, phase=phase, time=len(rows)/10., lever_request=lever, governor_rpm=power,
                             throttle=rows[-1].get("lever_request", initial), rpm=power))
    # The first read after the previous command reflects the last step.
    return dict(args=args, trace=rows, entries=[entry], version=138, acf="trial",
                after={g.t.PAUSED: 1, g.m.c.LOCK: 0}, before={}, restore_errors=[],
                stations=[x*g.t.KG for x in station["mid"]], fuel=[x*g.t.KG for x in fuel],
                status="observation_pending_log_review", request=dict(data=dict(aircraft=dict(path="trial"))))


class Reversals(unittest.TestCase):
    def test_reduction_and_governed_detent(self):
        sample = card()
        result = g.score(sample)
        self.assertEqual(result["errors"], [])
        self.assertEqual([r["target"] for r in result["phases"]], [2500, 2700, 2500, 2500, 2700, 2500])
        sample["trace"][-2]["rpm"] = 2530.
        self.assertEqual(g.score(sample)["errors"], ["return"])

    def test_isolated_peak_and_bad_setup(self):
        sample = card()
        sample["trace"][110]["rpm"] = 2740.
        self.assertEqual(g.score(sample)["errors"], ["advance"])
        for key, value in (("mixture", .8), ("time", -1.), ("throttle", .1),
                           ("prop_override", 0), ("rpm", float("nan"))):
            with self.subTest(key=key):
                invalid = card()
                invalid["trace"][10][key] = value
                with self.assertRaises((RuntimeError, ValueError)):
                    g.score(invalid)
