"""Synthetic input and cleanup checks for controls.py, without simulator calls."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import controls as c


class Fixture:
    def __init__(self):
        self.values = dict.fromkeys([*c.REFS.values(), *c.FOREIGN, *c.POWER], 0.)
        self.values.update({c.REFS[k]: v for k, v in {
            "time": 2, "paused": 1, "matched": 1, "active": 1, "version": 100, "kias": 130,
            "kg": 2600 * c.trial.KG, "pa_ft": 6000, "running": [1], "path_override": [0],
        }.items()})
        self.values[c.trial.WT + "stations"] = [0] * 9
        self.values[c.trial.WT + "fuel"] = [0] * 9
        self.get_raw = self.values.__getitem__
        self.require_datarefs = lambda refs: None

    def command(self, name, duration):
        if name.startswith("sim/operation/pause_"):
            self.values[c.trial.PAUSED] = int(name.endswith("_on"))

    def set_dataref(self, name, value):
        if name not in (*c.YOKE.values(), *c.POWER, c.LOCK, c.trial.WT + "stations", c.trial.WT + "fuel"):
            raise AssertionError(f"Unauthorized fixture write {name}")
        self.values[name] = value

    def get_scalar(self, name):
        raw = self.values[name]
        return raw[0] if isinstance(raw, list) else raw

    def get_batch(self, refs):
        if not self.values[c.trial.PAUSED]:
            self.values[c.REFS["time"]] += .05
        for axis, surface in (("pitch", "elevator"), ("roll", "aileron"), ("yaw", "rudder")):
            value = self.values[c.YOKE[axis]]
            self.values[c.REFS[surface]] = [value * 10] * 48
            self.values[c.REFS[c.RATES[axis]]] = value * 2
        return {r: self.values[r] for r in refs}


class Controls(unittest.TestCase):
    def test_pulses_and_restore(self):
        for fail in (False, True):
            api = Fixture()
            original = api.get_batch([*c.YOKE.values(), *c.POWER, c.LOCK, c.trial.PAUSED])
            log = dict(trace=[], observations=[], version=100)
            if fail:
                api.values[c.REFS["bank"]] = 30
            with patch.object(c.trial, "load"), patch.object(c.time, "sleep"), redirect_stdout(io.StringIO()):
                if fail:
                    with self.assertRaisesRegex(RuntimeError, "attitude"):
                        c.run(api, SimpleNamespace(version=100), log)
                else:
                    c.run(api, SimpleNamespace(version=100), log)
                    self.assertEqual(log["status"], "observations_only")
                    self.assertEqual([o["observed"] for o in log["observations"]], [.10, -.10] * 3)
            self.assertEqual(original, api.get_batch(original))
            self.assertFalse(log["restore_errors"])


if __name__ == "__main__":
    unittest.main()
