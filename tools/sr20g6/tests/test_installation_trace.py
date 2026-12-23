"""Check both curves against independent force observations."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import installation_trace as inst


def sample(t, j, loss):
    return dict(time=t, rpm=2700., tas_mps=j*45.*1.8796, running=1, active=1, prop_override=1,
                thrust_n=1000., loss_thrust_n=2000., prop_loss_n=loss)


def flight():
    return dict(version=138, acf="trial", status="observation_pending_log_review",
                trace=[sample(0., .25, 170.), sample(.1, .55, 15.), sample(.2, .70, 7.5)])


class LossTrace(unittest.TestCase):
    def test_do_not_infer_force_from_the_requested_schedule(self):
        value = flight()
        result = dict(inst.observations(value, "reversal.json"))
        self.assertEqual(set(result), {"low", "climb", "fade"})
        errors = inst.summarize(list(result.values()))
        self.assertLess(errors["extended"]["max_abs_pp"], 1e-10)
        self.assertEqual(errors["original"]["over_one_pp"], 1)
        value["trace"][1]["prop_loss_n"] = 0.
        result = dict(inst.observations(value, "reversal.json"))
        self.assertEqual(inst.summarize([result["climb"]])["extended"]["over_one_pp"], 1)

    def test_takeoff_uses_the_raw_thrust_channel(self):
        _, obs = next(inst.observations(flight(), "takeoff.json"))
        self.assertAlmostEqual(obs[0], .085)
        row = sample(1., .6, 0.)
        row["thrust_n"] = -450.
        self.assertIsNone(inst.measure(row, "thrust_n")[1])
        row["thrust_n"] = float("nan")
        with self.assertRaises(ValueError):
            inst.measure(row, "thrust_n")

    def test_refuse_missing_duplicate_or_unrelated_flights(self):
        for key, value in (("status", "incomplete"), ("trace", []), ("error", "lost data")):
            with self.assertRaises(ValueError):
                list(inst.observations(flight() | {key: value}, "reversal.json"))
        card = flight()
        card["trace"][1]["time"] = .6
        with self.assertRaises(ValueError):
            list(inst.observations(card, "rocker.json"))
        with tempfile.TemporaryDirectory() as folder:
            first, second = (Path(folder)/name for name in ("reversal.json", "rocker.json"))
            first.write_text(json.dumps(flight()))
            second.write_text(json.dumps(flight() | dict(acf="other")))
            self.assertEqual(inst.review([first])["flights"], 1)
            with self.assertRaises(ValueError):
                inst.review([first, first])
            with self.assertRaises(ValueError):
                inst.review([first, second])


if __name__ == "__main__":
    unittest.main()
