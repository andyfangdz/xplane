"""Timing, movement coverage and identity checks for the read-only trim observer."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import trim_frames as tf


def sample(sep=1, rate=.1):
    start = .16
    lines = [tf.HEADER+f"count=61 first=0 end=0.6 start={start} last={start-rate*.12} "
             f"changes=12 loaded=12 gap=0 bad=0 max=0.01 invalid=0 sep={sep}"]
    for i in [0, *range(18, 35), 60]:
        pre = 100+i*(1+sep)
        value = start-rate*max(0., min(.12, (i-20)/100))
        f = tf.Frame(i, pre, pre+sep, i/100, value, float(20 < i <= 32), 1427., 1.)
        lines.append(tf.SAMPLE+" ".join(map(str, f)))
    return lines


def pilot():
    pilot = dict(case=[3150, "mid"], final=[dict(direction=-1, button_s=.1, rate=None, delta=-.012)],
                 climb=[], clock={"verified": True}, failures=["no measurable sustained trim pulse"])
    card = dict(version=138, acf="Aircraft/SR20 G6 Field Trials/r138w/SR20_G6.acf",
                script_sha256=tf.digest(tf.flight.__file__), pilot_sha256=tf.digest(tf.flight.m.__file__),
                review=pilot, trace=[dict(time=.01, trim=.16), dict(time=.15, phase="approach",
                                    trim=.16, pulse=-1, flaps=1.), dict(time=.59, trim=.148)])
    return card


class TestTrimFrames(unittest.TestCase):
    def test_both_cycle_conventions_preserve_missing_web_rate(self):
        for sep in (0, 1):
            info, rows = tf.decode(sample(sep))[0]
            card = pilot()
            with patch.object(tf.flight, "score", return_value=card["review"]):
                result = tf.pair(card, info, rows)
            self.assertEqual(result["api_failures"], ["no measurable sustained trim pulse"])
            self.assertTrue(result["frame_rates_and_load"])
            self.assertAlmostEqual(result["pulses"][0]["rate"], .1)
            self.assertEqual(result["pulses"][0]["count"], 12)

    def test_rejects_bad_clocks_missing_rows_silent_stroke_and_bad_log(self):
        info, rows = tf.decode(sample())[0]
        for field in ("gap", "bad", "invalid", "changes", "loaded"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                tf.segments(info | {field: 1}, rows)
        for change in (dict(before=0), dict(time=.1), dict(trim=float("nan")), dict(amps=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                tf.segments(info, rows[:8]+[rows[8]._replace(**change)]+rows[9:])
        with self.assertRaises(ValueError):
            tf.segments(info, rows[:8]+rows[9:])
        with self.assertRaises(ValueError):
            tf.segments(info, rows[:1]+rows[-1:])
        for bad in ([], sample()[1:], [tf.HEADER+"unknown=1"], sample()+[tf.SAMPLE+"0"]):
            with self.assertRaises(ValueError):
                tf.decode(bad)

    def test_reversal_few_samples_missing_load_and_slow_motion(self):
        info, rows = tf.decode(sample(rate=.05))[0]
        block, = tf.segments(info, rows)
        self.assertFalse(tf.measure(block)["within_rate"])
        with self.assertRaises(ValueError):
            tf.measure(block[:5])
        a, b = block[4]
        with self.assertRaises(ValueError):
            tf.measure(block[:4]+[(b, a)]+block[5:])
        self.assertEqual(tf.measure(block[:4]+[(a, b._replace(amps=0))]+block[5:])["missing_load"], 1)

    def test_wrong_trial_time_sign_mass_or_reference(self):
        info, rows = tf.decode(sample())[0]
        card = pilot()
        with patch.object(tf.flight, "score", return_value=card["review"]):
            for update in (dict(acf="other"), dict(version=137), dict(script_sha256=""),
                           dict(error="rejected"), dict(review={})):
                with self.subTest(update=update), self.assertRaises(ValueError):
                    tf.pair(card | update, info, rows)
            with self.assertRaises(ValueError):
                tf.pair(card, info, [r._replace(kg=1179.) for r in rows])
            for update in (dict(time=.36), dict(pulse=1), dict(trim=.15), dict(flaps=0)):
                with self.subTest(update=update), self.assertRaises(ValueError):
                    trace = pilot()["trace"]
                    trace[1].update(update)
                    tf.pair(card | dict(trace=trace), info, rows)
