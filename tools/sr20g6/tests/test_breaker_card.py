"""The breaker card's expectations name real breakers and readings."""
from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import breaker_card  # noqa: E402
import breaker_panel  # noqa: E402
import standby_card  # noqa: E402

ROOT = HERE.parents[2]


class Expectations(unittest.TestCase):
    def test_standby_discharge(self):
        rows = [dict(wall_s=10.+5*i, standby_capacity_min=1, breakers_open=2, standby_charge_pct=q,
                     standby_mode=3 if q else 0, standby_on_battery=int(q > 0), standby_showing=int(q > 0))
                for i, q in enumerate((80., 55., 25., 0.))]
        log = dict(discharge=rows, samples=dict(
            stby_base=dict(standby_capacity_min=60), stby_keep_on=dict(standby_mode=3, wall_s=5.,
                                                                      standby_charge_pct=99.),
            stby_draining=rows[-1], stby_repowered=dict(standby_mode=1), stby_aligned=dict(standby_mode=2),
            stby_cleared=dict(standby_capacity_min=60)))
        breaker_card.check_discharge(log)
        for i, key, value in ((1, "wall_s", 1.), (2, "standby_on_battery", 0), (1, "standby_charge_pct", 84.),
                              (0, "breakers_open", 1), (2, "standby_capacity_min", 60), (-1, "standby_mode", 3),
                              (-1, "standby_showing", 1), (-1, "standby_charge_pct", 2.)):
            case = deepcopy(log)
            case["discharge"][i][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                breaker_card.check_discharge(case)

    def test_depletion_images_are_required_and_distinct_from_manual_off(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            log = dict(version=138, captures={})
            for name in standby_card.DEPLETION_VIEWS:
                (path/(name+".png")).write_bytes(name.encode())
                log["captures"][name] = dict(sha256=sha256(name.encode()).hexdigest())
            standby_card.check_captures(path, log, depletion=True)
            with self.assertRaises(ValueError):
                standby_card.check_captures(path, log)
            with self.assertRaises(ValueError):
                standby_card.check_captures(path, log, air=True, depletion=True)
            (path/"off.png").write_bytes(b"keep")
            with self.assertRaises(ValueError):
                standby_card.check_captures(path, log, depletion=True)

    def test_keys(self):
        keys = {k for k, *_ in breaker_panel.layout()}
        for breaker, want in breaker_card.EXPECT.items():
            self.assertIn(breaker, keys)
            for ref in want:
                self.assertIn(ref, breaker_card.REFS)

    def test_flags_match_the_plugin(self):
        source = (ROOT / "plugins/sr20g6-field/src/electrics/mod.rs").read_text(encoding="utf-8")
        source += (ROOT / "plugins/sr20g6-field/src/standby/mod.rs").read_text(encoding="utf-8")
        for flag in breaker_card.FLAGS:
            self.assertIn(f"rel_{flag}", source)


if __name__ == "__main__":
    unittest.main()
