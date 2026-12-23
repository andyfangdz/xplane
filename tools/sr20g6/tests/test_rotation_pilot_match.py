"""Keep the same observed departures for all choices at each clock offset."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_pilot_match as p


def flight(gain=7., rpm=2700., pitch=4.):
    return dict(to_cue_s=6, gain_5_kt=gain, rpm=rpm, pitch_2_deg=pitch,
                pitch_5_deg=pitch+2., pitch_0_deg=0., drop_deg=0.)


class PilotPairs(unittest.TestCase):
    def setUp(self):
        self.targets = {k: flight() for k in p.CHOICES.values()}
        self.targets["both"] = flight(gain=8., pitch=3.)

    def test_must_match_the_same_event(self):
        # This file has a match for every pilot, each on a different takeoff.
        data = [[flight(6.5), flight(8.5)]]
        result = p.common(self.targets, data)
        self.assertEqual(result, dict(events=0, files=0, estimates={}))
        data[0].append(flight(7., 2750.))
        self.assertEqual(p.common(self.targets, data)["events"], 1)
        data[0][-1]["rpm"] += .001
        self.assertEqual(p.common(self.targets, data)["files"], 0)
        self.assertEqual(p.common(self.targets, data, False)["files"], 1)

    def test_equal_file_weight_and_paired_absolute_error(self):
        data = [[flight(pitch=1.)]*8, [flight(pitch=2.), flight(pitch=4.)], [flight(pitch=5.)]]
        result = p.common(self.targets, data)
        self.assertEqual((result["files"], result["events"]), (3, 11))
        base = result["estimates"]["base"]["pitch_2_deg"]
        both = result["estimates"]["both"]["pitch_2_deg"]
        self.assertEqual((base["signed_deg"], base["absolute_deg"]), (1., 1.))
        self.assertEqual((both["signed_deg"], both["absolute_deg"]), (0., 2.))
        self.assertEqual(both["change_in_absolute_deg"], -1.)
        self.assertEqual(base["change_in_absolute_deg"], 0.)

    def test_fixed_clock_for_later_and_lower_cue(self):
        for weight, speed in ((2600, 63), (3150, 71)):
            pilot = p.takeoff.pilot_settings(weight, "later", "whole").copy()
            card = dict(weight_lb=weight, pilot=pilot, pilot_variant=False)
            self.assertEqual(p.pilot_case(card), (speed, "base"))
            pilot["rotate_kias"] += 2
            pilot["climb_pitch"] -= 2
            card["pilot_variant"] = True
            self.assertEqual(p.pilot_case(card), (speed, "both"))
            pilot["lift"] += .01
            with self.assertRaises(ValueError):
                p.pilot_case(card)

    def test_missing_coverage(self):
        self.targets.pop("base")
        with self.assertRaises(ValueError):
            p.common(self.targets, [])
        with self.assertRaises(ValueError):
            p.compare({}, {})
