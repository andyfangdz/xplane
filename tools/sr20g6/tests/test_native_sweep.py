"""A parked comparison must distinguish actual throttle use from lever travel."""
from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_sweep as s


def card():
    base = {k: 0. for k in s.REFS}
    base.update(aircraft_match=1, version=138, rate=1, gear=1, enabled=1)
    rows = []
    for step, demand in enumerate(s.DEMANDS):
        speed = (2500+200*demand)*math.pi/30
        for _ in range(18):
            rows.append(dict(base, step=step, time=len(rows)/10, throttle=demand, thro_in=demand,
                             thro_use=min(1., demand/.875), gov_rad_s=speed, prop_handle=speed))
    return dict(trace=rows, version=138, acf="trial", request=dict(data=dict(aircraft=dict(path="trial"))),
                before={s.t.THROTTLE: .1}, after={s.t.PAUSED: 1, s.t.THROTTLE: .1})


class Fallback(unittest.TestCase):
    def test_native_command_is_recorded(self):
        z = s.score(dict(card(), field_schedule=True))
        self.assertFalse(z["failures"])
        self.assertAlmostEqual(z["points"][0]["gov"], 2500.)
        self.assertAlmostEqual(z["points"][5]["gov"], 2700.)

    def test_stuck_effective_throttle_with_valid_inputs(self):
        j = card()
        for row in j["trace"]:
            row["thro_use"] = .5
        self.assertEqual(len(s.score(j)["failures"]), 2)

    def test_inherited_map_is_monotonic_but_misses_both_field_targets(self):
        j = card()
        for row in j["trace"]:
            row["thro_use"] = min(1., row["throttle"]*1.4)
            row["gov_rad_s"] = row["prop_handle"] = (2000+700*row["throttle"])*math.pi/30
        self.assertFalse(s.score(j)["failures"])
        self.assertEqual(len(s.score(dict(j, field_schedule=True))["failures"]), 2)

    def test_disturbed_or_incomplete_sweep_is_invalid(self):
        for key, value in (("gear", 0), ("prop_override", 1), ("key", 1), ("running", 1),
                           ("speed", math.nan), ("throttle", .6), ("conflict", 1), ("step", 8)):
            j = card()
            j["trace"][16][key] = value
            with self.assertRaises((ValueError, RuntimeError)):
                s.score(j)
        j = card()
        j["after"][s.t.THROTTLE] = .5
        with self.assertRaises(ValueError):
            s.score(j)


if __name__ == "__main__":
    unittest.main()
