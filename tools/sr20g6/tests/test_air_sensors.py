"""Negative checks for the isolated airborne sensor exercise."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import air_sensors as flight


class FlightBoundary(unittest.TestCase):
    @staticmethod
    def offshore():
        s = dict.fromkeys(flight.REFS, 0)
        s.update(version=139, aircraft_match=1, enabled=1, active=1, running=1, avionics=1,
                 autopilot_has_power=1, pa_ft=6000, kias=130, standby_speed=130, tas_mps=74,
                 standby_showing=1, latitude=32.25, longitude=-121.2, gps_solution=3, gps_id="KLAX",
                 page1="PFD - PFD")
        return s

    def test_standby_only_substitutes_for_known_primary_air_loss(self):
        s = self.offshore()
        flight.guard(s, 139)
        s.update(kias=0, adc1=6)
        flight.guard(s, 139)
        for field, rejected in (("adc1", 0), ("adc1", 2), ("standby_failed", 1), ("standby_showing", 0),
                                ("tas_mps", 9), ("tas_mps", 95), ("standby_speed", 10),
                                ("gps_solution", 0), ("gps_id", "KJFK"), ("latitude", 36),
                                ("longitude", -110), ("pa_ft", 6600), ("override_joystick", 1),
                                ("replay", 1), ("path_override", 1), ("bank", 28), ("pitch", -12),
                                ("on_ground", 1), ("version", 138), ("external", 1), ("pfd_overlay", 1)):
            with self.subTest(field=field, rejected=rejected), self.assertRaises(RuntimeError):
                flight.guard({**s, field: rejected}, 139)
        self.assertEqual(s["kias"], 0)

    def test_alignment_requires_both_inputs(self):
        s = dict(spin=[.98, .97], gyro_flag=[0, 0], sensor_compare=0)
        self.assertTrue(flight.aligned(s))
        for bad in (dict(spin=[.96, 1]), dict(spin=[1, .96]), dict(gyro_flag=[1, 0]),
                    dict(gyro_flag=[0, 1]), dict(sensor_compare=1), dict(sensor_compare=256)):
            self.assertFalse(flight.aligned({**s, **bad}))

    def test_selection_against_physical_failures(self):
        with patch.object(flight.pixels, "check", return_value=[]) as compare, \
             patch.object(flight.pixels, "temperature", return_value=[]) as temp, \
             patch.object(flight.adahrs_pixels, "measure", return_value=[]) as native:
            for selected, opened, external, lost in (
                    ((1, 2), (1, 0), (), "A"), ((2, 2), (1, 0), (), ""),
                    ((1, 1), (0, 1), (), ""), ((1, 2), (1, 1), (), "AT"),
                    ((1, 1), (0, 0), ("ahrs1",), "T"), ((1, 2), (0, 0), ("ahrs1",), ""),
                    ((1, 1), (0, 0), ("adc1",), "A"), ((2, 1), (0, 0), ("adc1",), "")):
                with self.subTest(selected=selected, lost=lost):
                    self.assertEqual(flight.shot_checks("frame", selected, opened, external, True), [])
                    compare.assert_called_with("frame", selected, bool(any(opened) or "adc1" in external),
                                               bool(any(opened) or "ahrs1" in external))
                    temp.assert_called_with("frame", "A" in lost)
                    native.assert_called_with("airborne", "frame", (*selected, lost))

    def test_restore_external_failure_only_if_still_owned(self):
        for entry, exit_value, writes in ((0, 6, [6, 0]), (0, 3, [6]), (6, 6, []), (2, 2, [])):
            f = flight.Flight.__new__(flight.Flight)
            f.api, f.refs, f.wait = Mock(), flight.REFS, Mock()
            f.api.get_scalar.side_effect = [entry, exit_value]
            with self.subTest(initial=entry, later=exit_value), self.assertRaises(RuntimeError):
                with f.fault("adc1"):
                    raise RuntimeError("Lost popup")
            self.assertEqual([q.args for q in f.api.set_dataref.call_args_list],
                             [(flight.REFS["adc1"], v) for v in writes])
            f.api.command.assert_not_called()


class DisconnectChecks(unittest.TestCase):
    def setUp(self):
        self.start = dict(ap_disc_events=1, ap_disc_ack=0, ap_disc_pulses=3)
        state = dict(servos=0, flight_director_mode=0, ap_disc_events=2, ap_disc_ack=0,
                     ap_disc_cause=3, ap_disc_age_s=9, autopilot_disconnect=0)
        self.item = dict(before=state, after=dict(state),
                         ap_pixels=dict(red=304, white=141, green=0, amber=0, ap=False, fd=False))

    def test_amber_and_blank_do_not_pass_for_red_warning(self):
        flight.verify_ap("red_phase", self.item, "primary", self.start)
        for p in (dict(amber=386, red=0, white=0), dict(white=0), dict(green=250),
                  dict(red=0), dict(red=41, white=56), dict(amber=27)):
            with self.subTest(p=p), self.assertRaises(RuntimeError):
                flight.verify_ap("loss", dict(self.item, ap_pixels={**self.item["ap_pixels"], **p}),
                                 "primary", self.start)

    def test_guard_both_sides_of_a_capture(self):
        for side in ("before", "after"):
            for key, value in (("ap_disc_cause", 0), ("servos", 1), ("flight_director_mode", 1),
                               ("ap_disc_events", 1), ("ap_disc_ack", 1)):
                item = {**self.item, side: {**self.item[side], key: value}}
                with self.subTest(key=key, side=side), self.assertRaises(RuntimeError):
                    flight.verify_ap("loss", item, "primary", self.start)
        self.item["before"]["autopilot_disconnect"] = 1
        with self.assertRaisesRegex(RuntimeError, "not demonstrated"):
            flight.verify_ap("red_phase", self.item, "primary", self.start)

    def test_both_flash_phases_and_acknowledgement(self):
        with self.assertRaisesRegex(RuntimeError, "wrong flash phase"):
            flight.verify_ap("white_phase", self.item, "primary", self.start)
        self.item["ap_pixels"].update(red=146, white=304)
        flight.verify_ap("white_phase", self.item, "primary", self.start)
        for side in ("before", "after"):
            self.item[side].update(ap_disc_cause=0, ap_disc_ack=1)
        with self.assertRaisesRegex(RuntimeError, "stale"):
            flight.verify_ap("acknowledged", self.item, "primary", self.start)
        self.item["ap_pixels"].update(red=0, white=0)
        flight.verify_ap("acknowledged", self.item, "primary", self.start)

    def test_manual_disconnect_recognizes_fd_in_the_shared_cell(self):
        for side in ("before", "after"):
            self.item[side].update(ap_disc_cause=0, ap_disc_events=1, flight_director_mode=1)
        self.item["ap_pixels"].update(red=0, white=0, amber=387)
        flight.verify_ap("loss", self.item, "manual", self.start)
        self.item["ap_pixels"].update(amber=0, green=181, fd=True)
        flight.verify_ap("healthy_again", self.item, "manual", self.start)
        for fields in (dict(ap=True, fd=False), dict(fd=False), dict(amber=387)):
            self.item["ap_pixels"].update(ap=False, fd=True, amber=0)
            self.item["ap_pixels"].update(fields)
            with self.subTest(fields=fields), self.assertRaises(RuntimeError):
                flight.verify_ap("healthy_again", self.item, "manual", self.start)

    def test_adc1_loss_requires_pitch_hold_and_a_visible_ap_label(self):
        for side in ("before", "after"):
            self.item[side].update(servos=1, flight_director_mode=2, heading_mode=1, vertical_mode=3,
                                   ap_disc_events=1, ap_disc_cause=0)
        self.item["ap_pixels"].update(red=0, white=0)
        with self.assertRaisesRegex(RuntimeError, "AP obscured"):
            flight.verify_ap("loss", self.item, "adc1", self.start)
        self.item["ap_pixels"].update(green=169, ap=True)
        flight.verify_ap("loss", self.item, "adc1", self.start)
        self.item["after"]["vertical_mode"] = 6
        with self.assertRaisesRegex(RuntimeError, "ALT to PIT"):
            flight.verify_ap("loss", self.item, "adc1", self.start)


if __name__ == "__main__":
    unittest.main()
