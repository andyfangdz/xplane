"""Continuous descent, exact crossings and whole-profile comparisons."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import glide_profile as gp
import glide_track as gt
from test_glide_polar import card, idle_card


def profile(idle=False, weight=3150):
    j = idle_card(weight) if idle else card(weight,gp.g.BEST_KIAS[weight])
    r = j["trace"][-1]
    trace = [] if idle else [dict(j["trace"][0],pa_ft=8100.,elevation_m=8100.*gp.FT,yaw_in=0.)]
    for i in range(2015):
        t = i*.15
        pa = 8020.8-20*t
        trace.append(dict(r,time=t+6,elevation_m=pa*gp.FT,pa_ft=pa,drag_ratio=.38,roll_in=0.,yaw_in=0.,
                          local_vx=180*gp.FT,local_vz=0.,local_vy=-20*gp.FT,vertical_mps=-20*gp.FT,
                          longitude=0.,latitude=math.degrees(t*180*gp.FT/6371000)))
    return dict(j,status="profile_pending_log_review",trace=trace,pilot_sha256="underlying pilot")


class ContinuousGlide(unittest.TestCase):
    def test_pedal_feedback_opposes_slip_without_steering_the_path(self):
        for sign in (-1,1):
            trim = 0.
            for _ in range(120):
                trim,command = gp.pedal(sign*2.,.15,trim)
                self.assertLess(command*sign,0.)
                self.assertLessEqual(abs(trim),.20)
                self.assertLessEqual(abs(command),.4)
            self.assertAlmostEqual(trim,-sign*.2)
            self.assertEqual(gp.pedal(sign*30.,.1,trim)[1],-sign*.4)

    def test_rudder_series_has_distinct_identity_and_bounded_input(self):
        a = profile()
        a["measurement"] = gp.score(a)
        b = profile(idle=True)
        b["coordinate"] = True
        for row in b["trace"]:
            row["yaw_in"] = -.039
        b["measurement"] = gp.score(b)
        z = gt.assess(b)
        self.assertTrue(z["coordinate"])
        self.assertAlmostEqual(z["mean_rudder"],-.039)
        with self.assertRaisesRegex(ValueError,"Mixed"):
            gp.compare([("neutral",a),("feedback",b)])
        b["trace"][500]["yaw_in"] = .402
        with self.assertRaisesRegex(ValueError,"rudder"):
            gp.score(b)
        del b["trace"][500]["yaw_in"]
        with self.assertRaisesRegex(ValueError,"rudder"):
            gp.score(b)
        b["trace"][500]["yaw_in"] = -.039
        b["coordinate"] = "False"
        with self.assertRaisesRegex(ValueError,"rudder"):
            gp.score(b)

    def test_compare_straight_path_and_range_without_credit_for_unrecorded_rudder(self):
        self.assertAlmostEqual(gt.change(350.,10.),20.)
        self.assertAlmostEqual(gt.change(5.,350.),-15.)
        j = profile()
        j["measurement"] = gp.score(j)
        z = gt.assess(j)
        self.assertAlmostEqual(z["displacement_ratio"],9.)
        self.assertAlmostEqual(z["drift_deg"],0.)
        self.assertAlmostEqual(z["path_nm"],z["displacement_nm"])
        j["trace"][500]["yaw_in"] = .1
        with self.assertRaisesRegex(ValueError,"rudder"):
            gt.assess(j)

    def test_four_matched_profiles(self):
        cards = []
        for weight in (2600,3150):
            for idle in (False,True):
                j = profile(idle,weight)
                j["measurement"] = gp.score(j)
                cards.append((str(len(cards)),j))
        m = gp.compare(cards)
        self.assertEqual(len(m["comparisons"]),14)
        self.assertAlmostEqual(m["minimum_idle_margin"],0.)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            gp.compare([cards[0],cards[0]])
        with self.assertRaisesRegex(ValueError,"Need one"):
            gp.compare(cards[:2])
        cards[1][1]["pilot_sha256"] = "different"
        with self.assertRaisesRegex(ValueError,"Mixed"):
            gp.compare(cards)
        cards[0][1]["measurement"]["total"]["geometric"] = 10.
        with self.assertRaisesRegex(ValueError,"differ"):
            gp.compare(cards)

    def test_complete_path(self):
        for idle in (True,False):
            m = gp.score(profile(idle))
            self.assertEqual(len(m["bands"]),6)
            self.assertAlmostEqual(m["total"]["geometric"],9.)
            self.assertAlmostEqual(m["total"]["seconds"],300.)
            for p in m["bands"]:
                self.assertAlmostEqual(p["energy"],9.)
                self.assertAlmostEqual(p["seconds"],50.)
                self.assertAlmostEqual(p["sink_fpm"],1200.)

    def test_every_interval_is_required(self):
        j = profile()
        for k,v in (("time",8.),("prop_rpm",0),("kias",99.),("fuel_kg_s",.01),("warning",1),
                    ("lock",0),("pitch",16.),("elevation_m",5000.),("drag_ratio",float("nan"))):
            with self.subTest(key=k):
                r = j["trace"][1121]
                old = r[k]
                r[k] = v
                with self.assertRaises(ValueError):
                    gp.score(j)
                r[k] = old
        with self.assertRaises(ValueError):
            gp.score(dict(j,trace=j["trace"][:-100]))
        with self.assertRaises(ValueError):
            gp.score(dict(j,trace=j["trace"][:200]+j["trace"][204:]))


if __name__ == "__main__":
    unittest.main()
