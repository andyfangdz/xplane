"""Separate immediate capture, arming and lack of an indication on either axis."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_button as d
from test_toga_card import example


def fixture(path):
    c = next(iter(d.TRIALS))
    p = path/"director.png"
    p.write_bytes(b"capture")
    a = example("ground")
    a.update(acf=c, button="flc", version=138, request=d.g.e.scene(c, True), refs=d.REFS,
             script_sha256=d.g.sha(d.__file__), commands=[d.g.OFF, d.g.TOGA, d.BUTTONS["flc"],
                                                         d.g.POP, d.g.POP, d.g.OFF],
             captures={"director": dict(sha256=d.g.sha(p))})
    for r in [a["initial"], *a["trace"], a["after"]]:
        r.update(heading_status=0, heading_bug=90., speed_status=0, bug_kias=78.)
        if r.get("phase") == "adjusted":
            r.update(pitch_status=0, speed_status=2, vertical_mode=5)
    a["bracket"] = [dict(a["trace"][-1], paused=True) for _ in range(2)]
    return a


class ButtonTest(unittest.TestCase):
    def test_complete_and_changed_capture(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            log = fixture(folder)
            self.assertEqual(d.review(log, folder)["indication"], "active_immediately")
            (folder/"director.png").write_bytes(b"different")
            with self.assertRaises(ValueError):
                d.review(log, folder)

    def test_keep_loader_and_flight_director_channels_separate(self):
        log = {}
        probe = d.Parked(Mock(), SimpleNamespace(mode="ground", acf=sorted(d.TRIALS)[0]), log)
        probe.card = Mock()
        probe.card.verify.side_effect = RuntimeError("stop before input")
        with patch.object(d.t, "load", side_effect=lambda api, args, data: data.update(refs={"loader": "only"})):
            with self.assertRaisesRegex(RuntimeError, "stop before input"):
                probe.run()
        self.assertEqual(log["load_refs"], {"loader": "only"})
        self.assertEqual(log["refs"], d.REFS)
        probe.api.command.assert_not_called()

    def test_not_armed(self):
        before = dict(flight_director_mode=1, servos=0, vertical=2,
                      lateral=2, heading_status=0, speed_status=0)
        for btn, key, axis in (("flc", "speed_status", "vertical"), ("hdg", "heading_status", "lateral")):
            self.assertEqual(d.response(btn, before, before), "no_arm_indication")
            self.assertEqual(d.response(btn, before, before | {key: 1}), "armed_with_toga")
            self.assertEqual(d.response(btn, before, before | {key: 2, axis: 0}), "active_immediately")
            self.assertEqual(d.response(btn, before, before | {key: 2}), "other")
            with self.assertRaises(ValueError):
                d.response(btn, before, before | {"servos": 1})

    def test_unsafe_or_changed_mode(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for group, key, value in (("trace", "servos", 1), ("bracket", "vertical_mode", 10),
                                      ("trace", "gs", .6), ("trace", "bug_kias", float("nan"))):
                log = fixture(folder)
                log[group][-1][key] = value
                with self.assertRaises(ValueError):
                    d.review(log, folder)


if __name__ == "__main__":
    unittest.main()
