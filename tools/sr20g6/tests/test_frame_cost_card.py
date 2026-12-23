"""Guard timing against startup overlays and incorrect MFD modes."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import frame_cost_card as card


class Fixture:
    def __init__(self):
        self.state = dict.fromkeys(card.VIEW, 0)
        self.state.update(backup=[0, 0], active=1, enabled=1, selected=1, registered=1, running=[1])
        self.commands = []
        self.draws = True
        self.delayed = None

    def get_batch(self, refs):
        s = self.state
        if self.delayed is not None:
            if self.delayed:
                self.delayed -= 1
            else:
                s["mode"] = 3-s["mode"]
                self.delayed = None
        if self.draws and s["active"] and not s["overlay"]:
            s["full" if s["mode"] else "strip"] += 1
        return {v: s[k] for k, v in card.VIEW.items()}

    def command(self, name, duration):
        self.commands.append(name)
        if name == card.ENTER:
            self.state["overlay"] = 0
        elif name == card.ENGINE:
            self.delayed = 5
        else:
            raise AssertionError(name)


class MfdTiming(unittest.TestCase):
    @patch.object(card.time, "sleep", lambda _: None)
    def test_waits_for_draw_and_never_toggles_again_during_delay(self):
        for start, want in ((0, 3), (3, 0), (0, 0), (3, 3)):
            api = Fixture()
            api.state.update(overlay=-1, mode=start)
            log = {}
            card.select_page(api, want, log)
            self.assertEqual(api.commands, [card.ENTER] + ([card.ENGINE] if start != want else []))
            self.assertEqual(log["mfd_page"], want)
            self.assertTrue(card.painting(*log["startup"][-2:], want))

    @patch.object(card.time, "sleep", lambda _: None)
    def test_no_action_on_missing_drawing_or_edit(self):
        for state in ({"editor": 1, "overlay": -1}, {"active": 0}, {"speed": 3},
                      {"backup": [1, 1]}, {"running": [0]}, {}):
            api = Fixture()
            api.state.update(state)
            api.draws = bool(state)
            with self.assertRaises(RuntimeError):
                card.select_page(api, 3, {})
            self.assertFalse(api.commands)

    def test_reject_lost_view_or_wrong_drawing_state(self):
        api = Fixture()
        for on in (True, False):
            api.state.update(active=int(on), enabled=int(on))
            a, b = card.observe(api), card.observe(api)
            card.verify_block(a, b, on, 0)
            for change in ({"mode": 3}, {"paused": 1}, {"backup": [1, 1]},
                           {"strip": a["strip"]+int(not on)}, {"active": int(not on)}):
                with self.assertRaises(RuntimeError):
                    card.verify_block(a, dict(b, **change), on, 0)
