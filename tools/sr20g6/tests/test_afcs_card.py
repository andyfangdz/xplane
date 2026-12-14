"""Offline G1000 flight-card checks. No simulator, network or real screenshots."""
import base64
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_card as card


class Fixture:
    def __init__(self, folder, version):
        self.folder = folder
        self.popups = set()
        self.writes = []
        self.shots = 0
        self.interrupt = None
        self.commands = {card.capture.SHOT, card.ENGINE, card.GUIDANCE,
                         *(cmd for _, cmd in card.DISPLAYS)}
        self.refs = dict(card.REFS)
        if version >= 118:
            self.refs.update({k: card.t.MOD+k for k in card.GPS_STATS})
        self.datarefs = set(self.refs.values())
        self.state = dict(version=version, enabled=1, active=0, aircraft_match=1, running=[1],
                          paused=1, time=100., pa_ft=6000., kias=130., avionics=1, servos=1,
                          heading_mode=1, heading_status=2, vertical_mode=6, alt_status=2,
                          source=2, gps_id=base64.b64encode(b"KLAX").decode(), gps_flag=1,
                          gps_has_dme=1, gps_nm=160., hsi_flag=1, backup=[0, 0], view=1026,
                          eis_registered=1, eis_selected=1, eis_full_draws=0, mfd_page=0,
                          latitude=32., longitude=-121., autopilot_has_power=1,
                          gps1_failed=0, gps2_failed=0)

    def refresh_catalogs(self):
        pass

    def require_datarefs(self, names):
        assert set(names) <= self.datarefs

    def get_raw(self, _name):
        return base64.b64encode(card.t.PATH.encode()).decode()

    def get_batch(self, names):
        s = self.state
        if not s["paused"]:
            s["time"] += .5
        if s["mfd_page"] == 3:
            s["eis_full_draws"] += 1
        # Deliberately retain the simulator's native route and DME during
        # failure. The plugin can suppress GPS-derived figures separately.
        bits = int(not s["gps1_failed"]) + 2*int(not s["gps2_failed"])
        s.update(gps_sources=bits, fuel_range_nm=300 if bits else -1,
                 fuel_economy=13 if bits else -1, fuel_endurance_hr=2.2)
        values = {ref: s.get(k, 0) for k, ref in self.refs.items()}
        return {name: values[name] for name in names}

    def get_scalar(self, name):
        return self.get_batch([name])[name]

    def set_dataref(self, name, value):
        index = card.GPS_FAILURES.index(name)
        self.state[f"gps{index+1}_failed"] = value
        self.writes.append((index, value))

    def command(self, name, _duration):
        if name.startswith("sim/operation/pause_"):
            self.state.update(paused=int(name.endswith("_on")), active=int(name.endswith("_off")))
        elif name == card.AP+"NAV":
            self.state.update(heading_mode=13, heading_status=0, gpss_status=2)
        elif name == card.AP+"heading":
            self.state.update(heading_mode=1, heading_status=2, gpss_status=0)
        elif name == card.AP+"vertical_speed":
            self.state.update(vertical_mode=4, alt_status=0, vvi_status=2)
        elif name == card.AP+"altitude_hold":
            self.state.update(vertical_mode=6, alt_status=2, vvi_status=0)
        elif name in (card.AP+"hsi_select_nav_1", card.AP+"hsi_select_gps"):
            self.state["source"] = 0 if name.endswith("nav_1") else 2
        elif name in (card.AP+"servos_off_any", card.AP+"servos_on"):
            self.state["servos"] = int(name.endswith("on"))
        elif name == card.ENGINE:
            self.state["mfd_page"] = 3-self.state["mfd_page"]
        elif name == card.capture.SHOT:
            self.shots += 1
            assert len(self.popups) == 1
            if self.interrupt == self.shots:
                raise OSError("capture interrupted")
            (self.folder/f"{self.shots}.png").write_bytes(
                bytes.fromhex("89504e470d0a1a0a0000000049454e44ae426082"))
        elif name in self.commands:
            self.popups.symmetric_difference_update({name})
        else:
            raise AssertionError(f"Unexpected command {name}")


class TestGpsCard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.shots = self.root/"Output"/"screenshots"
        self.shots.mkdir(parents=True)
        self.api = Fixture(self.shots, 118)
        self.args = SimpleNamespace(version=118, capture=True, gps_failure=True, gps_only=True,
                                    xplane=self.root, out=self.root)
        self.log = dict(version=118, trace=[], last={}, captures={}, commands=[],
                        gps_failure=True, gps_only=True)

    def fly(self):
        with patch.object(card.time, "sleep"), redirect_stdout(io.StringIO()):
            card.run(self.api, self.args, self.log)

    def restored(self):
        self.assertEqual(self.api.writes, [(0, 6), (1, 6), (1, 0), (0, 0)])
        self.assertFalse(self.api.popups)
        self.assertEqual(self.api.state["paused"], 1)
        self.assertEqual(self.api.state["mfd_page"], 0)
        self.assertEqual(self.log["cleanup_errors"], [])

    def test_readbacks_distinct_from_selector_state(self):
        self.fly()
        self.restored()
        report = card.summarize(self.log)
        self.assertTrue(report["both_faults_read"])
        self.assertFalse(report["gps_dme_lost"] or report["gps_flag_invalid"] or report["gps_id_lost"])
        self.assertNotIn("disconnect", report)
        status = report["receiver_readback"]
        self.assertEqual([r["gps_sources"] for r in status.values()], [3, 2, 0, 3])
        self.assertEqual(status["dual_gps_failure"]["fuel_range_nm"], -1)
        self.assertEqual(status["after_repair"]["fuel_economy"], 13)
        self.assertEqual(status["dual_gps_failure"]["fuel_endurance_hr"], 2.2)
        self.assertEqual(self.api.shots, 6)
        for label, shot in self.log["captures"].items():
            expected = 0 if label.startswith("after_repair") else 6
            for edge in ("before", "after"):
                self.assertEqual(shot[edge]["gps1_failed"], expected)
                self.assertEqual(shot[edge]["gps2_failed"], expected)
        self.assertTrue(self.log["captures"]["dual_gps_failure_engine"]["custom_draws_advanced"])

    def test_capture_interruption_restores_engine_popups_and_receivers(self):
        self.api.interrupt = 4
        with self.assertRaisesRegex(OSError, "capture interrupted"):
            self.fly()
        self.restored()

    def test_complete_afcs_exercise_with_optional_capture(self):
        self.log["gps_only"] = self.args.gps_only = False
        self.fly()
        self.restored()
        report = card.summarize(self.log)
        for observed in ("vs", "altitude", "gps_capture", "nav1_selected", "disconnect",
                         "failure_nav_capture", "failure_recovery", "recovered"):
            self.assertTrue(report[observed], observed)
        self.assertFalse(report["disconnect_annunciation"])
        self.assertEqual(len(self.log["captures"]), 6)

    def test_capture_preflight_rejected_without_writes(self):
        self.api.state["external"] = 1
        with self.assertRaisesRegex(RuntimeError, "cockpit"):
            self.fly()
        self.assertFalse(self.api.writes or self.log["commands"])
        self.assertEqual(self.api.state["paused"], 1)

    def test_earlier_version_without_capture_or_new_refs(self):
        self.api = Fixture(self.shots, 117)
        self.log["version"] = self.args.version = 117
        self.args.capture = False
        self.fly()
        self.restored()
        self.assertEqual(self.api.shots, 0)
        self.assertNotIn("gps_sources", self.log["last"]["dual_gps_failure"])


if __name__ == "__main__":
    unittest.main()
