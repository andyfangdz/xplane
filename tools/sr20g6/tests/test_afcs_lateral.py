"""Independent checks for the timed PFD flight exercise."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_lateral as l


class Lateral(unittest.TestCase):
    @staticmethod
    def sample(name, elapsed):
        label, limit, heading = l.TESTS[name]
        active = elapsed >= limit
        lines = {f"line_{i}": 0 for i in range(l.cas.LINES)}
        if active:
            lines["line_0"] = 101+l.cas.NAMES.index(label)
        return dict(lines, time=21.+elapsed, lateral_s=min(elapsed, limit),
                    heading_mode=heading, roll_status=2*(1-heading),
                    heading_status=2*heading, cas_unacked=int(active), cas_softkey=int(active))

    def test_only_confirmed_modes_qualify(self):
        for name in l.TESTS:
            s = self.sample(name, 1)
            self.assertEqual(l.mode(s), name)
            for field in ("heading_mode", "roll_status", "heading_status"):
                self.assertIsNone(l.mode(dict(s, **{field: 4})))

    def test_cross_check_both_durations_against_sim_time(self):
        for name, (_, limit, _) in l.TESTS.items():
            rows = [self.sample(name, limit+i*.2) for i in range(-10, 5)]
            self.assertEqual(l.measure(rows, name, 21.), limit)
            for i, key, value in [(0, l.TIMER, limit), (0, "line_0", rows[-1]["line_0"]),
                                  (-1, "line_0", 0), (-1, "cas_unacked", 0), (-1, "cas_softkey", 2),
                                  (-1, "heading_mode", 10), (-1, "time", 0)]:
                bad = deepcopy(rows)
                bad[i][key] = value
                with self.subTest(mode=name, key=key), self.assertRaises(RuntimeError):
                    l.measure(bad, name, 21.)


if __name__ == "__main__":
    unittest.main()
