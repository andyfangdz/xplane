"""A match must come from one window. More events do not add weight to a file."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_rotation_match as match


def point(pitch=4., **changes):
    return dict(to_cue_s=8, gain_5_kt=8., pitch_0_deg=0., pitch_2_deg=2.,
                pitch_5_deg=pitch, drop_deg=.5, rpm=2700.) | changes


class Comparison(unittest.TestCase):
    def test_simultaneous_hits_and_independent_rpm_gate(self):
        target = point()
        split = [point(to_cue_s=6), point(gain_5_kt=9.01)]
        self.assertIsNone(match.match(target, split))
        group = [*split, point(3., rpm=2649.), point(2., to_cue_s=9, gain_5_kt=7., rpm=2650.)]
        self.assertEqual(match.match(target, group)["pitch_5_deg"], 1.5)
        self.assertEqual(match.match(target, group, True)["pitch_5_deg"], 2.)

    def test_each_file_once_and_empty_phases(self):
        data = match.summarize([point(), point(to_cue_s=12)],
                               [[point(1.)]*10, [point(4.), point(6.)]], False)
        self.assertEqual(data[0]["files"], 2)
        self.assertEqual(data[0]["medians"]["pitch_5_deg"], 1.)
        self.assertEqual(data[1], dict(files=0, medians={}))
        with self.assertRaises(ValueError):
            match.summarize([point()], [[point(float("nan"))]], False)
