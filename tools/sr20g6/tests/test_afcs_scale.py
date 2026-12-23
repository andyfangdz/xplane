"""Pixel and motion rejection cases for the off-axis PFD scale."""
import math
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_scale as scale


def row(t, roll, limits, servo=0, held=False):
    return dict(time=t, phase="observe", servos=0, flight_director_mode=0, override_esp=0, afcs_faults=0,
                roll1=roll, roll_servo=servo, disc_held=held, **dict(zip(scale.LIMITS, limits)))


def marks(bank, left, right, single=False):
    image = Image.new("RGB", (1296*3, 759*3), "#4867DF")
    draw = ImageDraw.Draw(image)
    for mark in (-left, right):
        if not mark:
            continue
        a = math.radians(mark-bank)
        # Construct two lines from endpoints on the display's annulus.
        for offset in ([0] if single else [-2.15, 2.15]):
            def screen(r):
                p = a + math.atan(offset/r)
                x, y = 463+r*math.sin(p), 283-r*math.cos(p)
                return int(3*(162+x*940/1024)), int(3*(69+y*612/768))
            draw.line([screen(174), screen(212)], "white", width=5)
    return image.resize((1296, 759), Image.Resampling.BOX)


class Scale(unittest.TestCase):
    def test_pair_rotates_with_horizon_and_hides_behind_wing(self):
        for bank, limits in [
            (0, (45, 45)), (36, (45, 30)), (-38, (30, 45)),
            (49, (45, 30)), (-47, (30, 45)), (0, (0, 0))
        ]:
            with self.subTest(bank=bank):
                frame = marks(bank, *limits)
                scale.check_image(frame, row(0, bank, limits), limits)
        for image in (marks(0, 45, 45), marks(34, 30, 45), marks(34, 45, 30, True),
                      marks(34, 45, 45), marks(34, 45, 0)):
            with self.assertRaises(RuntimeError):
                scale.check_image(image, row(0, 34, (45, 30)), (45, 30))

    def test_trip_and_release_must_be_sustained(self):
        signs = (-1, 1)
        for sign in signs:
            hidden, ready = scale.HIDDEN, scale.READY
            case = "left" if sign == -1 else "right"
            active = scale.ACTIVE[case]
            trial = dict(case=case, interrupt=False, captures={"neutral": {"before": row(0, 0, ready)}})
            samples = [row(t*.33, sign*b, active if t < 9 else ready, -.21*sign)
                       for t, b in enumerate([49, 48, 45, 41, 38, 36, 34, 33, 29, 29, 29], 1)]
            self.assertEqual(scale.check_motion(dict(trial, trace=samples)), ready)
            for i, bad in [(4, dict(zip(scale.LIMITS, ready))), (9, dict(zip(scale.LIMITS, active))),
                           (2, {"servos": 1}), (4, {"disc_held": 1}), (0, {"override_esp": 1})]:
                trace = samples.copy()
                trace[i] = {**trace[i], **bad}
                with self.assertRaises(RuntimeError):
                    scale.check_motion(dict(trial, trace=trace))
            trace = [row(t*.3, sign*49, hidden, held=True) for t in range(1, 12)]
            self.assertEqual(scale.check_motion(dict(trial, trace=trace, interrupt=True)), hidden)
            trace[-1].update(roll_servo=.025)
            with self.assertRaises(RuntimeError):
                scale.check_motion(dict(trial, trace=trace, interrupt=True))


if __name__ == "__main__":
    unittest.main()
