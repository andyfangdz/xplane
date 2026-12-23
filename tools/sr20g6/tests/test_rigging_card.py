"""Static travel, trim direction and breaker isolation for the parked test."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rigging_card as r


def trace():
    keys = {r.c.LOCK, *r.TRIM.values(), *r.c.YOKE.values()}
    path = "Aircraft/SR20 G6 Field Trials/r138a/SR20_G6.acf"
    rows = []

    def add(label, axes, trim):
        s = dict.fromkeys(set(r.READS | r.SWITCHES)-{"elevator", "aileron", "rudder"}, 0)
        s.update(phase=label, time=.1*len(rows), version=138, matched=1, rate=1, ready=1,
                 lock=1, active=1, pitch_time=10, roll_time=10, surfaces=r.expected(axes, trim))
        s.update({"input_"+k: v for k, v in axes.items()})
        s.update({"trim_"+k: v for k, v in trim.items()})
        rows.append(s)
        return s

    for axes, trim, name in r.poses():
        add(name, axes, trim)
    for axis in r.MOTORS:
        for phase, sign in (("up", 1), ("down", -1), ("open", 0), ("restored", 1)):
            for i in range(29):
                s = add(axis+"_"+phase, {}, {axis: sign*i/100})
                s["open_"+axis] = int(sign == 0)
                s["fault_"+axis] = 6 * int(sign == 0)
                s["amps_"+axis] = abs(sign)
                s["switch_"+axis] = sign or 1
    for name, sign in (("stop_up", 1), ("stop_down", -1)):
        for i in range(201):
            add(name, {}, {"pitch": sign*(i/100-1)})["amps_pitch"] = 1
    return dict(status="pass_pending_log_review", trace=rows, version=138, acf=path,
                sample_refs=r.READS | r.SWITCHES, engine=False, request={"data": {"aircraft": {"path": path}}},
                before=dict.fromkeys(keys, 0.), after=dict.fromkeys(keys, 0.),
                settled_interruptions=0, restore_errors=[], errors=[])


class Rigging(unittest.TestCase):
    def test_grip_photographs_verify_axes_spots_and_camera_restore(self):
        before = {key: float(i)/10 for i, key in enumerate(r.HEAD)}
        before[r.SPOTS] = 1
        data = before.copy()
        api = Mock()
        api.get_batch.side_effect = lambda names: {k: data[k] for k in names}
        api.set_dataref.side_effect = data.__setitem__
        log = dict(trace=[], errors=[], engine=True)
        args = SimpleNamespace(shots=Path("unused"), out=Path("unused"))
        card = SimpleNamespace(api=api, log=log, args=args, verify=Mock())

        def record(api, source, target, name, log, paused):
            self.assertFalse(paused)
            self.assertEqual(data[r.SPOTS], name.endswith("_spots"))
            log["captures"][name] = {}

        with patch.object(r.time, "sleep"), patch.object(r.capture, "screenshot", side_effect=record):
            for axes, trim, name in r.poses(extra=True):
                pos = {k: axes.get(k, 0.) for k in r.YOKES}
                data.update({ref: pos[k] for k, ref in r.YOKES.items()})
                log["trace"].append(dict(phase=name, animated=pos))
                r.photograph(card, name)
                self.assertEqual({k: data[k] for k in before}, before)
        self.assertEqual(r.review_views(log), 21)
        log["views"]["neutral"]["frames"]["panel"][r.SPOTS] = 1
        with self.assertRaises(ValueError):
            r.review_views(log)
        with patch.object(r.time, "sleep"), patch.object(r.capture, "screenshot", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                r.photograph(card, "neutral")
            self.assertEqual({k: data[k] for k in before}, before)

    def test_both_animation_drivers_include_the_moving_trim_center(self):
        log = trace()
        first = log["trace"][0]
        log.update(yokes=True, yoke_refs=r.YOKES, trace=[])
        for i, (axes, trim, name) in enumerate(r.poses(extra=True)):
            row = dict(first, phase=name, time=.5*i, surfaces=r.expected(axes, trim))
            for k in r.TRIM:
                row["input_"+k] = axes.get(k, 0.)
                row["trim_"+k] = trim.get(k, 0.)
            el, _, left, *_ = row["surfaces"]
            row["animated"] = dict(pitch=-el/(25 if el < 0 else 15), roll=left/12.5)
            log["trace"].append(row)
        self.assertFalse(r.review(log)["errors"])
        approach = next(s for s in log["trace"] if s["phase"] == "fixed approach trim")
        approach["animated"]["pitch"] = 0.
        self.assertIn("yoke and surface disagree", r.review(log)["errors"])
        approach["animated"]["roll"] = float("nan")
        with self.assertRaises(ValueError):
            r.review(log)

    def test_replay_requires_real_movement_and_restoration(self):
        log = trace()
        self.assertFalse(r.review(log)["errors"])
        log["trace"][-18]["surfaces"][1] += 3.
        self.assertIn("surface mismatch during trim movement", r.review(log)["errors"])
        log["after"][r.c.LOCK] = 1
        with self.assertRaises(ValueError):
            r.review(log)
        log = trace()
        log["trace"][22]["interruptions"] += 1
        with self.assertRaises(RuntimeError):
            r.review(log)
        log = trace()
        log["trace"].pop(1)
        with self.assertRaises(ValueError):
            r.review(log)

    def test_travel_and_spring_centers(self):
        self.assertEqual(r.expected(dict(pitch=1, roll=-1, yaw=1), dict(pitch=-1, roll=1)),
                         [-25, -25, -12.5, 12.5, 20])
        self.assertEqual(r.expected(dict(pitch=-1, roll=1, yaw=-1), dict(pitch=1, roll=-1)),
                         [15, 15, 12.5, -12.5, -20])
        self.assertEqual(r.expected({}, {}), [0., 0., .125, -.125, 0.])
        self.assertEqual(r.expected({}, dict(pitch=-1, roll=-1)), [10.5, 10.5, -6., 6., 0.])
        self.assertEqual(r.expected({}, dict(roll=1))[2], 6.)
        self.assertEqual(r.expected({}, dict(roll=-.5))[2], -2.9375)
        self.assertEqual(r.expected({}, dict(roll=.5))[2], 3.0625)
        # Actual centered-grip readbacks. Two exceed the original 0.4
        # degree estimate when the taper of the fixed tab is included.
        for value, observed in ((-1, .22854), (-.5, -.41161), (.5, .26515), (1, -.47854)):
            residual = r.expected({a: -r.offset(a, value) for a in r.MOTORS}, dict.fromkeys(r.MOTORS, value))
            self.assertAlmostEqual(residual[0], 0.)
            self.assertAlmostEqual(residual[2]-.125, observed, places=5)
            self.assertEqual(abs(residual[2]-.125) >= .40, value in (-.5, 1))

    def test_continuous_motor_both_ways(self):
        for side in (-1, 1):
            for seconds in (15, 20, 40):
                rows = [dict(time=i/10, trim_pitch=side*(i/(5*seconds)-1),
                             amps_pitch=1., fault_pitch=0, open_pitch=0)
                        for i in range(seconds*10+1)]
                result = r.travel(rows, side)
                self.assertEqual(result["passed"], seconds == 20)
                self.assertAlmostEqual(result["upper_s"], seconds)
                with self.assertRaises(ValueError):
                    r.travel(rows[:-5], side)
                with self.assertRaises(ValueError):
                    r.travel(rows[:60]+rows[63:], side)
                rows[60]["trim_pitch"] = -side
                with self.assertRaises(ValueError):
                    r.travel(rows, side)

    def test_power_and_time_evidence(self):
        samples = [dict(time=i/10, open_pitch=0, fault_pitch=0, amps_pitch=1., trim_pitch=i/100)
                   for i in range(29)]
        self.assertFalse(r.response(samples, "pitch", 1, False)["errors"])
        self.assertAlmostEqual(r.response(samples, "pitch", 1, False)["extrapolated_s"], 20.)
        self.assertTrue(r.response(samples, "pitch", -1, False)["errors"])
        with self.assertRaises(ValueError):
            r.response(samples[:5]+samples[9:], "pitch", 1, False)
        for row in samples:
            row.update(open_pitch=1, fault_pitch=6, amps_pitch=0.)
        self.assertTrue(r.response(samples, "pitch", 1, True)["errors"])
        for row in samples:
            row.update(trim_pitch=.1)
        self.assertFalse(r.response(samples, "pitch", 1, True)["errors"])
        samples[10].update(amps_pitch=1)
        self.assertTrue(r.response(samples, "pitch", 1, True)["errors"])
