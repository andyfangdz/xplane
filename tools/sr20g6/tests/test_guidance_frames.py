"""AFCS callback pair integrity on a simulated and a native clock."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import guidance_frames as g


def frame(n, origin=1, kind=1, sep=1, trim=.5):
    cycle = origin+n*(sep+1)
    t = n*.01
    row = g.Frame(n, cycle, cycle+sep, kind, 4 if kind == 1 else 0, 0, 1, t, 2., .01, trim, t, 85.,
                  2., .1, trim, 1.8, .3, .98, 5., -700., 1.2, trim, trim, .2, .2, -4., 0., 2., 0., 0., 0.)
    return row


def lines(rows):
    return [f"{g.START}count={len(rows)} dropped=0"]+[g.LINE+" ".join(map(str, f)) for f in rows]


class GuidanceFramesTests(unittest.TestCase):
    def test_both_clocks_fixed_trim_and_first_after_movement(self):
        for sep in (0, 1):
            rows = [frame(i, sep=sep, trim=.6 if i < 9 else .5) for i in range(14)]
            vals, = g.decode(["unrelated"]+lines(rows))
            window, = g.segments(vals)
            z = g.analyze(window)
            self.assertEqual((z["kind"], z["trim"], z["still_frames"]), (1, .6, 9))
            self.assertAlmostEqual(z["still_s"], .08)
            self.assertEqual(z["still_flags"]["electric_trim"], 9)
            self.assertEqual(z["still_step"], 0.)
            self.assertEqual(z["still_servo"], [.1, .1])

    def test_reject_bad_header_value_or_pair(self):
        rows = [frame(i) for i in range(4)]
        clean = lines(rows)
        for case in (clean[1:], clean[:-1], clean+clean[1:], [], clean[:1]+clean,
                     [clean[0].replace("dropped=0", "dropped=1")]+clean[1:],
                     clean[:3]+[clean[3]+" 8"]+clean[4:]):
            with self.assertRaises(ValueError):
                g.decode(case)
        for key, value in (("cycle", 8), ("before", -1), ("time", float("nan")), ("trim", -1.1),
                           ("kind", 3), ("index", 5), ("demand", 6), ("bits", 1 << len(g.BITS))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                g.decode(lines([rows[0]._replace(**{key: value}), *rows[1:]]))

    def test_split_exit_and_check_changed_sequence(self):
        rows = [frame(n, origin=1 if n < 2 else 7) for n in range(4)]
        self.assertEqual([len(c) for c in g.segments(rows)], [2, 2])
        for last in [frame(2)._replace(time=.1), frame(2)._replace(time=.01),
                     frame(4, sep=0), frame(1)]:
            with self.assertRaises(ValueError):
                list(g.segments([*rows[:2], last]))

    def test_response_has_a_prior_sample_only_if_it_was_observed(self):
        rows = [frame(n, kind=2)._replace(servo=.02 if n == 2 else 0.) for n in range(4)]
        z = g.analyze(rows)
        self.assertEqual(z["first_servo"]["index"], 2)
        self.assertEqual(z["previous"]["index"], 1)
        self.assertIsNone(g.analyze(rows[2:])["previous"])
        self.assertNotIn("first_servo", g.analyze(rows[:2]))


if __name__ == "__main__":
    unittest.main()
