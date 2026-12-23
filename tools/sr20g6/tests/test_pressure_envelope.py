"""Separate the airframe's stopped MAP error from the display comparison."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pressure_envelope as env
from test_rest_pressure import fixture


def fixed(field="KSLC", qnh=env.p.STD, deficit=.974, corrected=True):
    d = fixture(qnh=qnh, field=field)
    d.update(sources=env.sources(), captures={})
    for i, r in enumerate(d["trace"]):
        air = r["ambient_pa"]/env.p.PA_PER_INHG
        raw = air-deficit
        r.update(map_inhg=raw, gauge_map_inhg=raw, field_map_inhg=raw, time=i*.2,
                 eis_map_inhg=air if corrected else raw)
    d["trace"] = [dict(d["trace"][0], time=i*.2) for i in range(-40, 0)]+d["trace"]
    return d


class Envelope(unittest.TestCase):
    def test_known_discrepancy_replays_as_failure(self):
        d = fixed(corrected=False)
        r = env.measure(d)
        self.assertFalse(r["within_tolerance"])
        self.assertAlmostEqual(r["indicated_minus_local"], -.974)
        self.assertLess(r["raw_minus_ratio"], -.1)
        d.update(result=r, status=env.outcome(r))
        self.assertEqual(env.review(d), r)
        d["status"] = "within_tolerance_pending_log_review"
        with self.assertRaises(ValueError):
            env.review(d)

    def test_different_raw_values_and_pressure(self):
        for field in ("KCDW", "KSLC"):
            for qnh in (983., env.p.STD, 1040.):
                for deficit in (0., .974, 1.03):
                    x = env.measure(fixed(field, qnh, deficit))
                    self.assertAlmostEqual(x["raw_minus_local"], -deficit)
                    self.assertTrue(x["within_tolerance"])

    def test_one_bad_sample_is_not_averaged_out(self):
        d = fixed()
        d["trace"][-3]["eis_map_inhg"] += .01
        self.assertFalse(env.measure(d)["within_tolerance"])

    def test_invalid_controls_and_weather_fail_closed(self):
        for key, val in (("applied", 0), ("mp_fault", 6), ("gea_fault", 6), ("starter", 1), ("running", 1),
                         ("ambient_pa", 101325.), ("parked", 0), ("rpm", -2), ("gauge_map_inhg", 30.),
                         ("field_map_inhg", 0), ("pressure_alt_ft", 1220.), ("eis_map_inhg", float("nan"))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                d = fixed()
                d["trace"][-1][key] = val
                env.measure(d)
        with self.assertRaises(ValueError):
            d = fixed(qnh=983.)
            d["weather_after"][env.p.WEATHER[0]] = 98300.
            env.measure(d)


if __name__ == "__main__":
    unittest.main()
