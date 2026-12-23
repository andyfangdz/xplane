"""Check measured co-movement without imputing missing temperature channels."""
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cylinder_response as c


def row(t, sensor="cht"):
    return {f"{sensor}{i}_f": t*v for i, v in enumerate([1, 1.04, 1.03, 1.01], 1)}


class CylinderResponse(unittest.TestCase):
    def test_hold_reference(self):
        ratios = c.fit([row(200), row(300), row(250)])
        self.assertEqual(c.order(ratios), (1, 4, 3, 2))
        point = row(280) | row(1100, "egt")
        point["egt3_f"] += 30
        measures = c.operating_point(point, ratios)
        self.assertAlmostEqual(measures["cht_profile_error_f"], 0)
        self.assertAlmostEqual(measures["egt_profile_error_f"], 30)
        self.assertEqual(measures["egt_profile_order"], 0)
        self.assertEqual(measures["cht_profile_order"], 1)
        point["egt1_f"] = math.nan
        self.assertNotIn("egt_profile_order", c.operating_point(point, ratios))
        self.assertNotIn("egt_profile_error_f", c.operating_point(row(280), ratios))

    def test_ties_and_missing_data(self):
        self.assertIsNone(c.order([1., 1., 1.1, 1.2]))
        for rows in ([], [{}], [row(0)], [row(220) | {"cht3_f": math.nan}],
                     [row(100) | {"cht4_f": 100}]):
            with self.assertRaises(ValueError):
                c.fit(rows)

    @patch.object(c, "simulated_warmup")
    def test_different_runs_and_native_sweep(self, replay):
        hold = dict(version=138, acf="trial", hot_hold=True, warm_restart=True, hot_mixture=False,
                    trace=[dict(row(290) | row(1100, "egt"), phase="warmup")])
        mix = dict(hold, hot_mixture=True)
        airborne = dict(version=138, acf="trial", status="captured", restored={"ok": True},
                        captures={"peaks": {"sha256": "x"}},
                        trace=[dict(assist=1, mixture=m, egt_f=list(row(1300, "egt").values()))
                               for m in (.65, .55)])
        report = c.compare(hold, mix, airborne)
        self.assertEqual(replay.call_count, 2)
        self.assertEqual(report["airborne_egt"]["order_matches"], 2)
        marked = [dict(r, native_f=r["egt_f"], egt_f=[1200.]*4) for r in airborne["trace"]]
        self.assertEqual(c.compare(hold, mix, dict(airborne, trace=marked)), report)
        with self.assertRaises(ValueError):
            c.compare(hold, mix, dict(airborne, trace=[marked[0], airborne["trace"][1]]))
        for bad in (dict(airborne, acf="different"), dict(airborne, trace=[]),
                    dict(airborne, restored={}), dict(airborne, captures={})):
            with self.assertRaises(ValueError):
                c.compare(hold, mix, bad)
        with self.assertRaises(ValueError):
            c.compare(hold, hold, airborne)
