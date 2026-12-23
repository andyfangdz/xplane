"""Physical replay must retain measured departures, even if another curve predicts none."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rebound_replay as replay
import departure_log

VALUES = (.18, .26, 563.7313, 1115.2600, 771.)
START = "I/FLT: Init dat_p0 type:'runway_start' apt:KEWR rwy:11 final_distance:0"


def frame(dt, x, s):
    return dict(def_m=[0., 0., x/1000], rate_mps=[0., 0., -s/1000], dt=dt/1000, vy_mps=.1)


def capture():
    lines = [START, START, "[SR20 wheels] departure frames=7 order=nose,left,right"]
    for i in range(7):
        f = 1. if i in (0, 2) else 0.
        lines.append(f"[SR20 wheels] t={(i-1)/10:.1f} dt=0.1 ground=[0, 0, {int(f)}] "
                     f"gear_N={f} vy_mps=0.1 load_N=[0, 0, {f}] "
                     f"def_m=[0, 0, {0.01*f}] rate_mps=[0, 0, -0.01]")
    return lines


class Rebound(unittest.TestCase):
    def test_z_changes_only_shallow_slowing_extension(self):
        for x, active in ((5, True), (20, False)):
            rows = [frame(10, x, 40), frame(10, x, 30), frame(10, x, 40), frame(10, x, 45)]
            y = list(replay.leg(rows, 2, VALUES, True, 0.))
            z = list(replay.leg(rows, 2, VALUES, True, 0., rate_history=True))
            self.assertEqual(y[:2], z[:2])
            self.assertEqual(z[-1], y[-1])
            if active:
                self.assertAlmostEqual(z[2][1]-1., 2*(y[2][1]-1.))
            else:
                self.assertEqual(y, z)
        with self.assertRaises(ValueError):
            list(replay.leg(rows, 2, VALUES, False, .04, rate_history=True))

    def test_u_uses_previous_coefficient_for_each_decay(self):
        import math
        rows = [frame(10, 5., 40.), frame(10, 5., 30.), frame(25, 5., 30.), frame(10, 5., 30.)]
        z = list(replay.leg(rows, 2, VALUES, True, 0., rate_history=True))
        u = list(replay.leg(rows, 2, VALUES, True, 0., rate_history=True, applied=True))
        self.assertEqual(z[:3], u[:3])
        self.assertGreater(u[3][1], z[3][1])
        self.assertAlmostEqual(u[3][1], 1+(u[2][1]-1)*math.exp(-.025/(replay.TAU*u[2][1])))
        with self.assertRaises(ValueError):
            list(replay.leg(rows, 2, VALUES, True, 0., applied=True))

    def test_change_acts_on_next_frame_only(self):
        rows = [frame(10, 7, 20), frame(10, 9, 20), frame(10, 9.5, 20),
                frame(10, 4, -30), frame(10, 9, 20)]
        before = deepcopy(rows)
        g, y = (list(replay.leg(rows, 2, VALUES, revised, 0.)) for revised in (False, True))
        self.assertEqual(g[:2], y[:2])
        self.assertEqual(g[2][1], 1.)
        self.assertGreater(y[2][1], 1.2)
        self.assertLess(y[2][0], g[2][0])
        self.assertEqual(y[-1][1], 1.)
        self.assertEqual(before, rows)

    def test_above_knee_and_compression_unchanged(self):
        rows = [frame(12, 8, 40), frame(9, 10, 50), frame(9, 9, 60),
                frame(8, 12, -1200), frame(8, 18, -330)]
        a, b = (list(replay.leg(rows, 2, VALUES, revised, .04)) for revised in (False, True))
        self.assertEqual(a, b)
        self.assertAlmostEqual(b[-1][1], 338.1/771.)

    def test_event_is_immutable(self):
        event, = departure_log.departures(capture())
        before = deepcopy(event)
        for revised in (False, True):
            r = replay.replay(event, VALUES, revised, .04)
            self.assertTrue(r["bracketed"])
            self.assertEqual(r["at_returns"][0]["frame"], 2)
            self.assertEqual(r["at_returns"][0]["observed_n"], 1.)
        self.assertEqual(before, event)
        event["frames"][0]["ground"][0] = 1
        with self.assertRaises(ValueError):
            replay.replay(event, VALUES, True, .04)

    def test_preserve_a_failed_card_and_reject_misalignment(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"Log.txt").write_text("\n".join(capture()))
            p = root/"0001-flight"/"takeoff.json"
            p.parent.mkdir()
            data = dict(field="KEWR", acf="test", status="rejected",
                        request=dict(data=dict(runway_start=dict(airport_id="KEWR", runway="11"))),
                        trace=[dict(wheels_off=i, brake_phase=0) for i in (0, 1, 2)],
                        frame_review=dict(departures=2))
            p.write_text(json.dumps(data))
            result = replay.session(root, VALUES)
            self.assertEqual(result["runs"][0]["observed_returns"], 1)
            self.assertEqual(result["runs"][0]["status"], "rejected")
            for change in (dict(field="KCDW"), dict(frame_review=dict(departures=1)),
                           dict(trace=data["trace"][:-1])):
                p.write_text(json.dumps(data | change))
                with self.assertRaises(ValueError):
                    replay.session(root, VALUES)
            p.write_text(json.dumps(data))
            (root/"Log.txt").write_text("\n".join(capture()+[START]))
            with self.assertRaises(ValueError):
                replay.session(root, VALUES)

    def test_later_window_after_extended_return(self):
        # A second burst is emitted for the final liftoff after the 0.5 s
        # capture of the first release and a brief bounce has ended.
        later = capture()[2:]
        later[3] = later[4].replace("t=0.2 ", "t=0.1 ")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"0001-flight"/"takeoff.json"
            path.parent.mkdir()
            data = dict(field="KEWR", acf="test", status="rejected",
                        request=dict(data=dict(runway_start=dict(airport_id="KEWR", runway="11"))),
                        trace=[dict(wheels_off=i, brake_phase=0) for i in (4, 5, 6, 7)],
                        frame_review=dict(departures=3))
            path.write_text(json.dumps(data))
            (root/"Log.txt").write_text("\n".join(capture()+later))
            row, = replay.session(root, VALUES)["runs"]
            self.assertEqual(row["observed_returns"], 2)
            self.assertEqual(row["replay_window"], 1)
            self.assertEqual([len(w["returns"]) for w in row["windows"]], [1, 0])
            for lines in (capture(), capture()+later+later):
                (root/"Log.txt").write_text("\n".join(lines))
                with self.assertRaises(ValueError):
                    replay.session(root, VALUES)

    def test_reject_missing_or_unassigned_start(self):
        for lines in ([], capture()[1:], capture()[2:]):
            with self.assertRaises(ValueError):
                replay.starts(lines)
