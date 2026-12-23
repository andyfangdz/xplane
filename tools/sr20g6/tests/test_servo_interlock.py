"""Guard the manual AP SERVOS comparison against unintended commands."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import servo_interlock as servo


def airborne():
    s = dict.fromkeys((*servo.power.REFS, *servo.EXTRA), 0)
    s.update(version=139, active=1, enabled=1, aircraft_match=1, running=1, avionics=1,
             pa_ft=6000, kias=130, heading_mode=1, vertical_mode=6, flight_director_mode=2,
             source=2, latitude=32, longitude=-121, autopilot_has_power=1,
             keypads_powered=1, cb_ap_servos_open=1, failure_ap_servos=6,
             breakers_open=1, ap_disc_cause=4)
    return s


class TestServoRelease(unittest.TestCase):
    def test_uses_the_existing_grip_switch_name(self):
        self.assertEqual(servo.power.REFS["disc_held"], "sr20g6/field/disconnect_held")

    def test_uses_readback_datarefs_not_control_commands(self):
        self.assertEqual(servo.EXTRA["side"], "sim/cockpit2/autopilot/autopilot_source")
        self.assertEqual(servo.EXTRA["on_or_cws"], "sim/cockpit2/autopilot/autopilot_on_or_cws")

    def test_only_native_disconnect_commands(self):
        self.assertEqual(servo.authorize(airborne(), "off"), "sim/autopilot/servos_off_any")
        self.assertEqual(servo.authorize(airborne(), "down"), "sim/autopilot/fdir_servos_down_one")
        with self.assertRaises(KeyError):
            servo.authorize(airborne(), "on")

    def test_skip_ambiguous_demand_wrong_aircraft_or_an_external_override(self):
        for k, v in dict(servos=1, flight_director_mode=1, side=1, paused=1, override_fd=1,
                         override_nav=1, override_autopilot=1, replay=1, path_override=1,
                         active=0, enabled=0, aircraft_match=0, on_ground=1, kias=70, bank=28,
                         latitude=33.5, longitude=-119, source=1, autopilot_has_power=0,
                         cb_ap_servos_open=0, cb_ap_servos_amps=1.2, failure_ap_servos=5,
                         failure_pitch=6, ap_disc_cause=0, disc_held=1, approach_status=1,
                         glideslope_status=2).items():
            for cmd in servo.REQUESTS:
                with self.subTest(cmd=cmd, k=k), self.assertRaises(RuntimeError):
                    servo.authorize({**airborne(), k: v}, cmd)

    def test_loss_of_power_only_permitted_with_matching_breaker_and_failure(self):
        s = {**airborne(), "autopilot_has_power": 0}
        for circuit in [None, "pitch_trim", "keypads", "roll"]:
            with self.subTest(circuit=circuit), self.assertRaises(RuntimeError):
                servo.a.guard(s, 139, interrupted_feed=circuit)
        for k in ("cb_ap_servos_open", "failure_ap_servos", "avionics"):
            with self.subTest(k=k), self.assertRaises(RuntimeError):
                servo.a.guard({**s, k: 0}, 139, interrupted_feed="ap_servos")
        servo.a.guard(s, 139, interrupted_feed="ap_servos")
        self.assertEqual(s["autopilot_has_power"], 0)


if __name__ == "__main__":
    unittest.main()
