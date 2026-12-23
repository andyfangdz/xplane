"""Paired replay must retain ties, reversals, sensor failures and mismatches."""
from argparse import Namespace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fuel_review as f
import test_approach_power as fixtures


def samples(name, bad=False):
    for case in f.p.CASES:
        for lever in f.p.MIXTURES:
            card = fixtures.ApproachPower.metered(case, lever, True)
            card["acf"] = card["args"]["acf"] = f"Aircraft/SR20 G6 Field Trials/{name}/SR20_G6.acf"
            card["request"] = f.p.t.request(Namespace(**card["args"]), dict(ktas=94.))
            for r in card["trace"]:
                if not r["phase"].startswith("map-"):
                    continue
                r["tank_kg"] = 42.-int(r["time"])*.003
                mix = .8 if bad and r["phase"] == "map-10" and lever == 1. else lever
                r["fuel_kg_s"] = r["gauge_kg_s"] = mix*r["map_inhg"]*.0003
            yield card


class FuelReview(unittest.TestCase):
    def test_complete_pair_keeps_original_errors(self):
        report = f.compare(samples("r138a", True), samples("r138b"), low_map=True)
        self.assertTrue(report["ordered"])
        self.assertEqual(len(report["reference"]["mixture"]["exceptions"]), 2)
        self.assertEqual(len(report["reference"]["pressure"]["exceptions"]), 2)
        self.assertEqual(report["candidate"]["mixture"]["n"], 42)
        self.assertEqual(report["candidate"]["pressure"]["n"], 48)
        self.assertEqual(report["delta"]["rpm"]["low"], 0.)

    def test_missing_source_and_false_repeat(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            f.series([next(samples("r138b"))], True, require_balance=True)
        with self.assertRaisesRegex(ValueError, "distinct"):
            f.compare(samples("r138a"), samples("r138a"), low_map=True)
        cards = list(samples("r138b"))
        cards[0]["result"] = {}
        with self.assertRaisesRegex(ValueError, "Stored score"):
            f.series(cards, True, require_balance=True)

    def test_flat_flow_is_reported(self):
        levels = (12., 11.)
        points = {(case, lever, mp): dict(gph=3.) for case in f.p.CASES for lever in f.p.MIXTURES
                  for mp in levels}
        report = f.changes(points, levels)
        self.assertEqual(len(report["mixture"]["exceptions"]), 12)
        self.assertEqual(len(report["pressure"]["exceptions"]), 8)


if __name__ == "__main__":
    unittest.main()
