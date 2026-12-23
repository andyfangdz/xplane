"""Full-roll timing and independent, bounded flight-loop observations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reversal_timing as rt


def line(side=1, delta=0.):
    return (f"[SR20 reversal] side={side} frames=401 max_gap=0.012 "
            f"ready=1,{-30*side},0 full=1.01,{-30*side},{side} "
            f"approaching={5.00+delta},{29.9*side},{side} "
            f"crossed={5.01+delta},{30.1*side},{side}")


def pilot(side):
    return [dict(time=t, bank=side*a) for t, a in
            ((.96, -30.), (1.05, -29.9), (4.92, 28.6), (5.07, 30.9))]


class FrameTimes(unittest.TestCase):
    def test_longer_hold_requires_both_a_settled_second_and_precise_input_onset(self):
        for side in (-1,1):
            e = rt.decode(line(-side))
            q = dict(bank=30.*side, pitch=0., P=0., Q=0., R=0., beta=0.,
                     kias=78., stalled=0., warning=0., throttle=.30)
            rows = [dict(q,time=i/10) for i in range(11)]
            rt.verify_hold(rows,side,.30,e)
            with self.assertRaises(ValueError):
                rt.verify_hold(rows[1:],side,.30,e)
            for key,v in (("P",.2),("bank",30.1*side),("warning",1),("kias",74.)):
                with self.assertRaises(ValueError):
                    rt.verify_hold([*rows[:-1],dict(rows[-1],**{key:v})],side,.30,e)
            e["full"] = (1.01,side*30.1,-side)
            with self.assertRaises(ValueError):
                rt.verify_hold(rows,side,.30,e)

    def test_late_pilot_observation_remains_late_even_when_frames_faster(self):
        for side in (-1, 1):
            result = dict(limit_s=4., failures=["roll time"], direction="left" if side < 0 else "right")
            for dt, timing in ((-.025, "within"), (0., "unresolved"), (.025, "late")):
                f = rt.compare(pilot(side), rt.decode(line(side, dt)), side, result)
                self.assertAlmostEqual(f["elapsed_low_s"], 3.99+dt)
                self.assertAlmostEqual(f["elapsed_high_s"], 4.01+dt)
                self.assertAlmostEqual(f["from_pilot_read_high_s"], 4.05+dt)
                self.assertEqual(f["timing"], timing)
                self.assertEqual(result["failures"], ["roll time"])
            result["limit_s"] = None
            self.assertEqual(rt.compare(pilot(side), rt.decode(line(side)), side, result)["timing"],
                             "unscored")

    def test_malformed_or_partial_event(self):
        for old, new in (("frames=401", "frames=280"), ("0.012", "0.08"),
                         ("0.012", "nan"), ("side=1", "side=1 side=1"), ("1.01,", "1.15,"),
                         ("29.9", "30.0"), ("30.1", "29.99"), ("1,-30,0", "1,-30,1"),
                         ("30.1,1", "30.1,-1"), ("5.01", "4.99"), ("1.01,-30", "1.01,-26"),
                         ("approaching=", "lost="), ("-30,0", "nan,0")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                rt.decode(line().replace(old, new))

    def test_ambiguous_or_unrelated_observation(self):
        for text in ("", line(), "\n".join([line()]*3)):
            with self.assertRaises(ValueError):
                rt.audit(text, [("test", {})])
        for event in (rt.decode(line(-1)), rt.decode(line(1, -.25))):
            with self.assertRaises(ValueError):
                rt.compare(pilot(1), event, 1, dict(direction="right", limit_s=4.))


if __name__ == "__main__":
    unittest.main()
