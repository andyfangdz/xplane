"""Fault cleanup, isolation and comparator boundaries without a simulator."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_power as power
import sensor_split as split


class PowerAndSensors(unittest.TestCase):
    def test_breaker_failure_restores_only_the_requested_feed(self):
        for case in power.CIRCUITS:
            api = Mock()
            selector = power.REFS["cb_"+case+"_open"]
            native = power.REFS["failure_"+case]
            command = power.t.MOD+"cb_"+case
            state = {selector: 0, native: 0}
            api.get_scalar.side_effect = state.__getitem__
            calls = []

            def key(client, log, name, wait):
                self.assertEqual(name, command)
                calls.append(name)
                state[selector] = 1-state[selector]
                state[native] = 6*state[selector]

            with self.subTest(case=case), patch.object(power.a, "key", key):
                with self.assertRaisesRegex(RuntimeError, "Lost popup"):
                    with power.interrupt(api, {}, case):
                        self.assertEqual(state[native], 6)
                        raise RuntimeError("Lost popup")
                self.assertEqual(calls, [command, command])
                self.assertFalse(state[selector])
                self.assertFalse(state[native])
                state[selector] = 1
                with self.assertRaisesRegex(RuntimeError, "already open"):
                    with power.interrupt(api, {}, case):
                        self.fail()
                self.assertEqual(len(calls), 2)
                api.set_dataref.assert_not_called()

    def test_no_preexisting_failure_repaired_or_replaced(self):
        for fault in (*power.FAILURE, *split.FAULTS):
            for entry in (1, 3, 5, 6):
                with self.subTest(fault=fault, selector=entry):
                    api = Mock()
                    api.get_scalar.return_value = entry
                    ctx = (split.error(api, fault) if fault in split.FAULTS
                           else power.interrupt(api, {}, fault))
                    with self.assertRaisesRegex(RuntimeError, "Pre-existing"):
                        with ctx:
                            self.fail()
                    api.set_dataref.assert_not_called()
                    api.command.assert_not_called()

    def test_external_replacement_of_failure_survives(self):
        for fault in ("roll", "pitch", *split.FAULTS):
            api = Mock()
            api.get_scalar.side_effect = [0, 6, 4, 4]
            ctx = (split.error(api, fault) if fault in split.FAULTS
                   else power.interrupt(api, {}, fault))
            with self.assertRaisesRegex(RuntimeError, "change"):
                with ctx:
                    pass
            self.assertEqual([q.args[1] for q in api.set_dataref.call_args_list], [6])
            api.command.assert_not_called()

    def test_restore_after_an_interrupted_selector(self):
        for fault in ("roll", "pitch", *split.FAULTS):
            api = Mock()
            api.get_scalar.side_effect = [0, 6, 6, 0]
            ctx = (split.error(api, fault) if fault in split.FAULTS
                   else power.interrupt(api, {}, fault))
            with self.assertRaisesRegex(RuntimeError, "capture timeout"):
                with ctx:
                    raise RuntimeError("capture timeout")
            sel = (split.EXTRA[fault] if fault in split.FAULTS
                   else power.REFS["failure_"+fault])
            self.assertEqual([q.args for q in api.set_dataref.call_args_list], [(sel, 6), (sel, 0)])
            api.command.assert_not_called()

    def test_controller_and_servo_feeds_are_independent(self):
        for case in (None, *power.FAILURE):
            state = dict.fromkeys(power.REFS, 0)
            state.update(keypads_powered=int(case != "keypads"))
            if case:
                state["failure_"+case] = 6
            if case in power.CIRCUITS:
                state["breakers_open"] = state["cb_"+case+"_open"] = 1
            power.verify_faults(state, case)
            for other in power.FAILURE:
                if other != case:
                    with self.assertRaises(RuntimeError):
                        power.verify_faults({**state, "failure_"+other: 6}, case)
            if case in power.CIRCUITS:
                with self.assertRaises(RuntimeError):
                    power.verify_faults({**state, "cb_"+case+"_amps": .25}, case)

    def test_comparator_intervals_are_strict_and_require_matching_baro(self):
        s = dict(airspeed_kts_pilot=80, airspeed_kts_copilot=70,
                 altitude_ft_pilot=6000, altitude_ft_copilot=5800, baro=29.92, secondary_baro=29.92)
        self.assertEqual(split.differences(s), 0)
        s.update(airspeed_kts_pilot=80.1, altitude_ft_copilot=5799)
        self.assertEqual(split.differences(s), 768)
        s["secondary_baro"] = 29.91
        self.assertEqual(split.differences(s), 256)
        s.update(airspeed_kts_pilot=10, airspeed_kts_copilot=35)
        self.assertEqual(split.differences(s), 0)
        s.update(airspeed_kts_copilot=35.1)
        self.assertEqual(split.differences(s), 256)


if __name__ == "__main__":
    unittest.main()
