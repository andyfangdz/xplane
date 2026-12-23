"""A speed crossing is a common time reference, never a wheel sensor."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_rotation as rr


def departure():
    speeds = [5, 12, 20, 25, 30, 39, 46, 50, 53, 56, 59, 62, 64, 66,
              68, 70, 72, 73, 75, 75, 77, 79, 82]
    rows = [dict(kias=speed, gs_kt=speed, new_run=False, pitch=-1., bank=0.,
                 rpm=2690., map_inhg=28., pa_ft=100., oat_c=20.) for speed in speeds]
    for row, p in zip(rows[16:], [0, 2, 5, 4, 3, 5, 1]):
        row["pitch"] = p
    return rows


def extract(rows):
    return list(rr.windows(rows, Counter()))


class Rotation(unittest.TestCase):
    def test_two_clocks_overlapping_bands_and_peak_order(self):
        rows = departure()
        before = deepcopy(rows)
        results = dict(extract(rows))
        self.assertEqual(rows, before)
        self.assertEqual(set(results), {f"ias{k}_{label}" for k in (63, 71)
                                       for label in ("all", "low_isa", "low_22")})
        self.assertEqual(results["ias63_all"]["to_cue_s"], 4)
        point = results["ias71_all"]
        self.assertEqual((point["to_cue_s"], point["gain_5_kt"], point["pitch_0_deg"],
                          point["peak_deg"], point["pitch_5_deg"], point["drop_deg"]),
                         (8, 7, 1, 6, 6, 2))
        shifted = dict(extract([r | dict(pitch=r["pitch"]+2) for r in rows]))["ias71_all"]
        self.assertEqual(shifted, point | dict(early_deg=1))

    def test_different_clocks_can_have_different_coverage(self):
        rows = departure()
        rows[18]["new_run"] = True
        self.assertEqual(set(name[:5] for name, _ in extract(rows)), {"ias63"})
        rows = departure()
        rows[14]["new_run"] = True
        self.assertEqual(extract(rows), [])
        rows = departure()
        rows[8].update(pa_ft=4220., oat_c=30.)
        self.assertEqual(set(k for k, v in extract(rows)),
                         {"ias63_high_30", "ias71_high_30", "ias63_all", "ias71_all"})

    def test_missing_airspeed_or_attitude_and_power_changes(self):
        for i, change in ((7, dict(kias=float("nan"))), (4, dict(pitch=float("nan"))),
                          (9, dict(bank=6)), (10, dict(pitch=float("nan"))),
                          (9, dict(map_inhg=13)), (10, dict(rpm=2200.)),
                          (8, dict(oat_c=float("nan"))), (15, dict(kias=40.))):
            with self.subTest(change=change):
                rows = departure()
                rows[i].update(change)
                self.assertFalse(extract(rows))
        self.assertFalse(extract(departure()[2:]))

    def test_no_double_count_and_no_stitching_across_file_break(self):
        rows = departure()
        rows[10]["kias"] = 51
        self.assertEqual(Counter(k for k, _ in extract(rows))["ias71_all"], 1)
        rows[9]["new_run"] = True
        self.assertFalse(extract(rows))
