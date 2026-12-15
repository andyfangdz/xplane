"""Offline tests of the window capture card. No simulator connection."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows_card as card


class Fixture:
    def __init__(self, paused=1, version=122):
        self.values = {card.VERSION_REF: version, card.t.PAUSED: paused}
        self.commands = {name for _, name in card.VIEWS} | {card.capture.SHOT}
        self.open = set()
        self.sent = []

    def refresh_catalogs(self):
        pass

    def require_datarefs(self, names):
        assert all(name in self.values for name in names)

    def get_scalar(self, ref):
        return self.values[ref]

    def command(self, name, duration):
        self.sent.append(name)
        self.open.symmetric_difference_update({name})


def arguments():
    return SimpleNamespace(version=122, xplane=Path("."), out=Path("."), acf=card.t.PATH, pointer=False)


class WindowsCardTests(unittest.TestCase):
    def run_card(self, api, screenshot):
        log = dict(status="incomplete", captures={}, errors=[])
        with patch.object(card.lifecycle, "verify_aircraft"), \
                patch.object(card.capture, "screenshot", screenshot), \
                patch.object(card.capture.time, "sleep"):
            card.run(api, arguments(), log)
        return log

    def test_every_window_is_pictured_open_and_closed_again(self):
        api = Fixture()
        seen = []

        def screenshot(_api, _folder, _out, label, _log):
            seen.append((label, set(api.open)))

        log = self.run_card(api, screenshot)
        self.assertEqual(log["status"], "captured")
        self.assertEqual([label for label, _ in seen], [label for label, _ in card.VIEWS])
        for (label, open_now), (_, name) in zip(seen, card.VIEWS):
            self.assertEqual(open_now, {name}, label)
        self.assertEqual(api.open, set())

    def test_a_failed_picture_still_closes_its_window_and_goes_on(self):
        api = Fixture()

        def screenshot(_api, _folder, _out, label, _log):
            if label == "systems_guidance":
                raise TimeoutError(label)

        log = self.run_card(api, screenshot)
        self.assertEqual(log["status"], "failed")
        self.assertEqual(len(log["errors"]), 1)
        self.assertEqual(api.open, set())
        self.assertEqual(len(api.sent), 2 * len(card.VIEWS))

    def test_an_unpaused_or_other_version_aircraft_is_left_alone(self):
        for api in (Fixture(paused=0), Fixture(version=121)):
            with self.assertRaises(RuntimeError):
                self.run_card(api, lambda *a: None)
            self.assertEqual(api.sent, [])


if __name__ == "__main__":
    unittest.main()
