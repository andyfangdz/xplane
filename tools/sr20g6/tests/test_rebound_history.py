"""The network samples constrain the missing history without replacing the log."""
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rebound_history as h

VALUES = (.18, .26, 563.7313, 1115.2600, 771.)


def capture():
    trace, frames = [], []
    for i in range(93):
        x = .03 - max(0, i-74)*.0025
        x = max(x, 0.)
        s = -.05 - i*.0001
        row = dict(time=i*.03, sim_rate=1, ground_rate=1, paused=False, vertical_mps=.06,
                   wheels_off=int(i >= 80), tire_deflection_left=x, tire_deflection_right=x,
                   deflection_rate_mps_left=s, deflection_rate_mps_right=s)
        trace.append(row)
        if i >= 74:
            frames.append(dict(t=(i-80)*.03, dt=.03, def_m=[0., x, x], rate_mps=[0., s, s],
                               ground=[0, int(i < 80), int(i < 80)], load_N=[0., 0., 0.], vy_mps=.06))
    return dict(trace=trace), dict(frames=frames, returns=[])


class ReboundHistory(unittest.TestCase):
    def test_replay_keeps_motion_and_cold_model(self):
        card, event = capture()
        before = deepcopy((card, event))
        result = h.examine(card, event, VALUES)
        self.assertEqual(before, (card, event))
        self.assertAlmostEqual(result["alignment"]["middle"], 2.4)
        self.assertEqual(result["initial_samples"]["empty"], 0)
        self.assertGreater(result["initial_samples"]["middle"], 60)
        original = h.replay.replay(dict(event, lift=6), VALUES, True, 0., rate_history=True, applied=True)
        for key in ("bracketed", "returns", "first_zero_s"):
            self.assertEqual(result["models"]["U"]["empty"][key], original[key])

    def test_rejects_unknown_clock_and_wrong_trace(self):
        for failure in ("duplicate", "offset", "different", "gap", "clock", "nan"):
            card, event = capture()
            if failure == "duplicate":
                event["frames"].insert(0, event["frames"][0])
            elif failure == "offset":
                card["trace"][80]["time"] += .1
            elif failure == "different":
                for row in card["trace"]:
                    row["deflection_rate_mps_left"] *= .5
            elif failure == "gap":
                del card["trace"][49:60]
            elif failure == "clock":
                card["trace"][40]["sim_rate"] = 4
            else:
                card["trace"][42]["tire_deflection_left"] = math.nan
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                h.examine(card, event, VALUES)

    def test_never_treats_an_open_window_as_clear(self):
        _, event = capture()
        a = h.estimate(event["frames"][14:], [], VALUES, {})
        self.assertFalse(a["bracketed"])
        self.assertNotIn("returns", a)
        self.assertNotIn("first_zero_s", a)

    def test_sensitivity_only_with_applied_coefficient_and_reset(self):
        _, e = capture()
        for option in ("double_travel", "fast_memory"):
            with self.assertRaises(ValueError):
                list(h.replay.leg(e["frames"], 1, VALUES, True, 0., **{option: True}))
        first = e["frames"][0]
        rows = [dict(first, rate_mps=[0., -s, -s]) for s in (.12, .06, .06, 0., .06, .06)]
        samples = list(h.replay.leg(rows, 1, VALUES, True, 0., rate_history=True, applied=True,
                                    fast_memory=True))
        self.assertGreater(samples[2][1], 1.)
        self.assertTrue(all(1. <= x[1] <= 2. for x in samples))
        self.assertEqual(samples[-1][1], 1.)
