"""Offline tests of the percent-power capture card. No simulator connection."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import power_card as card


class Fixture:
    def __init__(self, paused=1, version=122, softkey=True, mode=0):
        self.values = {card.VERSION_REF: version, card.t.PAUSED: paused, card.MODE: mode}
        self.values.update({ref: [64.6] if ref.startswith("sim/") else 64.6 for ref in card.STATE.values()})
        self.commands = {card.PFD, card.MFD, card.ENGINE, card.capture.SHOT}
        self.softkey = softkey
        self.open = set()
        self.sent = []

    def refresh_catalogs(self):
        pass

    def require_datarefs(self, names):
        assert all(name in self.values for name in names)

    def get_scalar(self, ref):
        return self.values[ref]

    def get_batch(self, refs):
        return {ref: self.values[ref] for ref in refs}

    def command(self, name, duration):
        self.sent.append(name)
        if name.startswith("sim/operation/pause_"):
            self.values[card.t.PAUSED] = int(name.endswith("on"))
        elif name == card.ENGINE:
            # Like the simulator, the softkey does nothing while paused.
            if self.softkey and not self.values[card.t.PAUSED]:
                self.values[card.MODE] = 0 if self.values[card.MODE] else 3
        else:
            self.open.symmetric_difference_update({name})


def arguments():
    return SimpleNamespace(version=122, xplane=Path("."), out=Path("."), acf=card.t.PATH)


class PowerCardTests(unittest.TestCase):
    def run_card(self, api, screenshot):
        log = dict(status="incomplete", state={}, captures={}, errors=[])
        with patch.object(card.lifecycle, "verify_aircraft"), \
                patch.object(card.capture, "screenshot", screenshot), \
                patch.object(card.time, "sleep"):
            card.run(api, arguments(), log)
        return log

    def test_trial_keeps_engine_output_independent_from_the_display(self):
        path = "Aircraft/SR20 G6 Field Trials/{}/SR20_G6.acf"
        self.assertEqual(card.measurements(card.t.PATH, 122), card.STATE)
        self.assertNotIn("eis_power_estimated", card.measurements(path.format("u139a"), 139))
        self.assertIn("eis_power_estimated", card.measurements(path.format("u139b"), 139))
        state = dict(servos=1, running=1, kias=122., engine_rpm=2500., eis_map_inhg=23.,
                     gph=11., eis_power_pct=65., shaft_pct=62., eis_power_estimated=1)
        log = {name+suffix: state.copy() for name in ("state", "state_running", "state_strip", "state_engine")
               for suffix in ("", "_after")}
        card.check_meter(log)
        log["state_engine_after"]["eis_power_estimated"] = 0
        with self.assertRaises(RuntimeError):
            card.check_meter(log)
        log["state_engine_after"] = dict(state, eis_power_pct=64.9)
        with self.assertRaises(RuntimeError):
            card.check_meter(log)
        for s in log.values():
            del s["eis_power_estimated"]
        with self.assertRaises(RuntimeError):
            card.check_meter(log)
        for s in log.values():
            s["eis_power_pct"] = 62.
        card.check_meter(log)

    def test_both_displays_are_pictured_and_put_back(self):
        api = Fixture()
        seen = []

        def screenshot(_api, _folder, _out, label, _log, paused=True):
            # A picture is asked for paused exactly when the simulator is.
            self.assertEqual(paused, bool(api.values[card.t.PAUSED]), label)
            seen.append((label, set(api.open), api.values[card.MODE], api.values[card.t.PAUSED]))

        log = self.run_card(api, screenshot)
        self.assertEqual(log["status"], "captured")
        self.assertEqual(seen, [("pfd", {card.PFD}, 0, 1), ("pfd_running", {card.PFD}, 0, 0),
                                ("mfd_strip", {card.MFD}, 0, 1), ("mfd_engine", {card.MFD}, 3, 1)])
        self.assertEqual(log["state"]["shaft_pct"], 64.6)
        self.assertEqual(log["state"]["map_inhg"], 64.6)
        self.assertEqual(log["state_running"]["limit_w"], 64.6)
        self.assertEqual(log["state_engine"]["shaft_pct"], 64.6)
        self.assertEqual((api.open, api.values[card.MODE], api.values[card.t.PAUSED]), (set(), 0, 1))

    def test_an_mfd_left_on_the_engine_page_is_pictured_first_and_closed(self):
        api = Fixture(mode=3)
        seen = []
        log = self.run_card(api, lambda _a, _f, _o, label, _l, **_k: seen.append((label, api.values[card.MODE])))
        self.assertEqual(log["status"], "captured")
        self.assertEqual(seen, [("pfd", 3), ("pfd_running", 3), ("mfd_engine", 3), ("mfd_strip", 0)])
        self.assertEqual(api.sent.count(card.ENGINE), 1)
        self.assertEqual((api.open, api.values[card.MODE], api.values[card.t.PAUSED]), (set(), 0, 1))

    def test_a_softkey_that_does_nothing_is_reported_and_the_mfd_closed(self):
        api = Fixture(softkey=False)
        seen = []
        log = self.run_card(api, lambda _a, _f, _o, label, _l, **_k: seen.append(label))
        self.assertEqual(log["status"], "failed")
        self.assertEqual(seen, ["pfd", "pfd_running", "mfd_strip"])
        self.assertEqual(api.sent.count(card.ENGINE), 1)
        self.assertEqual((api.open, api.values[card.t.PAUSED]), (set(), 1))

    def test_an_unpaused_or_other_version_aircraft_is_left_alone(self):
        for api in (Fixture(paused=0), Fixture(version=121)):
            with self.assertRaises(RuntimeError):
                self.run_card(api, lambda *a, **k: None)
            self.assertEqual(api.sent, [])


if __name__ == "__main__":
    unittest.main()
