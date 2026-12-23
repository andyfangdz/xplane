"""Level-source comparisons with controlled synthetic instruments."""
from argparse import Namespace
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import altitude_source as alt
from test_attitude_card import fake


def card(weight=3150, cg="aft"):
    d = fake(weight, cg)
    d.update(request=alt.sm.request(Namespace(**d["args"])), sample_refs=alt.REFS,
             sources=alt.sources(), source_before=dict(alt.sm.ORIGINAL), source_after=dict(alt.sm.ORIGINAL),
             source_errors=[])
    t, p, v, sound = alt.t, 88600., 61., 337.
    cas = alt.m.stalls.kcas(v, p, sound)
    first = dict(d["trace"][0], phase="settle", ground=0, replay=0, blockage=0, alternate=0,
                 kcas=cas, tas_mps=v, pressure=p, sound=sound, local_vx=v, local_vy=0.,
                 alt_ft=1100/.3048, pa_ft=1100/.3048, oat_c=8., rho=p/(287.05*281.15),
                 **dict.fromkeys(alt.BARO, 29.92), **dict.fromkeys(alt.CABIN, 0.))
    rows = d["trace"] = [first]
    for label, (length, source) in alt.PHASES.items():
        kias = t.interpolate(alt.sc.CHARTS[source], cas)
        for _ in range(int(length*10)):
            sec = len(rows)/10
            # Offset each instrument differently. Only the switch response
            # should survive the comparison with surrounding normal holds.
            h = first["pa_ft"]+75*source
            rows.append(dict(first, phase=label, time=sec, running_s=sec+10, wall_s=sec+20,
                             local_x=sec*v, alternate=source, field_kcas=cas, field_kias=kias,
                             kias=kias, standby=kias, copilot=kias, ias_active=1, ias_override=1,
                             indicated_ft=h-6, copilot_ft=h+4, standby_ft=h-21+5*source,
                             vsi=0., vsi_right=0.))
    return d


class AltitudeSource(unittest.TestCase):
    def test_chart_alignment_and_sign(self):
        self.assertEqual(alt.correction("pfd", 0, 140, 5000), 0)
        self.assertEqual(alt.correction("standby", 0, 120, 5000), -13)
        self.assertEqual(alt.correction("pfd", 1, 100, 0), 52)
        self.assertEqual(alt.correction("pfd", 1, 120, 5000), 107)
        self.assertEqual(alt.correction("standby", 1, 140, 5000), 124)
        self.assertEqual(alt.correction("standby", 1, 130, 2500), (81+107+94+124)/4)
        self.assertEqual(alt.correction("standby", 0, 110, 2500), -6)

    def test_out_of_bounds_and_nonfinite(self):
        for speed, height in ((99, 0), (141, 0), (120, -1), (120, 5001), (math.nan, 0), (120, math.nan)):
            with self.subTest(speed=speed, height=height), self.assertRaises(ValueError):
                alt.correction("pfd", 1, speed, height)
        with self.assertRaises(ValueError):
            alt.correction("right", 1, 120, 3000)

    def test_repeat_and_gauge_specific_target(self):
        report = alt.score(card())
        self.assertTrue(report["nominal_book_weight"])
        self.assertFalse(report["ventilation_verified"])
        for cycle in report["cycles"]:
            self.assertEqual(cycle["measured_ft"], dict(pfd=75, right=75, standby=80))
            self.assertTrue(all(v == 0 for v in cycle["return_change_ft"].values()))
            self.assertNotIn("right", cycle["conditional_chart_ft"])
            self.assertAlmostEqual(cycle["conditional_chart_ft"]["pfd"], 103.14, delta=.02)
            # DA 3698, 111.02 normal and 120.02 alternate. Subtract the
            # negative normal standby correction from the alternate one.
            self.assertAlmostEqual(cycle["conditional_chart_ft"]["standby"], 97.52, delta=.02)
        self.assertFalse(alt.score(card(2600, "fwd"))["nominal_book_weight"])

    def test_unstable_or_mismatched_controls(self):
        for k, v in (("baro_stby", 30.), ("cabin_outlet", 3), ("cabin_blower", 1),
                     ("hot_air_ratio", math.nan), ("alt_ft", 4200), ("rho", 1.22),
                     ("local_vy", 2.), ("pa_ft", 3650), ("blockage", 6), ("kias", 111.),
                     ("standby_ft", math.nan), ("alternate", 0), ("ias_override", 0),
                     ("lock", 0), ("flaps", .5), ("wind_mps", 9.), ("sim_rate", 2.)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                d = card()
                [r for r in d["trace"] if r["phase"] == "repeat"][-1][k] = v
                alt.score(d)

    def test_wrong_source_or_restoration(self):
        d = card()
        d["sources"]["airspeed.csv"] = "other"
        with self.assertRaises(ValueError):
            alt.score(d)
        d = card()
        d["source_after"][alt.sc.SWITCH] = 1
        with self.assertRaises(ValueError):
            alt.score(d)
        d = card()
        d["trace"] = d["trace"][:-10]
        with self.assertRaises(ValueError):
            alt.score(d)


if __name__ == "__main__":
    unittest.main()
