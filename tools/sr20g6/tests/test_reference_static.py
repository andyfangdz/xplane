"""Guard chart applicability and the two separate ways of comparing traces."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_static as ref  # noqa: E402
from test_static_power import sweep  # noqa: E402


def fixture():
    j = sweep()
    j["request"] = {"data": {"runway_start": {"airport_id": "KCDW"}}}
    group = {"low": .9, "high": 1.1, "median": 1.05}
    data = dict(source=ref.fleet.SOURCE, sha256=ref.fleet.SHA256, files=30, static={})
    for rpm in ref.card.TARGETS:
        data["static"][str(rpm)] = dict(files=2 if rpm == 1400 else 7,
                                          gph=group, cht_f=group, egt_f=group)
    for row in j["trace"]:
        if row["phase"].startswith("step"):
            row.update(gph=3., oil_f=135 if row["rpm"] == 900 else 159)
    return j, data


class Checks(unittest.TestCase):
    def test_local_chart_regions(self):
        pair = ref.lycoming(2200, 22., 20., 120.)
        self.assertAlmostEqual(pair["sea_level_hp"], 111., delta=.5)
        self.assertAlmostEqual(pair["best_power_gph"], 9.7, delta=.1)
        self.assertAlmostEqual(pair["best_economy_gph"], 8.45, delta=.1)
        for rpm in (1999, 2501, math.nan):
            self.assertFalse(ref.lycoming(rpm, 22, 20, 112))
        self.assertEqual(set(ref.lycoming(2100, 20, 20, 96)), {"sea_level_hp"})
        self.assertEqual(set(ref.lycoming(2100, 20, 20, 141)), {"sea_level_hp"})
        self.assertNotIn("sea_level_hp", ref.lycoming(2100, 10., 20., 120.))

    def test_governor_transition_chart(self):
        middle = ref.lycoming(2350, 22., 20., 130.)
        self.assertAlmostEqual(middle["sea_level_hp"], 121.45, delta=.1)
        self.assertAlmostEqual(middle["best_power_gph"], 10.58, delta=.05)
        self.assertAlmostEqual(middle["best_economy_gph"], 9.26, delta=.05)
        high = ref.lycoming(2500, 24., 20., 140.)
        self.assertAlmostEqual(high["sea_level_hp"], 148.7, delta=.1)
        self.assertAlmostEqual(high["best_power_gph"], 11.51, delta=.04)
        self.assertAlmostEqual(high["best_economy_gph"], 10.07, delta=.04)

    def test_instrument_delay_and_actual_fuel_are_separate(self):
        result = ref.compare(*fixture())
        self.assertEqual(len(result["points"]), 14)
        self.assertEqual(len(result["summary"]["used"]), 12)
        self.assertAlmostEqual(result["summary"]["fuel"]["mean_absolute"], .05)
        self.assertEqual(result["points"][0]["instrument"], 3)

    def test_reject_foreign_case_and_exclude_unsteady_intervals(self):
        j, data = fixture()
        next(r for r in reversed(j["trace"]) if r["phase"] == "step_1100")["rpm"] += 50
        result = ref.compare(j, data)
        self.assertNotIn(1100, result["summary"]["used"])
        self.assertEqual(len(result["points"]), 14)
        with self.assertRaises(ValueError):
            ref.compare(j, dict(data, files=29))
        j["request"]["data"]["runway_start"]["airport_id"] = "KSLC"
        with self.assertRaises(ValueError):
            ref.compare(j, data)


if __name__ == "__main__":
    unittest.main()
