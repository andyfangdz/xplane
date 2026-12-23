"""Selection must be simultaneous across timings and independent repeats."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_timing_match as match


def event(pitch, gain=8., rpm=2700.):
    return dict(pitch_0_deg=0., pitch_2_deg=pitch, pitch_5_deg=pitch, drop_deg=0.,
                to_cue_s=8., gain_5_kt=gain, rpm=rpm)


class TimingMatch(unittest.TestCase):
    def setUp(self):
        self.targets = {"clock": [event(5.), event(7.)], "speed": [event(6.), event(8.)]}

    def test_one_median_per_file_and_paired_delta(self):
        z = match.common(self.targets, [[event(1.)]*9, [event(3.)]])
        self.assertEqual((z["files"], z["events"]), (2, 10))
        self.assertEqual(z["estimates"]["speed"]["pitch_5_deg"]["signed_deg"], 5.)
        self.assertEqual(z["estimates"]["clock"]["pitch_5_deg"]["change_from_speed_deg"], -1.)

    def test_match_each_event_to_both_repeats(self):
        self.targets["slow"] = [event(4., 7.), event(6., 9.)]
        z = match.common(self.targets, [[event(1., 7.), event(1., 9.)]])
        self.assertEqual((z["files"], z["events"], z["estimates"]), (0, 0, {}))
        z = match.common(self.targets, [[event(1., 8.)]])
        self.assertEqual((z["files"], z["events"]), (1, 1))

    def test_speed_alone_is_separate(self):
        files = [[event(0., rpm=2649.)]]
        self.assertEqual(match.common(self.targets, files)["events"], 0)
        self.assertEqual(match.common(self.targets, files, False)["events"], 1)
        self.assertEqual(match.common(self.targets, [[event(0., rpm=2650.)]])["events"], 1)

    def test_dont_cancel_opposite_gaps(self):
        self.targets["clock"] = [event(-5.), event(5.)]
        z = match.common(self.targets, [[event(0.)]])["estimates"]["clock"]["pitch_2_deg"]
        self.assertEqual((z["signed_deg"], z["absolute_deg"]), (0., 5.))
        self.assertEqual(z["change_from_speed_deg"], -2.)

    def test_labels_and_absent_phase_coverage(self):
        self.assertEqual([match.label(i) for i in (11, 12, 13, 14)],
                         ["ias71_low_isa", "ias71_low_5", "ias63_low_5", "ias63_low_30"])
        trials = {k: [dict(points=[r]*25) for r in v] for k, v in self.targets.items()}
        z = match.compare(dict(cases={11: trials}), {1: {}, 2: {"ias71_low_isa": [[event(0.)]]}})
        self.assertEqual(len(z["devices"][1][11]["with_rpm"]), 25)
        self.assertTrue(all(not r["files"] for r in z["devices"][1][11]["with_rpm"]))
        self.assertTrue(all(r["files"] == 1 for r in z["devices"][2][11]["with_rpm"]))

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            match.common(dict(self.targets, clock=[event(5.)]), [])
        with self.assertRaises(ValueError):
            match.common(self.targets, [[event(float("nan"))]])


if __name__ == "__main__":
    unittest.main()
