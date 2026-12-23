import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pitch_gate as gate  # noqa: E402


def card(pulse=None):
    speeds = (100,) if pulse else (85, 95, 105, 115)
    points = {}
    for speed in speeds:
        axis = .005 * (100 - speed)
        points[str(speed)] = dict(kias=dict(mean=speed), pa_ft=dict(mean=6000),
                                  elevator=dict(mean=axis, low=axis-.001, high=axis+.001))
    summary = dict(points=points, step=dict(pitch_change=3., peak_g=1.08, elapsed=4.1))
    if pulse:
        summary["pulse"] = dict(pulse_s=1.6, kias=[101., 102., 101., 100.], min_kias=99., max_kias=102.)
    return dict(version=129, acf="trial", mode="stability", status="observation_pending_log_review",
                args=dict(set=None, flaps=0, kias=95., weight=3150, cg="mid", trim=.16,
                          pulse=pulse, descending=False),
                summary=summary, restore_errors=[])


class PitchGate(unittest.TestCase):
    def setUp(self):
        self.runs = [("sweep", card()), ("forward", card(-.04)), ("aft", card(.04))]

    def test_requires_a_matched_set(self):
        self.assertEqual(gate.evaluate(self.runs)["failures"], [])
        for change in (dict(version=128), dict(acf="old"), dict(status="diagnostic_only"),
                       dict(status="rejected"), dict(restore_errors=["failed"])):
            with self.assertRaises(ValueError):
                gate.evaluate(self.runs[:2] + [("aft", card(.04) | change)])
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs[:2] * 2)

    def test_light_needs_a_separate_matched_set_and_same_step_limits(self):
        for _, run in self.runs:
            run["args"].update(weight=2600, cg="aft")
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs)
        self.assertEqual(gate.evaluate(self.runs, light=True)["failures"], [])
        self.runs[0][1]["summary"]["step"].update(pitch_change=8.88, peak_g=1.23)
        self.assertTrue(gate.evaluate(self.runs, light=True)["failures"])
        self.runs[2][1]["args"].update(weight=3150, cg="mid")
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs, light=True)

    def test_detects_flat_response_step_and_transient_excursion(self):
        sweep, push, pull = (c["summary"] for _, c in self.runs)
        sweep["points"]["105"]["elevator"]["mean"] = .020
        push["step"]["pitch_change"] = 16.
        pull["pulse"]["min_kias"] = 73.
        failures = gate.evaluate(self.runs)["failures"]
        self.assertEqual([failure.split(":")[0] for failure in failures], ["sweep", "forward", "aft"])

    def test_rejects_an_incomplete_or_nonfinite_window(self):
        self.runs[0][1]["summary"]["points"]["95"]["elevator"]["mean"] = float("nan")
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs)
        del self.runs[0][1]["summary"]["points"]["95"]
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs)

    def test_rejects_long_release_or_mixed_scripts(self):
        forward = self.runs[1][1]
        forward["args"]["release_seconds"] = 90.
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs)
        forward["args"]["release_seconds"] = 18.
        forward["script_sha256"] = "different"
        with self.assertRaises(ValueError):
            gate.evaluate(self.runs)
