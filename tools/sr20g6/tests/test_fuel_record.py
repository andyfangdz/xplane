"""Tank mass and flow columns come from different simulator observations."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fuel_record as f  # noqa: E402


def fixture():
    data = [dict(time=.95*i, fuel_kg_s=.01, fuel_0=50-int(.95*i+.3)*.01, fuel_1=50,
                 version=137, active=1, running=1, path_override=0, paused=0)
            for i in range(15)]
    return dict(args=dict(version=137), samples=data, measurement_rejections=[], refs=f.REFS,
                acf="Aircraft/SR20 G6 Field Trials/r137g/SR20_G6.acf", settings_before={},
                status="example")


class Steps(unittest.TestCase):
    def test_keeps_elapsed_comparison_including_last_fraction(self):
        result = f.compare(fixture())
        self.assertEqual(result["changes"], 13)
        self.assertAlmostEqual(result["tank_loss_kg"], .13)
        self.assertAlmostEqual(result["integrated_kg"], .133)
        self.assertAlmostEqual(result["per_change_difference_pct"], 0.)
        self.assertTrue(result["consistent_with_one_second_steps"])

    def test_merged_steps_and_missing_draw_are_unresolved(self):
        for indices in ((1,), (2, 3)):
            source = fixture()
            for i in indices:
                source["samples"][i]["fuel_0"] = source["samples"][i-1]["fuel_0"]
            r = f.compare(source)
            self.assertFalse(r["consistent_with_one_second_steps"])
            self.assertGreater(r["peak_single_change_pct"], 99.)
        j = fixture()
        for row in j["samples"]:
            row["fuel_kg_s"] *= 1.034
        self.assertFalse(f.compare(j)["consistent_with_one_second_steps"])

    def test_reject_competing_draw_setup_changes_and_repeated_inputs(self):
        for key, value in (("time", 0), ("paused", 1), ("version", 138), ("fuel_kg_s", .012),
                           ("fuel_0", 51), ("fuel_1", 49), ("fuel_kg_s", float("nan"))):
            j = fixture()
            j["samples"][8][key] = value
            with self.assertRaises(ValueError):
                f.compare(j)
        with TemporaryDirectory() as d:
            p = Path(d)/"example.json"
            p.write_text(json.dumps(fixture()), encoding="utf-8")
            with self.assertRaises(ValueError):
                f.review([p, p])
            self.assertEqual(f.review([p])["changes"], 13)


if __name__ == "__main__":
    unittest.main()
