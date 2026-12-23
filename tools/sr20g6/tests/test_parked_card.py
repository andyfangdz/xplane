"""Separate a clear circuit failure from an inconclusive no-recoil trial."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parked_card as p


def traces():
    state = dict.fromkeys(p.REFS, 0)
    state.update(version=138, gear=1, rate=1, aircraft_match=1, active=1, cb_pitch_trim_open=1,
                 battery=1, electrics_ready=1, m1_volts=24, failure=6, parked=1)
    return [dict(state, time=4+i*.05) for i in range(420)]


class Parked(unittest.TestCase):
    def test_brief_drop_during_shaft_recoil(self):
        rows = traces()
        self.assertEqual(p.score(rows, 138)["dynamic_samples"], 0)
        rows[140].update(tach_rad_s=-5.6, parked=0)
        report = p.score(rows, 138)
        self.assertEqual(report["dynamic_samples"], 1)
        self.assertFalse(report["failures"])
        rows[140].update(active=0, electrics_ready=0, failure=0)
        self.assertEqual(set(p.score(rows, 138)["failures"]), {"dropped model", "lost breaker"})

    def test_hidden_interruptions(self):
        rows = traces()
        rows[-1]["electrics_interruptions"] = 1
        self.assertIn("interruption", p.score(rows, 138)["failures"])
        rows[3].update(tach_rad_s=-4.)
        self.assertIn("service available in reverse", p.score(rows, 138)["failures"])
        with self.assertRaises(ValueError):
            p.score(rows[:10]+rows[30:], 138)
        rows[6].update(key=4)
        with self.assertRaises(RuntimeError):
            p.score(rows, 138)


if __name__ == "__main__":
    unittest.main()
