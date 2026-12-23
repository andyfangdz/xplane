"""Only the disturbed simulated trim channel can be restored."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_trim as trim


class TrimCommands(unittest.TestCase):
    def test_each_switch_has_the_matching_axis_and_polarity(self):
        self.assertEqual(trim.ROCKERS, {
            "left": ("aileron_trim_left", "roll_trim", -1),
            "right": ("aileron_trim_right", "roll_trim", 1),
            "up": ("pitch_trim_up_elec", "trim", 1),
            "down": ("pitch_trim_down_elec", "trim", -1),
        })
        self.assertEqual(trim.REFS["trim"], "sim/cockpit2/controls/elevator_trim")
        self.assertEqual(trim.REFS["roll_trim"], "sim/cockpit2/controls/aileron_trim")

    def test_restore_only_while_paused_on_the_affected_trim(self):
        for channel in ("trim", "roll_trim"):
            api = Mock()
            api.get_scalar.side_effect = [1, .022, .002]
            trim.restore(api, channel, .002)
            api.set_dataref.assert_called_once_with(trim.REFS[channel], .002)
            api.command.assert_not_called()
            api.reset_mock()
            api.get_scalar.side_effect = [1, .002, .002]
            trim.restore(api, channel, .002)
            api.set_dataref.assert_not_called()

    def test_do_not_restore_during_flight_or_after_conflicting_input(self):
        for axis, readings in (("trim", [0]), ("trim", [1, .17]), ("roll_trim", [1, -.14]),
                               ("trim", [1, float("nan")]), ("servos", [1])):
            with self.subTest(axis=axis, readings=readings):
                api = Mock()
                api.get_scalar.side_effect = readings
                with self.assertRaises(RuntimeError):
                    trim.restore(api, axis, 0.)
                api.set_dataref.assert_not_called()
                api.command.assert_not_called()

    def test_no_false_success_when_a_restore_is_refused(self):
        api = Mock()
        api.get_scalar.side_effect = [1, .02, .02]
        with self.assertRaisesRegex(RuntimeError, "Failed trim restoration"):
            trim.restore(api, "trim", .01)
        api.set_dataref.assert_called_once_with(trim.REFS["trim"], .01)


if __name__ == "__main__":
    unittest.main()
