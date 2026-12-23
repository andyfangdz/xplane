"""Synthetic agreement between the two independent after-flight observers."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import landing_moments as m


def sample():
    lines = [m.HEADER+"1 111 60 0"]
    obs = dict(t=12., vy=-1., frames=21, trace=[])
    for j in range(111):
        k = j-60
        row = dict.fromkeys(m.FIELDS, 0.)
        row.update(time=round(12+k/20, 3), pitch=5., kias=62., g=1., vy=-1., stick=.8, flap=1.,
                   elev_l=-20., elev_r=-20., skid_l=float(0 <= k <= 1),
                   normal=900 if k >= 0 else 0, gear=-600 if k >= 0 else 0, aero=300.)
        row["total"] = row["aero"]+row["gear"]+2.
        wheels = 0 if k < 0 else 3 if k < 10 else 7
        lines.append(f"{m.MARK}{j} {302+2*j} {wheels} "+" ".join(str(row[n]) for n in m.FIELDS))
        if 0 <= k <= 20:
            obs["trace"].append(dict(elapsed=k/20, g=1., vy=-1., mains=3, gear_N=900.))
    return lines, obs


class Moments(unittest.TestCase):
    def test_partition(self):
        lines, obs = sample()
        [(index, rows)] = m.records(lines)
        result = m.analyze(index, rows, obs)
        self.assertEqual(result["corroborated_frames"], 21)
        self.assertEqual(result["events"]["nose"]["seconds"], .5)
        self.assertIsNone(result["events"]["brake"])
        self.assertEqual(result["skid"]["l"]["count"], 2)
        self.assertEqual(result["skid"]["l"]["with_brake"], 0)
        windows = result["windows"]
        self.assertEqual(windows["before"]["impulse_nms"]["gear"], 0.)
        # The sample for the step ending at first contact is included once.
        self.assertAlmostEqual(windows["mains"]["impulse_nms"]["gear"], -300.)
        self.assertAlmostEqual(windows["mains"]["trapezoid_nms"]["gear"], -285.)
        self.assertAlmostEqual(windows["mains"]["impulse_nms"]["residual"], 1.)
        for key in ("gear", "total", "aero", "residual"):
            self.assertAlmostEqual(sum(windows[k]["impulse_nms"][key] for k in ("initial", "later")),
                                   windows["mains"]["impulse_nms"][key])

    def test_corrupt_frames(self):
        for k, delta in (("g", .00002), ("vy", .001), ("elapsed", .00001), ("gear_N", .01),
                         ("mains", -1)):
            lines, obs = sample()
            obs["trace"][3][k] += delta
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "frame mismatch"):
                m.analyze(*next(m.records(lines)), obs)

    def test_partial_duplicate_corrupt_or_disordered(self):
        lines, _ = sample()
        for bad in (lines[:-1], lines[1:], lines+lines[-1:], lines[:17]+lines[18:],
                    lines[:15]+lines[14:], [m.HEADER+"1 111 60 1"]+lines[1:],
                    [m.HEADER+"1 111 61 0"]+lines[1:],
                    [m.HEADER+"1 110 60 0"]+lines[1:-1]):
            with self.assertRaises(ValueError):
                list(m.records(bad))
        for old, new in (("0 302 0", "0 303 0"), (" 9.0 ", " 9.05 "), (" 9.0 ", " nan "),
                         ("-20.0", "-29.0")):
            with self.assertRaises(ValueError):
                list(m.records([lines[0], lines[1].replace(old, new), *lines[2:]]))

    def test_no_nose_or_early_nose(self):
        for when in (4, 100):
            lines, obs = sample()
            i, rows = next(m.records(lines))
            for j, row in enumerate(rows[i:]):
                row["wheels"] = 3 if j < when else 7
            with self.assertRaisesRegex(ValueError, "nose windows"):
                m.analyze(i, rows, obs)


if __name__ == "__main__":
    unittest.main()
