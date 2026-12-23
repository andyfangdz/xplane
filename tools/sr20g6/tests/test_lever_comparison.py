"""Joint magnitude and timing changes on paired recorder advances."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lever_comparison as lc


def event(drop, seconds):
    state = dict(rise_s=4., start_rpm=2100., gs_kt=10.)
    return lc.gar.dwell_comparison(dict(state, dip=drop, to_high_s=seconds),
                                   [[dict(state, dip=20., to_high_s=4.),
                                     dict(state, dip=80., to_high_s=6.)]])


class JointChanges(unittest.TestCase):
    def test_closer_dip_may_accompany_tie_or_worse_time(self):
        hold = [lc.classify([event(74, t)]) for t in (4, 5, 6)]
        result = lc.summarize(hold)
        self.assertEqual(result["joint"]["closer"], {"closer": 1, "equal": 1, "farther": 1})
        self.assertEqual(result["changes"]["dip"]["median"], -48)
        self.assertEqual(result["changes"]["to_high_s"]["median"], 0)

    def test_count_files_once_and_pair_before_taking_the_median(self):
        multi = lc.classify([event(10, 4), event(55, 7), event(50, 5)])
        single = lc.classify([event(80, 6)])
        report = lc.summarize([multi, single])
        self.assertEqual((report["files"], report["windows"], report["repeated"]), (2, 4, 1))
        self.assertEqual(report["joint"]["equal"]["equal"], 1)
        self.assertEqual(report["joint"]["closer"]["closer"], 1)

    def test_reject_invalid_changes_and_empty_samples(self):
        for key, value in (("recorded_dip", -1), ("continuous_to_high_s", float("nan")),
                           ("absolute_error_change_dip", 123)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                lc.classify([dict(event(70, 6), **{key: value})])
        for f in (lc.classify, lc.summarize):
            with self.assertRaises(ValueError):
                f([])

    def test_compare_and_cross_check(self):
        a, b = event(90, 5), event(20, 6)
        with (patch.object(lc.gar, "recordings", return_value=[(1, [0]), (1, [1])]),
              patch.object(lc.gar, "continuous", side_effect=lambda x: [x]),
              patch.object(lc.gar, "events", side_effect=[
                  [("advance", {}), ("dwell", a), ("dwell", a), ("dwell_rpm", a)], [("dwell", b)]])):
            w = json.loads(json.dumps(lc.compare([], [[{}, {}]])))
        self.assertEqual(w["devices"]["1"]["dwell"]["joint"]["farther"]["closer"], 1)
        ref = dict(w, devices={"1": dict(counts={"dwell_windows": 3, "dwell_rpm_windows": 1},
                                         phases={n: {"absolute_error_change_"+k: lc.gar.describe(
                                             [s["absolute_error_change_"+k] for s in events])
                                             for k in lc.METRICS}
                                                 for n, events in (("dwell", [a, b]), ("dwell_rpm", [a]))})})
        lc.verify(w, ref)
        for key in ("windows", "files", "repeated"):
            invalid = copy.deepcopy(w)
            invalid["devices"]["1"]["dwell"][key] += 1
            with self.assertRaises(ValueError):
                lc.verify(invalid, ref)
        bad = copy.deepcopy(w)
        bad["devices"]["1"]["dwell"]["changes"]["dip"]["median"] = -100
        with self.assertRaises(ValueError):
            lc.verify(bad, ref)


if __name__ == "__main__":
    unittest.main()
