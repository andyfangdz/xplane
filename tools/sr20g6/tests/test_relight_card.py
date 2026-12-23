"""Synthetic airborne recovery checks, no simulator access."""
from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import relight_card as r
from test_glide_polar import card


def observation():
    j = card()
    for s in j["trace"]:
        s.update(drag_ratio=.38,windmill_loss=.38,conflict=0,governor_rpm=0.,
                 gov_rad_s=2000*math.pi/30,prop_handle=2000*math.pi/30)
    b = j["trace"][-1]
    j.update(status="relight_pending_log_review",restore_mixture_s=b["time"])
    for i in range(1,121):
        s = dict(b,time=b["time"]+i/10,mixture=.8,mixture_engine=.8)
        if i >= 2:
            s.update(running=1,fuel_kg_s=.001)
        if i >= 3:
            s.update(coupled=1,prop_override=1,throttle_override=1,governor_rpm=2500.,
                     rpm=2250.,drag_ratio=r.IDLE,windmill_loss=r.IDLE)
        j["trace"].append(s)
    return j


class Recovery(unittest.TestCase):
    def test_flag_return_and_idle_are_separate(self):
        m = r.score(observation())
        self.assertAlmostEqual(m["combustion_s"],.2)
        self.assertAlmostEqual(m["both_overrides_s"],.3)
        self.assertAlmostEqual(m["idle_s"],.3)
        self.assertAlmostEqual(m["native_demand_rpm"],2000.)
        self.assertEqual(m["failures"],[])

    def test_intermittent_loss_or_stale_friction_is_a_miss(self):
        for key,value in (("coupled",0),("windmill_loss",.38),("drag_ratio",.38),("prop_override",0),
                          ("throttle_override",0),("fuel_kg_s",0.),("governor_rpm",0.)):
            j = observation()
            j["trace"][-51][key] = value
            self.assertIn("Interruption after recovery",r.score(j)["failures"])

    def test_unverified_transition_is_rejected(self):
        for key,value in (("time",0),("starter",1),("conflict",1),("paused",1),("path_override",1),
                          ("rpm",0.),("wind_mps",5.),("throttle",.5)):
            j = observation()
            j["trace"][-40][key] = value
            with self.assertRaises(ValueError):
                r.score(j)
        j = observation()
        j["trace"][70]["fuel_kg_s"] = .001
        with self.assertRaises(ValueError):
            r.score(j)
        j = observation()
        j["after"]["x"] = 1.
        with self.assertRaises(ValueError):
            r.score(j)


if __name__ == "__main__":
    unittest.main()
