"""The one-second shape check preserves the paired slowdown population."""
from collections import Counter
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_transition as tr


def profile(shift=0.):
    speeds = [78.]*36 + [76., 74., 71., 69., 66., 63., 60., 57., 54., 51.,
                         46., 41., 37., 34., 31., 27., 22., 18.] + [9.]*61
    rows = [dict(kias=x, gs_kt=x, pitch=shift, bank=0., fpm=-420. if x > 70 else 0.,
                 pa_ft=200., oat_c=20., new_run=False) for x in speeds]
    for i, pitch in enumerate((1., 2., 4., 5., 6., 5., 4., 4., 6., 1.), 38):
        rows[i]["pitch"] += pitch
    return rows


class Transition(unittest.TestCase):
    def test_later_pitch_drop_and_ties(self):
        rows = profile()
        previous = dict(tr.slow.windows(rows, Counter()))
        current = dict(tr.windows(rows, Counter()))
        result = current.pop("transition")
        self.assertEqual(previous, current)
        self.assertEqual(result["peak_pitch_deg"], 6.)
        self.assertEqual(result["above_approach_deg"], 6.)
        self.assertEqual(result["above_roll_deg"], 6.)
        self.assertEqual(result["peak_to_52_s"], 3)
        self.assertEqual(result["loss_end_before_52_s"], -2)
        self.assertEqual(result["largest_loss_deg"], 5.)
        self.assertEqual(result["largest_two_second_loss_deg"], 6.)
        self.assertEqual(result["at_52_above_roll_deg"], 4.)
        self.assertEqual(result["seconds"], 10)
        shifted = dict(tr.windows(profile(-3.), Counter()))["transition"]
        for key in result:
            self.assertEqual(shifted[key], result[key] - (3. if key == "peak_pitch_deg" else 0.))

    def test_earlier_and_later_exclusions_remain_separate(self):
        for i, k, v, issue in [(37, "bank", 11., "excluded_attitude"),
                               (46, "bank", 11., "transition_excluded_roll_attitude"),
                               (47, "pitch", math.nan, "transition_excluded_roll_attitude"),
                               (47, "gs_kt", 55., "transition_excluded_roll_acceleration")]:
            rows = profile()
            rows[i][k] = v
            counts = Counter()
            result = dict(tr.windows(rows, counts))
            self.assertEqual(counts[issue], 1)
            self.assertNotIn("transition", result)
            self.assertEqual("slowdown" in result, i > 45)

    def test_grid_runs_validation_and_does_not_fill_missing_offsets(self):
        rows = profile()
        with patch.object(tr.slow.runway, "checks") as check, patch.object(
                tr.slow.runway, "grid", side_effect=[rows]*24+[rows[:38]]):
            data = tr.simulated(dict(trace=[]))
            check.assert_called_once()
        self.assertEqual(data["offsets"], 24)
        self.assertEqual(data["exclusions"], dict(missing_crossing=1))
        self.assertEqual(data["values"]["largest_loss_deg"]["median"], 5.)
