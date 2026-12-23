"""Meter observer identity, timing and native coefficient controls."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import meter_frames as mf
import warm_reversal as wr
from test_warm_reversal import synthetic

ACF = "Aircraft/SR20 G6 Field Trials/f138k/SR20_G6.acf"


def example(case=wr.CASES[0], ramp=3, late=0, sep=1):
    card = synthetic(case, path=wr.METER_PATH, ramp=ramp)
    card["acf"] = card["args"]["acf"] = ACF
    card["request"]["data"]["aircraft"]["path"] = ACF
    when = wr.segments(card)[0][-1]["time"]+.06
    lines = [mf.HEADER+f"count=9000 crossing=6000 low=6000 high=3000 extra=5800 late={late} "
             f"bad=0 gap=0 max=0.02 overflow=0 sep={sep}"]
    for i in range(-75, 401):
        ratio = 2.48 if i < late else 1.7
        pre = (i+6000)*(1+sep)
        row = mf.Frame(i+6000, pre, pre+sep, when+i*.02, 10.5 if i < 0 else 29., 2100 if i < 0 else 2700,
                       ratio, 4., 2500. if i < 0 else 2700., ratio*8.e-8)
        lines.append(mf.SAMPLE+" ".join(map(str, row)))
    return card, lines


class MeterCheck(unittest.TestCase):
    def test_bracket_separate_peaks_and_leave_open_intervals_unbounded(self):
        _, frames = mf.decode(example()[1])[0]
        seq = [r._replace(rpm=v) for r, v in zip(frames, (2731, 2730, 2731, 2732, 2729, 2733))]
        start, middle, end = mf.overspeed_intervals(seq)
        self.assertIsNone(start["high_s"])
        self.assertIsNone(end["high_s"])
        self.assertEqual(middle["count"], 2)
        self.assertAlmostEqual(middle["low_s"], .02)
        self.assertAlmostEqual(middle["high_s"], .06)
        self.assertFalse(mf.overspeed_intervals(frames))

    def test_pair_columns_only_when_individually_unique_and_close_in_time(self):
        _, frames = mf.decode(example()[1])[0]
        prior = frames[74] = frames[74]._replace(mp=11.956, ratio=2.01918793)
        current = frames[75] = frames[75]._replace(mp=12.020312, ratio=2.)
        raw = dict(time=prior.time-.03, meter_mp=12.020312, bsfc_ratio=2.019188)
        data, = mf.locate_exceptions([raw], frames)
        self.assertEqual(data["match"], "adjacent")
        self.assertEqual(data["mp_at_ratio"], prior.mp)
        self.assertEqual(data["ratio_at_mp"], current.ratio)
        for r in (dict(raw, time=prior.time-1), dict(raw, meter_mp=29.), dict(raw, bsfc_ratio=2.48)):
            self.assertEqual(mf.locate_exceptions([r], frames)[0]["match"], "unresolved")
        frames[74] = prior._replace(ratio=2.05)
        frames[75] = current._replace(ratio=2.019188)
        self.assertEqual(mf.locate_exceptions([raw], frames)[0]["match"], "same")

    def test_trial_is_only_for_separate_meter_flights(self):
        self.assertTrue(wr.valid_trial(138, ACF, 5))
        for version, name, path in ((138, ACF, 4), (139, ACF, 5), (138, ACF+"x", 5),
                                    (138, ACF.replace("f138k", "q138k"), 5)):
            self.assertFalse(wr.valid_trial(version, name, path))
        self.assertFalse(wr.ac.valid_trial(138, ACF))
        card, _ = example()
        card["args"]["path"] = 3
        with self.assertRaisesRegex(ValueError, "Unexpected flight"):
            wr.score(card)

    def test_preserves_one_late_frame_missed_by_pilot(self):
        cards, log = [], []
        for case, ramp in product(wr.CASES, wr.RAMPS):
            card, lines = example(case, ramp, late=int(not cards))
            cards.append(card)
            log.extend(lines)
        data = mf.review(cards, log)
        self.assertFalse(data["within_limit"])
        self.assertEqual(data["runs"][0]["pilot_over"], 0)
        self.assertEqual(data["runs"][0]["max_after"], 2.48)
        self.assertTrue(all(r["within_limit"] for r in data["runs"][1:]))
        with self.assertRaisesRegex(ValueError, "complete series"):
            mf.review(cards, lines)

    def test_coverage_and_identity(self):
        card, lines = example()
        result = wr.score(card)

        def check(log):
            return mf.compare(card, result, *mf.decode(log)[0])

        self.assertEqual(check(lines)["first_ratio"], 1.7)
        self.assertTrue(check(example(sep=0)[1])["within_limit"])
        for bad in (lines[1:], lines[:-2], lines[:80]+lines[81:],
                    [lines[0].replace("sep=1", "sep=0"), *lines[1:]],
                    [*lines[:76], lines[76].replace("12000 12001", "12001 12002"), *lines[77:]],
                    [lines[0]+" late=0", *lines[1:]], [lines[0].replace("gap=0", "gap=1"), *lines[1:]],
                    [lines[0].replace("bad=0", "bad=1"), *lines[1:]],
                    [*lines[:-1], lines[-1].rsplit(" ", 1)[0]+" 2e-7"]):
            with self.assertRaises(ValueError):
                check(bad)
        result["entry_rpm"] -= 50.
        with self.assertRaisesRegex(ValueError, "match this flight"):
            check(lines)


if __name__ == "__main__":
    unittest.main()
