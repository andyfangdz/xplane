"""Aft-stick endpoint diagnostics and admissible station loadings."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import limit_review as review
import maneuvers as m


class Endpoint(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(stalled=0., time=i/10, warning=1, fpm=-700., elevator=1.,
                          elev_deg=-25., elev_right_deg=-25., Q=0., g=1., bank=0., P=0.) for i in range(51)]
        self.card = {"at_stop": self.rows[0], "stop_end": self.rows[-1]}

    def test_stops_are_distinct_from_a_break(self):
        self.assertEqual(review.event(self.card, self.rows), "elevator_limit")
        with self.assertRaises(ValueError):
            review.event({"break": self.rows[-1]}, self.rows)
        self.rows[-1].update(stalled=.2, Q=-6.)
        self.assertEqual(review.event({"break": self.rows[-1]}, self.rows), "break")
        with self.assertRaises(ValueError):
            review.event(self.card, self.rows)

    def test_sensor_disagreement_or_missing_data(self):
        self.rows[12]["elev_right_deg"] = -24.6
        with self.assertRaises(ValueError):
            review.event(self.card, self.rows)
        with self.assertRaises(ValueError):
            review.event(self.card, self.rows[:11]+self.rows[14:])

    def test_station_weights_and_moments(self):
        for weight, name in m.LIMIT_LOADS:
            seats, tanks = m.loading(weight, name)
            pilot, rear, bags = seats
            self.assertTrue(0 < pilot <= 440 and 0 <= rear <= 440 and 0 <= bags <= 130)
            self.assertTrue(0 < tanks[0] == tanks[1] <= 168)
            self.assertEqual(weight, 2184+sum(seats)+sum(tanks))
            station = (2184*141.68+pilot*143.5+rear*180+bags*208+sum(tanks)*154.9)/weight
            self.assertTrue(141.1 <= station <= 148.1)
            self.assertAlmostEqual(station, review.EMPTY_FS+review.offset_m(weight, name)/.0254)
        self.assertEqual(m.loading(2600, "fwd"), ([200., 0.], [108., 108.]))
