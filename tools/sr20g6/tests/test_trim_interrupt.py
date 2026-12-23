"""Compare a held disconnect with an interrupt during powered trim motion."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rigging_card as rig


def trial(phase, plan):
    events = [dict(command=cmd, duration=duration, before=at, after=at+.01, time=10+at)
              for at, cmd, duration in plan]
    sign = 1 if phase.startswith("up_") else -1
    duration = 0 if phase.endswith("_inhibit") else .75 if phase.endswith("_stop") else 1.75
    return events, [dict(time=10+i/20, wall=i/20, open_pitch=0, open_roll=0, fault_pitch=0, fault_roll=0,
                         input_pitch=0., input_roll=0., input_yaw=0., trim_roll=0.,
                         trim_pitch=sign*.05*min(duration, i/20), amps_pitch=1. if i/20 < duration else 0.)
                    for i in range(101)]


class Interrupt(unittest.TestCase):
    def test_both_directions_and_orders(self):
        cases = list(rig.interrupt_cases())
        self.assertEqual(len(cases), 8)
        for phase, plan in cases:
            events, rows = trial(phase, plan)
            self.assertEqual(rig.switch_response(phase, plan, events, rows)["errors"], [])
            if phase.endswith(("_stop", "_inhibit")):
                rows[-22].update(trim_pitch=.14, amps_pitch=.32)
            else:
                for r in rows:
                    r["trim_pitch"] = 0.
            self.assertTrue(rig.switch_response(phase, plan, events, rows)["errors"])

    def test_held_switch_preconditions(self):
        phase, plan = list(rig.interrupt_cases())[2]
        events, rows = trial(phase, plan)
        for r in rows:
            r["trim_pitch"] = 0.
        self.assertIn("trim not running before interrupt", rig.switch_response(phase, plan, events, rows)["errors"])
        for bad in (rows[:10]+rows[15:], rows[:-15], [dict(row, open_pitch=1.) for row in rows]):
            with self.assertRaises(ValueError):
                rig.switch_response(phase, plan, events, bad)
        events[-1]["command"] = "wrong"
        with self.assertRaises(ValueError):
            rig.switch_response(phase, plan, events, rows)

    def test_rocker_telemetry_checks_the_overlap_and_release(self):
        for phase, plan in rig.interrupt_cases():
            events, rows = trial(phase, plan)
            for r in rows:
                r.update(switch_pitch=0, switch_roll=0, switch_disconnect=0)
                for at, command, duration in plan:
                    if at < r["wall"] < at+duration:
                        if command == rig.DISC:
                            r["switch_disconnect"] = 1
                        else:
                            r["switch_pitch"] = 1 if phase.startswith("up_") else -1
            self.assertFalse(rig.switch_response(phase, plan, events, rows)["errors"])
            rows[23]["switch_pitch"] = 0
            rows[-1]["switch_disconnect"] = 1
            errors = rig.switch_response(phase, plan, events, rows)["errors"]
            self.assertIn("missing switch overlap", errors)
            self.assertIn("switch still pressed", errors)
