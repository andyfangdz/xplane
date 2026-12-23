import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_taxi as taxi


def segment():
    x = np.tile([1300., 3.4, 13., 80., 24., 200., 0., 0., 0.], (26, 1))
    x[12:, 6] = np.minimum(4., np.arange(1., 15.))
    return x


class TaxiTests(unittest.TestCase):
    def test_still_period_and_sustained_movement(self):
        x = segment()
        self.assertEqual(len(list(taxi.moves(x))), 1)
        for a in (x[1:], x[:-1]):
            self.assertFalse(list(taxi.moves(a)))
        for row, key, value in ((1, 6, 1.), (12, 6, 28.), (17, 6, 1.), (18, 7, 112.),
                                (12, 1, np.nan), (13, 0, 2500.), (14, 8, 500.)):
            y = x.copy()
            y[row, key] = value
            self.assertFalse(list(taxi.moves(y)))

    def test_first_qualifying_event_per_file(self):
        x = segment()
        y = x.copy()
        y[:, 0] += 100.
        y[:, 3] += 60.
        events = [(1, 1, y), (1, 1, x), (2, 2, x)]
        all_moves = taxi.summarize(events)
        self.assertEqual(all_moves["files"], 2)
        self.assertEqual(all_moves["peak_rpm"][1], 1350.)
        self.assertEqual(taxi.summarize(events, cold=True)["peak_rpm"][1], 1300.)
        self.assertEqual(taxi.summarize(events, temperatures=[130., 20.])["files"], 1)

    def test_sampling_and_ground_guards(self):
        rows = []
        for i in range(-30, 70):
            r = dict(zip(taxi.FIELDS, segment()[0]))
            r.update(time=8.+.2*i, groundspeed=0. if i < 0 else 2., phase="taxi",
                     chocks=[0, 0, 0], valve=0, gear=[1, 1, 1], active=True, running=True,
                     speed=1, rate=1, paused=0, kg=1400.)
            rows.append(r)
        log = dict(motion=rows, checks=dict(taxi=True), taxi_ft=145.)
        self.assertEqual(taxi.simulated(log)["peak_rpm"], [1300.]*4)
        for patch in (dict(chocks=[0, 1, 0]), dict(paused=1), dict(speed=2), dict(valve=1), dict(time=50.)):
            with self.assertRaises(ValueError):
                taxi.simulated(log | dict(motion=rows[:26]+[rows[26] | patch]+rows[27:]))


if __name__ == "__main__":
    unittest.main()
