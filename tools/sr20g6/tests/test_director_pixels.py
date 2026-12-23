"""Exercise the pitch reader on analytic coordinates, without aircraft art."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_pixels as instrument


class Ladder:
    size = (1296, 759)
    mode = "RGB"

    def __init__(self, pitch=7., bank=0., broken=None):
        self.pitch = pitch
        self.bank = math.radians(bank)
        self.broken = broken

    def getpixel(self, point):
        x, y = point[0]-586.5, point[1]-295.
        c, s = math.cos(self.bank), math.sin(self.bank)
        u, v = x*c-y*s, x*s+y*c
        if (abs(v+11.2*self.pitch-.16*abs(u)) < .032*abs(u)
                and (u < 0 or self.broken != "right")):
            return 255, 0, 255
        for level, half in instrument.LADDER:
            if self.broken != "ticks" and abs(u) < half+1 and abs(v+11.2*level) < .94:
                return 255, 255, 255
        return 17, 35, 196


class TestPitchReader(unittest.TestCase):
    def test_reads_separate_wings_against_marks(self):
        for pitch, bank in ((7., 0.), (9.4, 6.), (4.5, -5.)):
            with self.subTest(pitch=pitch, bank=bank):
                r = instrument.angle(Ladder(pitch, bank), .2)
                self.assertAlmostEqual(r["angle_deg"], pitch, delta=.16)
                self.assertGreaterEqual(r["marks"], 4)

    def test_incomplete_or_wrong_size_view(self):
        for missing in ("right", "ticks"):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                instrument.angle(Ladder(broken=missing), 0.)
        frame = Ladder()
        frame.size = (1280, 720)
        with self.assertRaises(ValueError):
            instrument.angle(frame, 0.)
