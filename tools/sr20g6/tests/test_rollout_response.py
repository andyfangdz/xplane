"""Keep alternate post-contact inputs isolated from the runway pilots."""
import argparse
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rollout_response as r


class Inputs(unittest.TestCase):
    def test_floors(self):
        self.assertEqual(r.stick("original", .9, 0., .45), .45)
        self.assertEqual(r.stick("ease", .9, 0., .45), .9)
        self.assertAlmostEqual(r.stick("ease", .9, .5, .1), .7)
        self.assertEqual(r.stick("hold", .9, 3., .08), .9)
        self.assertEqual(r.stick("full", .9, 1., .1), 1.)
        for profile in r.OPTIONS:
            self.assertEqual(r.stick(profile, .9, 7., .2), .2)
            self.assertEqual(r.stick(profile, .9, 2., 1.), 1.)

    def test_invalid(self):
        for args in (("any", .9, 0., .45), ("hold", float("nan"), .5, .2),
                     ("ease", .9, -.5, 0.), ("full", .9, 1., 1.01)):
            with self.assertRaises(ValueError):
                r.stick(*args)

    def test_contact_only(self):
        demand = (.45, .1, .2, 0., .05, .05)
        with patch.object(r.Standard, "step", return_value=demand):
            for profile, initial in zip(r.OPTIONS, (.45, .9, .9, 1.)):
                p = r.PostContact(profile=profile)
                s = {"pitch_in": .9, "time": 80.}
                self.assertEqual(p.step(s, .05), demand)
                self.assertNotIn("normal_pitch", s)
                p.contact = 80.
                self.assertEqual(p.step(s, .05), (initial, *demand[1:]))
                self.assertEqual(s["normal_pitch"], demand[0])

    def test_reset_even_after_exception(self):
        with self.assertRaisesRegex(ValueError, "halt"):
            with r.use_pilot("ease"):
                self.assertEqual(r.landing.Pilot().profile, "ease")
                with self.assertRaises(RuntimeError):
                    with r.use_pilot("hold"):
                        self.fail("nested pilot")
                raise ValueError("halt")
        self.assertIs(r.landing.Pilot, r.Standard)

    def test_identical_config_except_profile(self):
        def case(profile):
            return r.configure(argparse.Namespace(version=138, acf=sorted(r.TRIALS)[0], profile=profile))
        a, b = case("original"), case("full")
        self.assertTrue(a["pilot_variant"] and not a["distance_eligible"])
        self.assertEqual({k for k in a if a[k] != b[k]}-{"started"}, {"post_contact"})
        self.assertEqual(a["roundout_ft"], 50.)
        self.assertEqual(a["pedal_rate"], .8)

    def test_refuse_ordinary_aircraft(self):
        with self.assertRaises(ValueError):
            r.configure(argparse.Namespace(version=138, acf="Aircraft/SR20 G6 Field Trials/r138v/SR20_G6.acf",
                                           profile="original"))


if __name__ == "__main__":
    unittest.main()
