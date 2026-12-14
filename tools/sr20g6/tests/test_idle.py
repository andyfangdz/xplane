"""Offline idle-card ownership and recovery checks."""
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_takeoff import Fixture
import idle
from idle import to, t


class Simulator(Fixture):
    def __init__(self):
        super().__init__()
        self.values.update(dict.fromkeys(idle.EXTRA.values(), 0))
        self.values.update({idle.LOW: 1.20, idle.HIGH: 1.21, to.FINE: [10.36, *range(15)]})
        self.drift = False

    def set_dataref(self, name, value):
        if name == to.FINE:
            self.values[name] = value.copy()
            self.values[idle.EXTRA["fine"]] = self.values[to.REFS["blade_deg"]] = value[0]
        elif name in (idle.LOW, idle.HIGH):
            self.values[name] = value
            self.values[to.REFS["rpm"]] = [500 * value]
            if value > 1.3 and self.drift:
                self.values[to.REFS["groundspeed"]] = .8
        else:
            super().set_dataref(name, value)


class TestIdle(unittest.TestCase):
    def test_restores_every_setting_even_on_abort(self):
        for drift in (False, True):
            api = Simulator()
            api.drift = drift
            log = dict(version=110, settling=[], runup=[], trace=[], results=[])
            args = SimpleNamespace(ratios=[1.2, 1.4])
            with patch.object(t, "load"), patch.object(idle.time, "sleep"), redirect_stdout(StringIO()):
                if drift:
                    with self.assertRaisesRegex(RuntimeError, "Lost static"):
                        idle.run(api, args, log)
                else:
                    idle.run(api, args, log)
                    self.assertEqual([p["stats"]["rpm"]["mean"] for p in log["results"]], [600, 700])
                    self.assertEqual(log["status"], "diagnostic_only")
            self.assertEqual(log["restore_errors"], [])
            self.assertEqual(api.get_batch(log["before"]), log["before"])
            self.assertEqual(api.get_scalar(to.REFS["pump"]), 0)
            self.assertEqual(api.get_scalar(t.PAUSED), 1)


if __name__ == "__main__":
    unittest.main()
