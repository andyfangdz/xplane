"""Keep the input-rate study independent of handover logic and wheel contact."""
from argparse import Namespace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_rate as rate


def point(**values):
    row = dict(time=21., Q=0., bank=1., P=.3, R=.1, error_deg=.2, lateral_m=.1,
               pitch=0., kias=72., stick_pitch=.11)
    return row | values


class InputRate(unittest.TestCase):
    def test_limit_only_the_aft_rate(self):
        for name, slope in (("moderate", .32), ("slow", .28)):
            for dt in (.03, .05, .2):
                args = (20., 5.4, dt, 81., .33, .17)
                row = point()
                speed = rate.timing.commands(row, *args, profile="speed")
                out = rate.rate_command(row, *args, profile=name)
                self.assertAlmostEqual(out["pitch"], .11+slope*min(dt, .1))
                self.assertLess(out["pitch"], speed["pitch"])
                self.assertEqual(out, speed | {"pitch": out["pitch"]})
                self.assertEqual(out, rate.rate_command(point(wheels=0, ft=900., height_ft=1.,
                                                            oat_c=34., gear_y_n=500.), *args, profile=name))

    def test_easing_and_before_rotation_unchanged(self):
        row = point(pitch=6., time=24., kias=78., Q=1., stick_pitch=.7)
        for cue in (None, 20.):
            args = (row, cue, 5.4, .04, 81., .33, .17)
            for label in rate.RATES:
                self.assertEqual(rate.timing.commands(*args, profile="speed"),
                                 rate.rate_command(*args, profile=label))

    def test_order_and_input_equality(self):
        restore = rate.takeoff.RUNWAYS["KSLC"]
        first, second = list(rate.schedule()), list(rate.schedule(True))
        self.assertEqual(len(first), 28)
        self.assertCountEqual(first, second)
        for i in range(0, 28, 2):
            self.assertEqual(first[i:i+2], second[i:i+2][::-1])
            cards = []
            for case, name in first[i:i+2]:
                args = Namespace(acf=sorted(rate.timing.TRIALS)[0], version=138, case=case, rate=name)
                with rate.setup(case, name):
                    card = rate.capture(args)
                    self.assertFalse(card["rate_test"]["release_eligible"])
                    self.assertEqual(card["transition"]["profile"], "speed")
                    self.assertEqual(card["transition"]["runway"], rate.timing.CASES[case-1][1])
                    cards.append(card)
                self.assertIs(rate.takeoff.pilot, rate.timing.NORMAL)
                self.assertEqual(rate.takeoff.RUNWAYS["KSLC"], restore)
            self.assertNotEqual(cards[0].pop("rate_test"), cards[1].pop("rate_test"))
            self.assertEqual(cards[0], cards[1])

    def test_restore_on_exception(self):
        runway = rate.takeoff.RUNWAYS["KSLC"]
        with self.assertRaises(RuntimeError):
            with rate.setup(1, "moderate"):
                self.assertEqual(rate.takeoff.RUNWAYS["KSLC"][0], "17")
                raise RuntimeError("stop")
        self.assertIs(rate.takeoff.pilot, rate.timing.NORMAL)
        self.assertEqual(rate.takeoff.RUNWAYS["KSLC"], runway)
        for bad in ((0, "slow"), (15, "moderate"), (2, "speed"), (True, "slow")):
            with self.assertRaises(ValueError), rate.setup(*bad):
                self.fail("accepted invalid schedule")

    def test_reject_reused_or_unmatched_runs(self):
        runs = [dict(reverse=x, release_eligible=False, rows=[
            dict(case=i, profile=k, aircraft="V", trace_sha256=f"{i}-{k}") for i, k in rate.schedule(x)])
                for x in (False, True)]
        with self.assertRaises(ValueError):
            rate.paired(*runs)
        with self.assertRaises(ValueError):
            rate.paired(runs[0], runs[0])


if __name__ == "__main__":
    unittest.main()
