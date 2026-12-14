"""Offline display-card recovery tests. No simulator connection."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import display_card as card


class Fixture:
    def __init__(self):
        self.data = dict.fromkeys(card.REFS, 0)
        self.data.update(version=117, paused=1, running=[1], speed=0, contact=[1, 1, 1],
                         enabled=1, eis_selected=1, eis_registered=1, backup=[1, 0], overlay=-1)
        self.names = {ref: k for k, ref in card.REFS.items()}
        self.commands = {card.PFD, card.MFD, card.BACKUP, card.ENGINE, card.ENTER,
                         card.TOGGLE, card.COMPARE, card.capture.SHOT}
        self.windows = set()

    def refresh_catalogs(self):
        pass

    def require_datarefs(self, names):
        assert all(ref in self.names for ref in names)

    def get_raw(self, ref):
        return self.data[self.names[ref]]

    get_scalar = get_raw

    def get_batch(self, names):
        s = self.data
        if s["eis_selected"] and not s["paused"]:
            if s["backup"][0] and not s["pfd"]:
                s["eis_pfd_draws"] += 1
            if s["backup"][1] and not s["mfd"]:
                s["eis_backup_draws"] += 1
            elif not s["mfd"] and not s["overlay"]:
                s["eis_full_draws" if s["mode"] else "eis_compact_draws"] += 1
        return {ref: self.get_raw(ref) for ref in names}

    def set_dataref(self, ref, value):
        key = self.names[ref]
        assert key in card.FAULTS
        self.data[key] = value
        if key != "gea":
            self.data.update(backup=[1, 1] if value else [1, 0], overlay=0 if value else -1)

    def command(self, name, duration):
        s = self.data
        if name.startswith("sim/operation/pause_"):
            s["paused"] = int(name.endswith("_on"))
        elif name == card.ENTER:
            s.update(backup=[0, 0], overlay=0)
        elif name == card.BACKUP:
            s["backup"] = [1-s["backup"][0]]*2
        elif name == card.TOGGLE:
            s["eis_selected"] = 1-s["eis_selected"]
        elif name == card.ENGINE:
            s["mode"] = 3-s["mode"]
        elif name in (card.PFD, card.MFD, card.COMPARE):
            self.windows.symmetric_difference_update({name})
        else:
            raise AssertionError(name)


class DisplayTests(unittest.TestCase):
    def test_restores_display_and_injected_faults_even_if_capture_fails(self):
        for abort in (None, "stock", "gea_failed", "backup_mfd", "mfd_failed", "pfd_survivor"):
            api = Fixture()
            log = dict(observations=[])

            def screenshot(_api, _dir, _out, label, _log, paused):
                if label == abort:
                    raise OSError("Capture failed")

            args = SimpleNamespace(version=117, xplane=Path("."), out=Path("."), acf=card.t.PATH)
            with self.subTest(abort=abort), patch.object(card.lifecycle, "verify_aircraft"), \
                    patch.object(card.time, "sleep"), patch.object(card.capture, "screenshot", screenshot):
                if abort:
                    with self.assertRaisesRegex(OSError, "Capture failed"):
                        card.run(api, args, log)
                else:
                    card.run(api, args, log)
                    self.assertEqual(log["status"], "captured")
                    self.assertEqual(api.data["backup"], [0, 0])
                self.assertFalse(api.windows)
                for key in card.FAULTS:
                    self.assertEqual(api.data[key], 0)
                self.assertEqual(api.data["mode"], 0)
                self.assertEqual(api.data["eis_selected"], 1)
                self.assertEqual(api.data["paused"], 1)
