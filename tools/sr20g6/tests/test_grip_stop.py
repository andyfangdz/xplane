"""Control range calculations and separation events without hardware."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import grip_stop as grip
from forces import telemffb_profile
from test_stall_gate import envelope_flight


def row(t, mode="profile", **extra):
    stop = grip.Endpoint(mode)
    return dict(time=t, elevator=stop.limit, elev_deg=stop.angle, elev_right_deg=stop.angle,
                bank=0., pitch=3., P=0., Q=0., R=0., beta=0., fpm=-900., pa_ft=5100.,
                g=1., warning=0, stalled=0.) | extra


class Travel(unittest.TestCase):
    def test_only_inputs_before_the_hold_count_toward_the_profile_screen(self):
        card = envelope_flight()
        card["script_sha256"] = "synthetic"
        self.assertEqual(grip.screen([("test", card)])["exceeds"], 0)
        approach = [r for r in card["trace"] if r["phase"] == "approach"]
        approach[0]["elevator"] = grip.CAP["profile"]+.001
        self.assertEqual(grip.screen([("test", card)])["exceeds"], 0)
        approach[0]["elevator"] += .002
        result = grip.screen([("test", card)])
        self.assertEqual(result["exceeds"], 1)
        self.assertAlmostEqual(result["runs"][0]["required_grip"], 1.003)
        with self.assertRaises(ValueError):
            grip.screen([("test", card), ("copy", card)])

    def test_direct_and_profile_are_separate_at_same_trim(self):
        settings = telemffb_profile.settings()
        points = json.loads(settings["joystick_trim_follow_curve_y"])["curves"][0]["points"]
        offset, = (p["offs"] for p in points if p["t"] == grip.TRIM)
        self.assertAlmostEqual(grip.CAP["profile"], 1.-offset)
        self.assertAlmostEqual(grip.Endpoint("profile").angle, -22.813795, places=5)
        self.assertEqual(grip.Endpoint("direct").angle, -25.)
        with self.assertRaises(ValueError):
            grip.Endpoint("profile").step(row(4., "direct"), 4.)
        self.assertEqual(len(set(grip.cases())), 16)

    def test_stop_needs_five_seconds_on_both_hinges_even_without_warning(self):
        endpoint = grip.Endpoint("profile")
        for i in range(65):
            extra = {"elev_right_deg": -20.} if i == 14 else {}
            self.assertIsNone(endpoint.step(row(i/10., **extra), 4+i/10.))
        self.assertEqual(endpoint.step(row(6.5), 10.5), "travel limit")

    def test_motion_and_flow_criteria_take_precedence_over_stop(self):
        endpoint = grip.Endpoint("direct")
        for i in range(50):
            self.assertIsNone(endpoint.step(row(i/10., "direct"), 4+i/10.))
        self.assertEqual(endpoint.step(row(5., "direct", stalled=.13), 9.), "separation and sink")
        self.assertEqual(endpoint.step(row(5., "direct", stalled=.13, Q=-5.), 9.), "break")
        self.assertEqual(endpoint.step(row(5., "direct", bank=28.), 9.), "early unload")
