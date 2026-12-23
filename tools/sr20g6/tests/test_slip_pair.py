"""Bracketing, pedal readback and exclusions for steady simulated slips."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slip_pair as sp


def example(side=1):
    m = sp.m
    args = dict(mode="slip_pair", weight=3150, cg="aft", trim=.16, side=side,
                flaps=50, version=137, acf="trial", kias=84., set=None)
    seats, fuel = m.loading(3150, "aft")
    start = dict(phase="entry", time=2., hdg=359.8)
    j = dict(args=args, mode="slip_pair", version=137, acf="trial", restore_errors=[],
             before={m.c.LOCK: 0}, after={m.c.LOCK: 0, m.t.PAUSED: 1},
             request=dict(data=dict(aircraft=dict(path="trial"))),
             status="observation_pending_log_review", entries=[start], trace=[start],
             stations=[u*m.t.KG for u in seats], fuel=[u*m.t.KG for u in fuel])
    elevation = 1800.
    for i, phase in enumerate(sp.HOLD):
        for n in range(180):
            t = 2+(len(j["trace"])*.1)
            frac = sp.ramp((n-1)*.1)
            rud = (0, side*frac, side*(1-frac))[i]
            rate = (40., -120., 20.)[i]
            elevation += rate*.00508*.1
            j["trace"].append(dict(phase=phase, time=t, version=137, hdg=.04,
                                   running=1, active=1, lock=1, coupled=1, conflict=0, warning=0,
                                   sim_rate=1, ground_rate=1, paused=0, servos=0, path_override=0,
                                   prop_override=1, throttle_override=1, throttle=.69, trim=.16,
                                   cg_offset_m=sp.offset_m(3150, "aft"), kg=3150*m.t.KG, flaps=.5,
                                   stalled=0., element_alpha=[5., 7.], separated_elements=[],
                                   kias=84., kcas=84.5, tas_mps=47., bank=-5*rud, rudder=rud,
                                   beta=11*rud, aileron=-.68*rud, elevator=.05, rud_deg=rud*19.,
                                   elevation_m=elevation, pa_ft=elevation/.3048, fpm=rate, rpm=2500,
                                   shaft_w=80000., thrust_n=900., wind_mps=0.))
    return j


class MatchedSlip(unittest.TestCase):
    def test_both_directions_use_time_interpolated_neutral(self):
        for side in (-1, 1):
            z = sp.score(example(side))
            self.assertAlmostEqual(z["energy_penalty_fpm"], 150.)
            self.assertAlmostEqual(z["indicated_penalty_fpm"], 150.)
            self.assertAlmostEqual(z["max_heading_error"], .24)
            self.assertEqual(z["failures"], [])

    def test_movement_and_interrupted_control_invalidate_pair(self):
        for key, value in (("throttle", .7), ("time", .01), ("rudder", .5), ("kias", 85.),
                           ("beta", 5), ("fpm", -45), ("hdg", 2.), ("lock", 0), ("trim", .17),
                           ("conflict", 1), ("prop_override", 0), ("element_alpha", [float("nan")])):
            with self.subTest(key=key):
                j = example()
                j["trace"][340][key] = value
                with self.assertRaises(ValueError):
                    sp.score(j)
        j = example()
        j["trace"][360]["tas_mps"] += .3
        with self.assertRaises(ValueError):
            sp.score(j)
        j = example()
        del j["trace"][-41:]
        with self.assertRaises(ValueError):
            sp.score(j)

    def test_shaft_power_mismatch_or_transient_roll_stop_is_a_miss(self):
        j = example()
        for s in j["trace"]:
            if s["phase"] == "crossed":
                s["shaft_w"] += 2500
        j["trace"][218]["aileron"] = -1.
        self.assertEqual(sp.score(j)["failures"], ["Comparison drift", "Roll stop during entry or release"])

    def test_unexpected_direction_and_gain_are_preserved(self):
        j = example()
        for s in j["trace"]:
            if s["phase"] == "crossed":
                s["aileron"] *= -1.
                s["elevation_m"] = 1800.+s["time"]
        self.assertEqual(sp.score(j)["failures"], ["No energy penalty", "Unexpected control direction"])


if __name__ == "__main__":
    unittest.main()
