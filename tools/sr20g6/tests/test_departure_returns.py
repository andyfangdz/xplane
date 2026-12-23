"""Recover brief releases without inferring a missing airborne sample."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import departure_returns as dr


def window(contacts):
    rows = []
    for i in range(-2, 51):
        state = [0, 1, 1] if i < 0 else contacts.get(i, [0, 0, 0])
        rows.append(dict(t=i/100., dt=.01, ground=state, gear_N=i+100. if any(state) else 0.,
                         def_m=[0.]*3, rate_mps=[0.]*3))
    return dr.departure_log.summarize(rows)


def missing(n):
    return dict(recorded_returns=[], unresolved_returns=n)


class DepartureReturns(unittest.TestCase):
    def test_two_short_intervals(self):
        w = window({2: [0, 1, 0], 4: [0, 0, 1], 5: [0, 1, 1]})
        values = dict(recorded_returns=[dict(departure=3, seconds=.0200001, peak_n=105.0001)],
                      unresolved_returns=1)
        first, second = dr.reconcile([w], 2, values)
        self.assertEqual(first["seconds"], .01)
        self.assertEqual(first["peak_n"], 102.)
        self.assertEqual(first["frame"]["wheels"], ["left"])
        self.assertIsNone(first["airborne"])
        self.assertEqual(second["frame"]["wheels"], ["left", "right"])
        self.assertEqual(second["frame"]["frames"], 2)
        self.assertEqual(second["seconds"], .0200001)
        self.assertEqual(second["departure"], 3)

    def test_partial_interval_never_published_as_complete(self):
        w = window({49: [0, 1, 0], 50: [0, 1, 0]})
        gap, short = dr.reconcile([w, window({4: [0, 0, 1]})], 2, missing(2))
        self.assertIsNone(gap["frame"])
        self.assertIsNone(gap["seconds"])
        self.assertIsNone(gap["peak_n"])
        self.assertEqual(short["peak_n"], 104.)
        with self.assertRaises(ValueError):
            dr.closed_intervals([w], 0)

    def test_counter_must_agree(self):
        w = window({2: [0, 1, 0]})
        for n, seconds, force in ((1, .01, 102.), (2, .011, 102.), (2, .01, 103.), (2, .01, float("nan"))):
            record = dict(departure=n, seconds=seconds, peak_n=force)
            with self.subTest(record=record), self.assertRaises(ValueError):
                dr.reconcile([w], 1, dict(recorded_returns=[record], unresolved_returns=0))
        with self.assertRaises(ValueError):
            dr.closed_intervals([w], 2)
        w["returns"][0]["duration_s"] += .01
        with self.assertRaises(ValueError):
            dr.closed_intervals([w], 1)

    def test_first_contact_only_in_independent_observer(self):
        f = [dict(elapsed=i/100., mains=k, gear_N=n)
             for i, (k, n) in enumerate(((1, 100.), (1, 98.), (0, 0.), (2, 1050.)))]
        a = dr.impact_span(dict(trace=f))
        self.assertEqual(a["seconds"], .02)
        self.assertEqual(a["observed_peak_n"], 100.)
        self.assertEqual(a["wheels"], ["left"])
        self.assertIsNone(dr.impact_span(dict(trace=f[:2]))["seconds"])
        with self.assertRaises(ValueError):
            dr.impact_span(dict(trace=f[1:]))

    def test_clear_departure(self):
        self.assertEqual(dr.reconcile([window({})], 0, missing(0)), [])


if __name__ == "__main__":
    unittest.main()
