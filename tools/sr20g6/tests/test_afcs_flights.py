"""Initial conditions, launch isolation and image checks for the AFCS flights."""
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_esp as esp
import afcs_level as level


class Entry(unittest.TestCase):
    def test_orientation_and_speed(self):
        self.assertEqual(esp.orientation(0, 0, 0), [1., 0., 0., 0.])
        self.assertLess(esp.distance(esp.orientation(360, 0, 0), [1., 0., 0., 0.]), 1e-8)
        # For pure rotations the vector should use the roll, pitch
        # and heading axes in X-Plane's order, with matching signs.
        for i, pose in enumerate([(0, 0, 60), (0, 60, 0), (60, 0, 0)], 1):
            q = esp.orientation(*pose)
            self.assertAlmostEqual(q[i], .5)
            self.assertAlmostEqual(q[0], math.cos(math.pi/6))
            self.assertAlmostEqual(math.hypot(*q), 1.)
        path = [51., .2, -44.]
        for yaw in range(0, 360, 13):
            for roll, pitch in esp.CASES.values():
                q = esp.orientation(yaw, pitch or 0, roll or 0)
                self.assertAlmostEqual(math.hypot(*q), 1.)
                new = esp.pitch_velocity(path, pitch or 0)
                self.assertAlmostEqual(math.hypot(*new), math.hypot(*path))
                self.assertAlmostEqual(new[0]/new[2], path[0]/path[2])
                self.assertAlmostEqual(math.asin(new[1]/math.hypot(*new))
                                       - math.asin(path[1]/math.hypot(*path)), math.radians(pitch or 0))

    def test_pitch_entry_either_side_of_level_has_no_forced_crossing(self):
        path = [50., .8, -55.]
        for name, threshold, offset in (("rising", 17.5, .95), ("falling", -15.5, -.95),
                                        ("nearup", 17.5, 0.), ("neardown", -15.5, 0.)):
            bank, target = esp.CASES[name]
            self.assertIsNone(bank)
            self.assertAlmostEqual(abs(target), abs(threshold)-.6)
            for pitch in (.6, -1.1):
                step = esp.path_step(name, pitch)
                self.assertAlmostEqual(step, target-pitch+offset)
                new = esp.pitch_velocity(path, step)
                self.assertAlmostEqual(math.hypot(*new), math.hypot(*path))
                self.assertAlmostEqual(new[0]/new[2], path[0]/path[2])
        for name, (bank, target) in esp.CASES.items():
            if name not in esp.ENTRY_ANGLES:
                self.assertEqual(esp.path_step(name, .5), None if target is None else target-.5)

    def test_only_hidden_isolated_flights(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root/"Output/performance-tests/SR20FE_Unit"
            run.mkdir(parents=True)
            args = SimpleNamespace(xplane=root, port=8097, acf="Aircraft/trial/test.acf", out=run/"0003-case")
            sim = dict(executable=str(root/"X-Plane.exe"), arguments=["--no_sound", "--no_joysticks",
                                                                     "--no_save_prefs"])
            spec = dict(mode="Field", visible_simulator=False, api_port=8097,
                        simulator=sim, aircraft=str(root/args.acf))
            path = run/"session.json"
            path.write_text(json.dumps(spec), encoding="utf8")
            esp.hidden(args)
            for edit in [dict(mode="Normal"), dict(api_port=8086), dict(visible_simulator=True),
                         dict(aircraft=str(root/"another.acf")),
                         dict(simulator=dict(sim, arguments=["--no_sound", "--no_save_prefs"]))]:
                path.write_text(json.dumps({**spec, **edit}), encoding="utf8")
                with self.assertRaises(RuntimeError):
                    esp.hidden(args)

    def test_no_write_for_active_servo_or_mismatched_orientation(self):
        state = dict(servos=0, flight_director_mode=0, true_heading=75., pitch=1., bank=0.,
                     local_vx=66., local_vy=0., local_vz=-12.)
        args = SimpleNamespace(acf="test", case="right")
        vals = {esp.t.PAUSED: 1, esp.Q: esp.orientation(75, 1, 0)}
        calls = []
        api = SimpleNamespace(get_scalar=vals.__getitem__, get_raw=vals.__getitem__,
                              set_dataref=lambda name, val: calls.append((name, val)))
        with patch.object(esp, "hidden"), patch.object(esp, "verify_aircraft"):
            for edit in [dict(servos=1), dict(flight_director_mode=1), dict(true_heading=135)]:
                with self.assertRaises(RuntimeError):
                    esp.set_entry(api, args, {}, {**state, **edit})
            vals[esp.t.PAUSED] = 0
            with self.assertRaises(RuntimeError):
                esp.set_entry(api, args, {}, state)
            self.assertFalse(calls)

    def test_a_refused_pose_restores_the_vector(self):
        state = dict(servos=0, flight_director_mode=0, true_heading=40., pitch=.5, bank=0.,
                     local_vx=44., local_vy=-.3, local_vz=-58.)
        args = SimpleNamespace(acf="test", case="up")
        velocity = [state["local_v"+k] for k in "xyz"]
        vals = {esp.t.PAUSED: 1, esp.Q: esp.orientation(40, .5, 0), **dict(zip(esp.VELOCITY, velocity))}
        original = vals.copy()

        def accept(key, value):
            if key != esp.Q:
                vals[key] = value

        api = SimpleNamespace(get_scalar=vals.__getitem__, get_raw=vals.__getitem__, set_dataref=accept)
        with patch.object(esp, "hidden"), patch.object(esp, "verify_aircraft"), self.assertRaises(RuntimeError):
            esp.set_entry(api, args, {}, state)
        self.assertEqual(vals, original)


class LevelSelection(unittest.TestCase):
    def test_vs_transfer_and_native_toggle(self):
        s = dict(servos=1, flight_director_mode=2, ap_disc_cause=0, level=0, entries=1, blocked=0,
                 level_roll=1, level_pitch=0, key_lvl=0., key_hdg=0, heading_mode=0, roll_status=2,
                 roll_ref=0., altitude_dial_ft=5000., vertical_mode=4, vvi_status=2,
                 vvi_dial_fpm=-500., altitude_hold_armed=1, key_vs=1, key_flc=0, key_alt=0, transfers=1)
        s[level.HDG] = 212.
        log = dict(change="vs", turn=212., selection=dict(fpm=-481.), vs_test="early")
        level.check_change(log, "changed", s)
        for key, value in (("transfers", 0), ("transfers", 2), ("vvi_dial_fpm", 0.),
                           ("vvi_dial_fpm", -481.), ("altitude_hold_armed", 0), ("key_vs", 0)):
            with self.assertRaises(RuntimeError):
                level.check_change(log, "changed", {**s, key: value})
        log["vs_test"] = "repeat"
        pit = dict(s, vertical_mode=3, pitch_status=2, vvi_status=0, key_vs=0)
        level.check_change(log, "toggle", pit)
        for bad in (s, dict(pit, transfers=2), dict(pit, key_vs=1), dict(pit, level_roll=0)):
            with self.assertRaises(RuntimeError):
                level.check_change(log, "toggle", bad)
        hdg = dict(s, heading_mode=1, key_hdg=1, level_roll=0, vvi_dial_fpm=0.)
        level.check_change(dict(log, vs_test="heading", change="heading", second=dict(fpm=8.)),
                           "released", hdg)

    def test_independent_axes_and_the_second_selection(self):
        turn = 212.
        for change in ("heading", "alt", "flc", "vs"):
            log = dict(change=change, turn=turn, selection=dict(fpm=12., kias=125.))
            for name in ("changed", "released"):
                heading = change == "heading" or name == "released"
                pitch = change == "heading" and name == "changed"
                vertical = "alt" if change == "heading" else change
                state = dict(servos=1, flight_director_mode=2, ap_disc_cause=0, level=0, entries=1, blocked=0,
                             level_roll=int(not heading), level_pitch=int(pitch), key_lvl=0, key_hdg=int(heading),
                             heading_mode=int(heading), roll_status=2, roll_ref=0., altitude_dial_ft=5000.,
                             vertical_mode=4 if pitch else {"alt": 6, "flc": 5, "vs": 4}[vertical],
                             vvi_status=2, vvi_dial_fpm=0., altitude_hold_armed=int(vertical == "vs"),
                             alt_status=2, altitude_hold_ft=5950., pa_ft=5951., speed_ref=125.)
                state[level.HDG] = turn
                for key in ("alt", "flc", "vs"):
                    state["key_"+key] = int(not pitch and key == vertical)
                level.check_change(log, name, state)
                for key in ("level_roll", "level_pitch", "key_lvl", "key_vs", "servos"):
                    with self.assertRaises(RuntimeError, msg=change+"/"+name+"/"+key):
                        level.check_change(log, name, {**state, key: 1-state[key]})
                if name == "changed":
                    field = {"heading": "vvi_dial_fpm", "alt": "altitude_hold_ft",
                             "flc": "speed_ref", "vs": "vvi_dial_fpm"}[change]
                    with self.assertRaises(RuntimeError):
                        level.check_change(log, name, {**state, field: state[field]+500.})


class Display(unittest.TestCase):
    def test_both_level_glyphs_and_flash(self):
        frame = Image.new("RGB", (1296, 759), (32, 32, 32))
        draw = ImageDraw.Draw(frame)
        for x in (474, 620):
            for j in (x, x+26):
                draw.rectangle((j, 96, j+2, 108), fill="lime")
                draw.rectangle((j, 107, j+10, 108), fill="lime")
            draw.line([(x+13, 96), (x+18, 108), (x+23, 96)], fill="lime", width=3)
        self.assertEqual(level.level_pixels(frame), dict(lateral=True, vertical=True, spill=0, setting=0))
        draw.line((475, 92, 505, 92), fill="yellow")
        self.assertEqual(level.level_pixels(frame)["spill"], 31)
        draw.rectangle((632, 94, 645, 109), fill="black")
        self.assertFalse(level.level_pixels(frame)["vertical"])
        draw.rectangle((685, 96, 731, 107), fill="lime")
        self.assertGreater(level.level_pixels(frame)["setting"], 10)
