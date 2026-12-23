"""A distance tolerance change cannot erase an independent rotation failure."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_repeat as repeat
import runway_limits as policy


def session(name):
    rows = []
    for index, (field, runway, weight, _) in enumerate(repeat.rotation_trial.CASES):
        errors = dict(roll_ft=0., total_ft=0.)
        rows.append(dict(field=field, runway=runway, weight_lb=weight, pilot_variant=True,
                         aircraft="U", count_returns=0, failed_checks=[], trace_sha256=name+str(index),
                         measured=dict(crossing_kias=75, liftoff_kias=69),
                         distances=policy.compare(errors), distance_limits_pct=policy.LIMITS, error_pct=errors))
    return dict(session=name, log_sha256=name, rows=rows)


class RotationRepeat(unittest.TestCase):
    def test_keeps_same_day_repeats_and_overlap(self):
        runs = [session("one"), session("two")]
        for n, r in enumerate(runs[0]["rows"][:3]):
            r["error_pct"]["roll_ft"] = (5.1, -10., 10.01)[n]
            r["distances"] = policy.compare(r["error_pct"])
        runs[0]["rows"][1].update(count_returns=2, failed_checks=["frame wheel recontact"])
        runs[0]["rows"][2].update(failed_checks=["roll_ft", "runway slope"])
        before = deepcopy(runs)
        d = repeat.summarize(runs)
        self.assertEqual(runs, before)
        self.assertFalse(d["release_eligible"])
        a = d["totals"]
        self.assertEqual((a["flights"], a["clear"], a["newly_clear"]), (28, 26, 1))
        self.assertEqual((a["previous_distance_misses"], a["current_distance_misses"]), (3, 1))
        self.assertEqual((a["flights_with_returns"], a["returns"]), (1, 2))
        self.assertEqual(d["conditions"]["KSLC-16L-3150-30"]["flights"], 4)

    def test_bad_series(self):
        first = session("first")
        for change in [dict(trace_sha256="first0"), dict(aircraft="V"), dict(count_returns=1),
                       dict(pilot_variant=False), dict(runway="16L"), dict(error_pct=dict(roll_ft=6., total_ft=0.)),
                       dict(measured=dict(crossing_kias=float("nan"), liftoff_kias=69))]:
            second = session("second")
            second["rows"][0].update(change)
            with self.assertRaises(ValueError):
                repeat.summarize([first, second])
        for other in [first, session("second") | dict(rows=[]), session("second") | dict(log_sha256="first")]:
            with self.assertRaises(ValueError):
                repeat.summarize([first, other])
        with self.assertRaises(ValueError):
            repeat.summarize([first])
