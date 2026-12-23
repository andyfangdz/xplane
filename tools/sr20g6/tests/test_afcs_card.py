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
        if version >= 138:
            self.refs["disc_held"] = card.t.MOD+"disconnect_held"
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
        if "gps_solution" in self.refs:
            bits = 3 - s.get("fault_gps1", 0) - 2*s.get("fault_gps2", 0)
            s["gps1_failed"] = 0 if bits else 6
            s["cas_message_active"] = 3-bits+8*int(not bits)
            s["gps_solution"] = bits
        s.update(gps_sources=bits, fuel_range_nm=300 if bits else -1,
                 fuel_economy=13 if bits else -1, fuel_endurance_hr=2.2)
        values = {ref: s.get(k, 0) for k, ref in self.refs.items()}
        s["disc_held"] = 0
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
        elif name == card.AP+"hsi_select_gps2":
            self.state.update(source=3)
        elif name in (card.t.MOD+"cb_gia1", card.t.MOD+"cb_gia2"):
            idx = name[-1]
            value = 1-self.state.get("cb"+idx, 0)
            self.state["cb"+idx] = value
            self.state["gia"+idx] = 6*value
        elif name in card.FIELD_FAILURES:
            k = "fault_gps"+name[-1]
            self.state[k] = 1-self.state.get(k, 0)
        elif name == card.YOKE_DISCONNECT:
            self.state.update(servos=0, disc_held=1)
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
    def test_empty_gps_needs_independent_indicators(self):
        s = dict(source=2, gps_dest=-1, gps_id="", gps_solution=3, gps_has_dme=1,
                 servos=1, heading_mode=1, heading_status=2, alt_status=2,
                 vertical_mode=6, flight_director_mode=2, heading_dial_deg_mag_pilot=30.,
                 altitude_dial_ft=6000., empty_nav=4,
                 gps_flag=0, hsi_flag=0, gps_seq=0, nav_status=0, gpss_status=0,
                 hnav_armed=0, approach_status=0, glideslope_status=0, gps1_failed=0, gps2_failed=0)
        after = dict(s, empty_nav=5)
        self.assertTrue(card.blank_course(s))
        card.check_empty(s, [after, after])
        for k, v in (("gps_flag", 1), ("hsi_flag", 1), ("gps_seq", 1), ("source", 0),
                     ("gps_solution", 0), ("gps_id", "ABC"), ("gps_dest", 0),
                     ("hnav_armed", 1), ("gpss_status", 2), ("approach_status", 1)):
            self.assertFalse(card.blank_course({**s, k: v}))
        for k, v in (("servos", 0), ("heading_mode", 0), ("alt_status", 1), ("empty_nav", 4),
                     ("heading_dial_deg_mag_pilot", 31.), ("flight_director_mode", 1),
                     ("altitude_dial_ft", 6100.), ("empty_nav", 6)):
            with self.assertRaises(ValueError):
                card.check_empty(s, [after, {**after, k: v}, after])
        with self.assertRaises(ValueError):
            card.check_empty(s, [])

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

    def path_setup(self):
        self.args.probe_paths = True
        self.log["gps_failure"] = self.args.gps_failure = False
        self.api.commands.update({card.t.MOD+"cb_gia1", card.t.MOD+"cb_gia2",
                                  card.AP+card.SOURCE[2], card.AP+card.SOURCE[3]})
        self.api.refs.update(card.PROBE_REFS)
        self.api.datarefs.update(card.PROBE_REFS.values())

    def test_selection_probe_keeps_autopilot_in_heading(self):
        self.path_setup()
        self.fly()
        shots = self.log["captures"]
        self.assertEqual(len(shots), 18)
        self.assertEqual(shots["select_gps2_pfd"]["before"]["source"], 3)
        self.assertEqual(shots["gia1_out_mfd"]["after"]["gia1"], 6)
        self.assertEqual(self.api.writes, [(0, 6), (0, 0)])
        self.assertNotIn(card.AP+"NAV", self.log["commands"])
        self.assertEqual(self.log["after"]["source"], 2)
        self.assertFalse(self.api.popups)
        self.assertEqual(self.log["cleanup_errors"], [])

    def test_selection_probe_when_capture_fails_with_breaker_open(self):
        self.path_setup()
        self.api.interrupt = 11
        with self.assertRaisesRegex(OSError, "capture interrupted"):
            self.fly()
        self.assertEqual(self.api.writes, [(0, 6), (0, 0)])
        self.assertEqual(self.api.state["cb2"], 0)
        self.assertEqual(self.api.state["gia2"], 0)
        self.assertEqual(self.api.state["source"], 2)
        self.assertFalse(self.api.popups)
        self.assertEqual(self.log["cleanup_errors"], [])

    def test_independent_receiver_captures(self):
        self.args.receiver_pairs = True
        self.fly()
        self.assertEqual(self.api.writes, [(1, 6), (1, 0), (0, 6), (1, 6), (1, 0), (0, 0)])
        self.assertFalse(self.api.popups)
        self.assertEqual(len(self.log["captures"]), 12)
        for phase, mask in (("both_working", 3), ("gps1_failure", 2), ("gps2_failure", 1),
                            ("dual_gps_failure", 0), ("after_repair", 3)):
            for side in ("pfd", "mfd"):
                for when in ("before", "after"):
                    reading = self.log["captures"][phase+"_"+side][when]
                    self.assertEqual(reading["gps_sources"], mask)
                    self.assertEqual(reading["fuel_range_nm"] > 0, bool(mask))

    def field_setup(self):
        self.args.field_receivers = self.args.receiver_pairs = True
        self.api.commands.update(card.FIELD_FAILURES)
        self.api.refs.update({k: card.t.MOD+k for k in card.FIELD_READS})
        self.api.datarefs.update(self.api.refs.values())

    def test_receiver_training_uses_only_field_commands(self):
        self.field_setup()
        self.fly()
        self.assertEqual(self.api.writes, [])
        self.assertTrue(card.summarize(self.log)["both_faults_read"])
        for phase, mask, message in (("gps2_failure", 1, 2), ("gps1_failure", 2, 1),
                                     ("dual_gps_failure", 0, 11), ("after_repair", 3, 0)):
            s = self.log["captures"][phase+"_pfd"]["before"]
            self.assertEqual((s["gps_solution"], s["cas_message_active"]), (mask, message))
            self.assertEqual((s["gps1_failed"], s["gps2_failed"]), (0 if mask else 6, 0))
        self.assertFalse(self.log["pending"])
        self.assertFalse(self.api.popups)
        self.assertEqual(self.log["cleanup_errors"], [])

    def test_interrupted_practice_restores_both_without_writing_failures(self):
        self.field_setup()
        self.api.interrupt = 8
        with self.assertRaisesRegex(OSError, "capture interrupted"):
            self.fly()
        self.assertEqual(self.api.writes, [])
        self.assertFalse(self.log["pending"])
        self.assertEqual(self.api.state["paused"], 1)
        self.assertFalse(self.api.popups)
        self.assertEqual(self.log["cleanup_errors"], [])

    def test_preexisting_practice_left_untouched(self):
        self.field_setup()
        self.api.state["fault_gps2"] = 1
        with self.assertRaisesRegex(RuntimeError, "Pre-existing receiver"):
            self.fly()
        self.assertFalse(self.log["commands"])
        self.assertEqual(self.api.state["fault_gps2"], 1)

    def test_interruption_of_single_receiver_capture_repairs_only_that_failure(self):
        self.args.receiver_pairs = True
        self.api.interrupt = 3
        with self.assertRaisesRegex(OSError, "capture interrupted"):
            self.fly()
        self.assertEqual(self.api.writes, [(1, 6), (1, 0)])
        self.assertFalse(self.api.popups)
        self.assertEqual(self.api.state["paused"], 1)
        self.assertEqual(self.log["cleanup_errors"], [])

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

    def test_yoke_disconnect_separate_from_native_servo_command(self):
        self.api = Fixture(self.shots, 138)
        self.log["version"] = self.args.version = 138
        self.log["gps_only"] = self.args.gps_only = False
        self.fly()
        self.restored()
        report = card.summarize(self.log)
        for key in ("yoke_switch", "yoke_remains_off", "yoke_recovered"):
            self.assertTrue(report[key], key)
        for row in self.log["trace"]:
            if row["phase"] == "yoke_disconnect":
                row["servos"] = 1
        self.assertFalse(card.summarize(self.log)["yoke_switch"])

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
