"""A disabled Field flight must release actual overrides and restore the ACF."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import handover_card as h


def flight():
    args = dict(version=138, acf="trial", weight=3150, cg="mid", set=None, flaps=50)
    stations, fuel = h.m.LOADS[3150]
    entry = dict(version=138, time=5., phase="entry", aircraft_match=1, running=1, lock=1, paused=0,
                 servos=0, path_override=0, warning=0, conflict=0, kg=3150*h.t.KG, trim=.16,
                 cg_offset_m=h.offset_m(3150, "mid"), wind_mps=0., flaps=.5, kias=90., rpm=2450.,
                 bank=0., g=1., fpm=0., beta=0., pa_ft=4000., stalled=0., throttle=.5)
    trace = [entry]
    for phase, target, seconds in h.PHASES:
        for _ in range(round(seconds*10)):
            trace.append(dict(entry, time=round(trace[-1]["time"]+.1, 1), phase=phase,
                              standby_device=target, flap_cd=.062 if target else .0585,
                              flap_cm=-.4 if target else -.306, **dict.fromkeys(h.OWNER, target)))
    return dict(args=args, acf="trial", request={"data": {"aircraft": {"path": "trial"}}},
                entries=[entry], trace=trace, restore_errors=[], before={h.m.c.LOCK: 0},
                after={h.m.c.LOCK: 0, h.t.PAUSED: 1}, enabled_after=1, version=138,
                status="observation_pending_log_review", stations=[v*h.t.KG for v in stations["mid"]],
                fuel=[v*h.t.KG for v in fuel])


class Handover(unittest.TestCase):
    def test_native_commands_are_independent_of_actual_rpm(self):
        for schedule, demand, throttle in (("field", 2600, .5/.875), ("donor", 2350, .70)):
            j = flight()
            j["args"]["native_map"] = schedule
            for s in j["trace"]:
                s.update(gov_rad_s=demand*h.math.pi/30, thro_use=throttle)
            self.assertTrue(h.score(j)["native"]["map"]["passed"])
            j["args"]["native_map"] = "field" if schedule == "donor" else "donor"
            self.assertFalse(h.score(j)["native"]["map"]["passed"])
            j["trace"][308]["thro_use"] = float("nan")
            with self.assertRaises(ValueError):
                h.score(j)

    def test_readback_not_just_switch(self):
        self.assertEqual(h.score(flight())["native"]["flap_cm"], -.306)
        for i, key, value in ((130, "prop_override", 1), (130, "throttle_override", 1),
                              (130, "flap_cd", .062), (130, "standby_device", 1),
                              (140, "time", -1), (430, "electrics_ready", 0),
                              (430, "active", 0), (430, "running", 0)):
            with self.subTest(key=key):
                j = flight()
                j["trace"][i][key] = value
                with self.assertRaises((ValueError, RuntimeError)):
                    h.score(j)

    def test_no_credit_on_missing_restoration(self):
        for change in (dict(enabled_after=0), dict(restore_errors=["pilot"])):
            with self.assertRaises(ValueError):
                h.score(flight() | change)


if __name__ == "__main__":
    unittest.main()
