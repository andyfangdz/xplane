"""Do not accept a PFT that only moves a state dataref or flashes one lamp."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_ground as g
import pft_card as p


def events():
    rows = []
    for state, length in [(0, 3), (1, 8), (2, 120), (3, 20), (4, 10)]:
        for tick in range(length):
            row = dict(brightness=.35, state=state, age=tick/10, seconds=len(rows)/10)
            row.update({"lamp_"+k: .35 if state == 3 else 0. for k in g.LIGHTS})
            rows.append(row)
    return rows


class TestPFT(unittest.TestCase):
    def test_light_interval_is_measured_from_the_ten_independent_outputs(self):
        rows = events()
        self.assertEqual(p.timeline(rows)["count"], 20)
        for k in g.LIGHTS:
            with self.subTest(lamp=k):
                other = events()
                other[140]["lamp_"+k] = 0.
                with self.assertRaises(RuntimeError):
                    p.timeline(other)

    def test_reject_short_stuck_or_absent_lamp_sequence(self):
        for bad in ("missing", "short", "stuck", "early", "wrong_state"):
            rows = events()
            for s in rows:
                if bad == "missing" or bad == "short" and s["age"] > 1.1:
                    s.update({"lamp_"+k: 0. for k in g.LIGHTS})
                if bad == "stuck" and s["state"] == 4:
                    s["lamp_fd"] = s["brightness"]
                if bad == "early" and s["state"] == 2:
                    s["age"] *= .65
                if bad == "wrong_state" and s["state"] == 1:
                    s["state"] = 5
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                p.timeline(rows)

    def test_three_character_cell_is_distinct_from_afcs_or_empty_background(self):
        for multi in (True, False):
            x = 319+(16 if multi else 0)
            for name, fill, letter in (("checking", "white", "black"), ("failed", "red", "white"),
                                       ("AFCS", "red", "white")):
                im = Image.new("RGB", (1296, 759), "blue")
                draw = ImageDraw.Draw(im)
                self.assertEqual(p.classify(im, multi)["result"], "clear")
                draw.rectangle((x,119,x+58,132), fill)
                self.assertEqual(p.classify(im, multi)["result"], "unknown")
                for col in ([10,20,30,40] if name == "AFCS" else [15,25,35]):
                    draw.rectangle((x+col,120,x+col+5,129),letter)
                self.assertEqual(p.classify(im, multi)["result"], name)


if __name__ == "__main__":
    unittest.main()
