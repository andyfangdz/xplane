"""One-second deceleration profiles preserve file pairing and never infer wheel contact."""
from collections import Counter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_slowdown as d


def make_rows():
    speeds = [78.]*36 + [76., 74., 71., 69., 66., 63., 60., 57., 54., 51., 46., 41.,
                         37., 34., 31., 27., 22., 18.] + [9.]*61
    return [dict(kias=v, gs_kt=v, pitch=(78.-v)*.5 if v >= 50 else 2.,
                 bank=0., fpm=-410. if v > 70. else 0., oat_c=22., pa_ft=300., new_run=False)
            for v in speeds]


class Changes(unittest.TestCase):
    def test_interpolation_and_aggregate(self):
        rows = make_rows()
        result = dict(d.windows(rows, Counter()))
        self.assertEqual(result["baseline"]["change_deg"], -2.)
        v = result["slowdown"]
        for k in d.SPEEDS:
            self.assertAlmostEqual(v[f"rise_{k}_deg"], (78.-k)/2.)
        self.assertAlmostEqual(v["rise_72_64_deg"], 4.)
        self.assertAlmostEqual(v["duration_s"], 5+2/3)
        self.assertFalse(any(k.startswith("contact") for k in v))

    def test_pitch_offset_cancels(self):
        rows = make_rows()
        original = dict(d.windows(rows, Counter()))["slowdown"]
        for row in rows:
            row["pitch"] -= 4.
        shifted = dict(d.windows(rows, Counter()))["slowdown"]
        for key in original:
            if key.startswith(("rise_", "above_")):
                self.assertAlmostEqual(original[key], shifted[key])

    def test_never_bridge_a_gap(self):
        rows = make_rows()
        rows[42]["new_run"] = True
        self.assertEqual(list(d.windows(rows, Counter())), [])

    def test_excluded_cases_keep_baseline(self):
        for n, key, val, why in ((40, "bank", 11., "attitude"), (41, "pitch", float("nan"), "attitude"),
                                 (42, "kias", 67., "accelerating"), (41, "kias", 59., "coarse")):
            rows = make_rows()
            rows[n][key] = val
            flags = Counter()
            with self.subTest(why=why):
                self.assertEqual(list(dict(d.windows(rows, flags))), ["baseline"])
                self.assertEqual(flags["excluded_"+why], 1)

    def test_arrival_screen(self):
        for key, val in (("oat_c", 30.), ("pa_ft", 850.)):
            rows = make_rows()
            rows[45][key] = val
            self.assertEqual(list(d.windows(rows, Counter())), [])
        rows = make_rows()
        for row in rows[45:]:
            row["gs_kt"] = 23.
        self.assertEqual(list(d.windows(rows, Counter())), [])

    def test_simulation_uses_all_offsets(self):
        with patch.object(d.runway, "checks") as checks, patch.object(d.runway, "grid", return_value=make_rows()) as grid:
            report = d.simulated({"trace": []})
        self.assertEqual([c.args[1] for c in grid.call_args_list], [i/25 for i in range(25)])
        self.assertEqual(checks.call_args.args[0], "landing")
        self.assertEqual(report["counts"], {"retained": 25})
        self.assertEqual(report["readings"]["rise_72_64_deg"]["median"], 4.)


if __name__ == "__main__":
    unittest.main()
