"""Distinguish climb from airspeed change and from nonstandard pressure height."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import climb_motion as c


def profile():
    times = [i+(.1 if i % 2 else 0.) for i in range(15)]
    samples = [dict(time=4567.+t, elevation_m=(4000.+10*t)*.3048, pa_ft=3000.+9*t,
                    tas_mps=(2400.+2.*9.80665*.3048*t)**.5, fpm=601.) for t in times]
    return dict(samples=samples, comparison=dict(metric="fpm", expected=dict(fpm=580.)))


class Motion(unittest.TestCase):
    def test_use_measured_times_and_keep_pressure_separate(self):
        card = profile()
        data = c.measure(card)
        for key, value in dict(height=600., pressure=540., kinetic=60., indicated=601.,
                               height_error=20., indicated_error=21., pressure_error=-40.).items():
            self.assertAlmostEqual(data[key], value)
        self.assertEqual(card["comparison"]["expected"]["fpm"], 580.)

    def test_flat_or_falling_speed_contributes_independently(self):
        card = profile()
        for r in card["samples"]:
            r["tas_mps"] = 50.
        self.assertEqual(c.measure(card)["kinetic"], 0.)
        card["samples"][-1]["tas_mps"] = 49.
        self.assertLess(c.measure(card)["kinetic"], 0.)
        self.assertAlmostEqual(c.measure(card)["height"], 600.)

    def test_proposed_fade_is_monotone_and_bounded(self):
        previous = .17
        for i in range(1001):
            j = i/1000.
            original, proposed = c.shares(j)
            self.assertLessEqual(original, proposed)
            self.assertLessEqual(proposed, previous)
            self.assertLessEqual(proposed-original, .015)
            if j <= .44 or j >= .75:
                self.assertEqual(proposed, original)
            previous = proposed

    def test_prediction_is_a_change_to_the_original_loss(self):
        card = profile()
        card["comparison"]["delta"] = 21.
        for r in card["samples"]:
            r.update(tas_mps=49., thrust_n=2300., rpm=2700., kg=1200.)
        d = c.estimate(card)
        self.assertAlmostEqual(d["loss_fpm"], d["fpm_per_pct"]*1.5)
        self.assertAlmostEqual(d["projected_error"], 21.-d["loss_fpm"])
        for r in card["samples"]:
            r["tas_mps"] = 35.
        self.assertEqual(c.estimate(card)["loss_fpm"], 0.)
        card["samples"][3]["thrust_n"] = -10.
        with self.assertRaises(ValueError):
            c.estimate(card)

    def test_missing_or_corrupt(self):
        for key, value in (("time", 4567.), ("time", float("inf")), ("tas_mps", -49.),
                           ("elevation_m", float("nan")), ("fpm", float("nan"))):
            card = profile()
            card["samples"][1][key] = value
            with self.assertRaises(ValueError):
                c.measure(card)
        card = profile()
        card["samples"].pop()
        with self.assertRaises(ValueError):
            c.measure(card)
        with self.assertRaises(ValueError):
            c.analyze([])


if __name__ == "__main__":
    unittest.main()
