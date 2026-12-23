import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_crank as c


def example(n=3):
    v = np.zeros((n+6, 17))
    v[3:3+n, 0] = 218.
    v[:, 1:6] = [1., 27., 70., 20., 150.]
    v[:, 6:14] = 70.
    v[3:3+n, 6:10] = 80.
    v[-3:, 6:10] = 75.
    return v


def log_rows():
    x = []
    for k in range(-20, 41):
        t = .2*k
        y = dict(zip(c.thermal.KEYS, example()[0]))
        y.update(time=t, phase="crank" if 0 <= t < 3. else "rest",
                 rpm=210. if 0 <= t < 3. else 0., paused=0, rate=1, speed=1, replay=0,
                 active=True, aircraft_match=True, path_override=0, gear=[1, 1, 1],
                 groundspeed=0., applied=1.)
        y["egt1_f"] = 110. if 0 <= t < 3. else 70.
        x.append(y)
    return x


class CrankTests(unittest.TestCase):
    def test_coverage_and_short_low_speed_attempt(self):
        for count in (2, 3, 5):
            v = next(c.brief_attempts(example(count)))
            self.assertEqual(v["seconds"], count)
            self.assertEqual(v["peak_f"], 10.)
            self.assertEqual(v["after_f"], 5.)
        for x in (example(1), example(6), example()[:-1], example()[1:]):
            self.assertFalse(list(c.brief_attempts(x)))
        for row, field, value in ((4, 0, 301.), (2, 0, 61.), (7, 0, 60.), (3, 6, np.nan),
                                  (3, 7, 0.), (1, 10, np.inf), (6, 14, 4.), (8, 16, 300.)):
            x = example()
            x[row, field] = value
            self.assertFalse(list(c.brief_attempts(x)))

    def test_independent_files_and_temperature_support(self):
        v = next(c.brief_attempts(example()))
        second = dict(v, peak_f=400.)
        hot = dict(v, before=np.array([155., 22., 520., 300.]))
        events = [(9, 1, v), (9, 1, second), (10, 1, hot)]
        out = c.summary(events, warm=False, before=v["before"])
        self.assertEqual(out["files"], 1)
        self.assertEqual(out["peak_f"], [10.]*5)
        self.assertEqual(c.summary(events, warm=True)["files"], 1)
        for i, increment in enumerate((26., 11., 61., 21.)):
            before = v["before"].copy()
            before[i] += increment
            self.assertEqual(c.summary(events, warm=False, before=before)["files"], 0)

    def test_only_unscored_polls_can_share_a_frame(self):
        x = log_rows()
        before = dict(x[0], time=-20., phase="cold")
        self.assertEqual(len(c.sampled([before, before, *x], "crank")), 4)
        with self.assertRaises(ValueError):
            c.sampled([before, before | dict(time=-21.), *x], "crank")
        with self.assertRaises(ValueError):
            c.sampled(x[:24]+x[23:], "crank")

    def test_recoil_excludes_only_this_comparison_and_cannot_mask_bad_data(self):
        rows = log_rows()
        rows[36]["rpm"] = -51.68
        with self.assertRaisesRegex(ValueError, "Excess reverse motion"):
            c.sampled(rows, "crank")
        self.assertEqual(c.score_attempt([], rows, "crank"),
                         dict(excluded="Excess reverse motion", min_rpm=-51.68))
        rows[24]["rpm"] = 351.
        with self.assertRaises(ValueError):
            c.score_attempt([], rows, "crank")
        rows[24]["rpm"] = 221.
        rows[36]["rpm"] = -49.
        self.assertEqual(c.score_attempt([], rows, "crank")["peak_f"], [10.]*4)

    def test_sample_every_phase_without_choosing_on_error(self):
        rows = log_rows()
        rows[36]["rpm"] = -14.2
        y = c.sampled(rows, "crank")
        self.assertEqual(len(y), 4)
        self.assertEqual([v["peak_f"] for v in y], [10.]*4)
        for change in (dict(rate=2), dict(replay=1), dict(time=100.), dict(rpm=-80.),
                       dict(rpm=350.), dict(applied=.8), dict(aircraft_match=False)):
            with self.assertRaises(ValueError):
                c.sampled([*rows[:24], rows[24] | change, *rows[25:]], "crank")
        with self.assertRaises(ValueError):
            c.sampled(rows[:-5], "crank")
        with self.assertRaises(ValueError):
            c.sampled(rows, "absent")


if __name__ == "__main__":
    unittest.main()
