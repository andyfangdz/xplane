"""Synthetic evidence for the windmilling-glide comparison."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import glide as g
import glide_polar as polar
from test_glide import windmill_trace


def card(weight=3150, kias=100, start=5):
    target = dict(kias=kias, weight=weight, window=10., flaps=0.)
    loads, fs = g.LOADINGS[weight]
    rows = [dict(r, time=r["time"]+start, fs=fs, kias=kias, kg=weight*g.t.KG, paused=0, lock=1,
                 servos=0, path_override=0, warning=0, pitch=1., groundspeed=45.,
                 latitude=r["latitude"]*45/55) for r in windmill_trace()]
    acf = "Aircraft/SR20 G6 Field Trials/r138a/SR20_G6.acf"
    return dict(acf=acf,version=118,script_sha256="test",request=dict(data=dict(aircraft=dict(path=acf))),
                status="windmill_observation_pending_log_review",restore_errors=[],
                before={"x":0},after={"x":0,g.t.PAUSED:1},windmill=True,flaps_pct=0,
                window_s=10.,target_kias=kias,target_fs=fs,weight_lb=weight,
                cutoff_s=3.,windmill_s=4.,measurement=g.measure(rows,True,target),
                trace=[dict(rows[0],time=2.,running=1,fuel_kg_s=.001),*rows],
                **{k+"_kg":[v*g.t.KG for v in w] for k,w in loads.items()})


def idle_card(weight=3150, ratio=9.1):
    kias = g.BEST_KIAS[weight]
    j = card(weight,kias)
    del j["cutoff_s"],j["windmill_s"]
    rows = [dict(r, running=1, coupled=1, prop_override=1, throttle_override=1, mixture=.8,
                 mixture_engine=.8, fuel_kg_s=.001, groundspeed=ratio*5, latitude=r["latitude"]*ratio/9)
            for r in j["trace"][1:]]
    m = g.measure(rows,False,dict(weight=weight,kias=kias,flaps=0.,window=10.))
    return dict(j, windmill=False, status="idle_observation_pending_log_review", trace=rows,measurement=m)


class Polar(unittest.TestCase):
    def test_idle_and_windmill_are_required_at_each_weight(self):
        cases = [(str(i),card(weight,kias,5+i)) for i,(weight,kias) in enumerate(
            (w,k) for w,s in polar.SPEEDS.items() for k in s)]
        cases.extend([("heavy",idle_card()),("light",idle_card(2600))])
        self.assertFalse(polar.evaluate(cases)["passed"])
        self.assertFalse(polar.evaluate(cases[:-1],paired=True)["passed"])
        report = polar.evaluate(cases,paired=True)
        self.assertTrue(report["passed"])
        self.assertEqual(len(report["idle_checks"]),2)
        self.assertIsNone(report["idle"][0]["pass_at_reference"])
        cases.append(("repeat",idle_card(2600,8.98)))
        report = polar.evaluate(cases,paired=True)
        self.assertFalse(report["passed"])
        check = next(c for c in report["idle_checks"] if c["weight"] == 2600)
        self.assertAlmostEqual(check["margin"],-.02)

    def test_idle_requires_actual_combustion_and_ownership(self):
        j = idle_card()
        j["windmill"] = None
        self.assertEqual(len(polar.evaluate([("bad",j)],paired=True)["rejected"]),1)
        for key,value in (("fuel_kg_s",0),("mixture",0),("starter",1),("running",0),
                          ("throttle_override",0),("fuel_flow_override",1),("time",0)):
            with self.subTest(key=key):
                j = idle_card()
                j["trace"][-1][key] = value
                with self.assertRaises(ValueError):
                    polar.score(j,windmill=False)

    def test_both_weights_and_repeats(self):
        cases = [(str(i),card(weight,kias,5+i)) for i,(weight,kias) in enumerate(
            (w,k) for w,s in polar.SPEEDS.items() for k in s)]
        self.assertTrue(polar.evaluate(cases)["passed"])
        self.assertFalse(polar.evaluate(cases[:-1])["passed"])
        bad = cases[0][1]
        bad["measurement"]["windmill_glide_ratio"] = 9.8
        report = polar.evaluate(cases)
        self.assertFalse(report["passed"])
        self.assertEqual(len(report["rejected"]),1)

    def test_no_mixing_or_reusing_evidence(self):
        a, b = card(), card()
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            polar.evaluate([("a",a),("b",b)])
        b["version"] += 1
        with self.assertRaisesRegex(ValueError,"Mixed"):
            polar.evaluate([("a",a),("b",b)])

    def test_bad_configuration_or_controls(self):
        for key,value in (("rpm",float("nan")),("warning",1),("wind_mps",1),("servos",1),
                          ("throttle_override",1),("fuel_kg_s",.001),("kg",0),("prop_rpm",0),
                          ("fs",140),("running",1)):
            with self.subTest(key=key):
                trial = card()
                trial["trace"][-1][key] = value
                with self.assertRaises(ValueError):
                    polar.score(trial)
        trial = card()
        trial["after"]["x"] = 1
        with self.assertRaises(ValueError):
            polar.score(trial)


if __name__ == "__main__":
    unittest.main()
