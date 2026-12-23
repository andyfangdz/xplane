"""Check paired altitude offsets and native NAV transitions without X-Plane."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_nav as d
from test_toga_card import example


def fixture(folder, selected=600):
    acf = sorted(d.TRIALS)[1]
    p = folder/"director.png"
    p.write_bytes(b"capture")
    log = example("ground")
    log.update(acf=acf, refs=d.REFS, selected_ft=selected, request=d.g.e.scene(acf, True),
               script_sha256=d.g.sha(d.__file__), commands=[d.g.OFF, d.g.TOGA, d.NAV,
                                                            d.g.POP, d.g.POP, d.g.OFF],
               captures={"director": dict(sha256=d.g.sha(p))})
    for i, r in enumerate([log["initial"], *log["trace"], log["after"]]):
        r.update({k: 0 for k in (*d.NAV_KEYS, *d.GPS_KEYS)})
        r.update(height=178., time=i/10, source=2, gps_flag=1, hsi_flag=1,
                 gps_nm=8.2, gps_has_dme=1)
        if "phase" in r:
            r["altitude_dial_ft"] = selected
            if r["phase"] != "prepared":
                r["altitude_hold_armed"] = int(selected == 600)
            if r["phase"] == "adjusted":
                r.update(vertical=2, pitch_status=0, vertical_mode=10, gpss_status=1)
    log["bracket"] = [dict(log["trace"][-1], paused=True) for _ in range(2)]
    return log


class TestDirectorNav(unittest.TestCase):
    def test_above_and_below_preserve_observation(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for selected in (500, 600):
                log = fixture(folder, selected)
                result = d.review(log, folder)
                self.assertEqual(result["at_least_400"], selected == 600)
                self.assertEqual(result["altitude_armed_before_nav"], selected == 600)
                self.assertTrue(result["gps_available"])
                self.assertEqual(result["indication"], "armed_with_toga")
                # Keep a discrepant arm as evidence rather than filtering it out.
                for row in log["trace"]:
                    if row["phase"] == "selected":
                        row["altitude_hold_armed"] = 0
                self.assertFalse(d.review(log, folder)["altitude_armed_before_nav"])

    def test_interprets_axes_separately(self):
        with TemporaryDirectory() as temp:
            row = fixture(Path(temp))["trace"][-1]
            self.assertEqual(d.classify(row | dict(lateral=0, gpss_status=2)), "active_immediately")
            self.assertEqual(d.classify(row | dict(gpss_status=0)), "no_arm_indication")
            self.assertEqual(d.classify(row | dict(lateral=2, gpss_status=2)), "other")
            self.assertEqual(d.classify(row | dict(vertical=0)), "director_or_pitch_changed")
            self.assertFalse(d.guidance(row | dict(gps_flag=0)))
            self.assertFalse(d.guidance(row | dict(source=0)))
            self.assertFalse(d.guidance(row | dict(gps1_failed=6)))

    def test_prearmed_active_paused_bad_frame_or_cleanup(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            log = fixture(folder)
            for group, i, key, value in (
                    ("prepared", -1, "gpss_status", 1), ("selected", 4, "source", 1),
                    ("selected", 1, "height", 299.), ("selected", 2, "servos", 1),
                    ("selected", 2, "time", 40.), ("adjusted", -1, "nav_status", 2),
                    ("adjusted", -1, "gps_dots", float("nan")), ("adjusted", 0, "paused", 1)):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    damaged = deepcopy(log)
                    [r for r in damaged["trace"] if r["phase"] == group][i][key] = value
                    d.review(damaged, folder)
            for group, key in (("bracket", "vertical"), ("after", "flight_director_mode")):
                with self.subTest(group=group), self.assertRaises(ValueError):
                    damaged = deepcopy(log)
                    (damaged[group][0] if group == "bracket" else damaged[group])[key] = 1
                    d.review(damaged, folder)
            (folder/"director.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                d.review(log, folder)

    def test_loader_refs_retained_and_restore_even_when_action_fails(self):
        with TemporaryDirectory() as temp:
            log = fixture(Path(temp))
            start = log["initial"]
            api = Mock()
            api.get_scalar.return_value = 1
            api.commands = set(log["commands"]) | {d.g.capture.SHOT}
            args = SimpleNamespace(mode="ground", acf=log["acf"])
            pilot = d.Parked(api, args, log)
            pilot.card = Mock()
            pilot.read = Mock(side_effect=[start, log["after"]])
            pilot.observe = Mock(side_effect=RuntimeError("setup interrupted"))
            log["commands"] = []
            with patch.object(d.t, "load", side_effect=lambda a, b, o: o.update(refs={"loader": 1})), \
                    patch.object(d.t, "pause") as pause, patch.object(d.time, "sleep"):
                with self.assertRaisesRegex(RuntimeError, "setup interrupted"):
                    pilot.run()
            self.assertEqual(log["load_refs"], {"loader": 1})
            self.assertEqual(log["refs"], d.REFS)
            self.assertEqual(log["commands"], [d.g.OFF, d.g.OFF])
            api.set_dataref.assert_called_with(d.g.DIAL, start["altitude_dial_ft"])
            pause.assert_called_with(api, True)
            self.assertEqual(log["cleanup_errors"], [])
