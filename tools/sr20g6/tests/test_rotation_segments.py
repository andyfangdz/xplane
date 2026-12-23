"""Keep stopped and repeated cases visible and select by sequence only."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_segments as segments


def reverse():
    return [dict(case=n, profile=p) for n, p in segments.rate.schedule(True)]


class SplitSession(unittest.TestCase):
    def test_longest_prefix_and_earliest_tie(self):
        a = reverse()
        a[0]["failed_checks"] = ["wheel recontact"]
        self.assertEqual(segments.choose([a, reverse()]), {0: 28})
        self.assertEqual(segments.choose([a[:4], a[:17], a[:2], a[16:]]), {1: 16, 3: 12})
        self.assertEqual(segments.choose([a[:6], a[6:15], a[14:]]), {0: 6, 1: 8, 2: 14})

    def test_no_split_pair_or_gap(self):
        a = reverse()
        for parts in ([a[:17], a[17:]], [a[:1], a[2:]], [a[:2], a[4:]], [a[2:], a[:2]],
                      [a[1:]], [a[:-1]], [a[:6]+a[8:]], [a, a[1:4]], [[]], []):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                segments.choose(parts)


if __name__ == "__main__":
    unittest.main()
