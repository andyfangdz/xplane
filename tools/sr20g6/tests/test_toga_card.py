"""Replay the native TO/GA mode test without using the simulator."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import toga_card as t


def example(mode="manual"):
    ground = mode == "ground"
    acf = "Aircraft/SR20 G6 Field Trials/r138t/SR20_G6.acf"
    initial = {k: 0. for k in t.REFS}
    initial.update(view=1026, version=138., enabled=1, running=1, active=1, aircraft_match=1, avionics=1,
                   autopilot_has_power=1, on_ground=ground, brake=ground, paused=not ground, servos=not ground,
                   flight_director_mode=0 if ground else 2, kias=0. if ground else 125.,
                   pa_ft=160. if ground else 6000., latitude=32., longitude=-121.,
                   heading_mode=1, heading_status=2, vertical_mode=6, alt_status=2, target=7.)
    initial["height"] = initial["altitude_dial_ft"] = initial["pa_ft"]
    selected = 3000 if ground else 7000
    before = dict(initial, altitude_dial_ft=selected, paused=0, servos=mode == "engaged")
    held = dict(before, heading_mode=10, vertical_mode=10, lateral=2, vertical=2,
                altitude_hold_armed=1, flight_director_mode=1, servos=0, flight_director_pitch_deg=7.)
    adjusted = dict(held, vertical_mode=3, vertical=0, pitch_status=2)
    phases = {}
    for n, (k, r) in enumerate(zip(t.PERIODS, (before, held, adjusted))):
        phases[k] = [dict(r, phase=k, time=n*10+i/10) for i in range(round(t.PERIODS[k]*10)+2)]
    preparatory = [] if mode == "engaged" else [t.OFF if ground else t.a.YOKE_DISCONNECT]
    log = dict(mode=mode, acf=acf, version=138, status="observations_only", cleanup_errors=[], refs=t.REFS,
               sources=t.hashes(), nudge="down", selected_ft=selected, initial=initial, capture=False,
               commands=preparatory+[t.TOGA, t.NUDGE["down"], t.OFF], trace=sum(phases.values(), []),
               trace_selected=deepcopy(phases["selected"][-1]),
               after=dict(initial, paused=True, flight_director_mode=0, servos=0))
    if ground:
        log["request"] = t.e.scene(acf, True)
    return log


class TestToga(unittest.TestCase):
    def test_good_profiles(self):
        for mode in t.CASES:
            self.assertTrue(all(t.score(example(mode), None)["checks"].values()))

    def test_setting_and_actual_director_are_separate(self):
        original = example()
        for key, flag, v in (("target", "pitch_setting", 10.),
                             ("flight_director_pitch_deg", "pitch_bar", 4.5),
                             ("flight_director_roll_deg", "wings_level", 2.),
                             ("altitude_hold_armed", "altitude_armed", 0),
                             ("vertical", "vertical", 0)):
            changed = deepcopy(original)
            for r in [*changed["trace"], changed["trace_selected"]]:
                if r["phase"] == "selected":
                    r[key] = v
            result = t.score(changed, None)["checks"]
            self.assertEqual([k for k, v in result.items() if not v], [flag])

    def test_refuse_other_aircraft_and_unsafe_setup(self):
        self.assertFalse(t.valid(t.t.PATH))
        self.assertFalse(t.valid("Aircraft/SR20 G6 Field Trials/q138t/SR20_G6.acf"))
        for key, value in (("latitude", 40.), ("servos", 0), ("heading_mode", 10), ("external", 1),
                           ("version", 137), ("override_autopilot", 1), ("pitch", float("nan"))):
            log = example()
            log["initial"][key] = value
            with self.assertRaises(ValueError):
                t.score(log, None)
        for key in ("brake", "gs"):
            log = example("ground")
            log["trace"][0][key] = 0.5
            with self.assertRaises(ValueError):
                t.score(log, None)

    def test_bad_cleanup_or_trace_invalidates_observation(self):
        for key, v in (("servos", 1), ("paused", 0), ("altitude_dial_ft", 7000.)):
            log = example()
            log["after"][key] = v
            with self.assertRaises(ValueError):
                t.score(log, None)
        log = example()
        del log["trace"][12:17]
        with self.assertRaises(ValueError):
            t.score(log, None)
        log = example()
        log["commands"][1] = t.OFF
        with self.assertRaises(ValueError):
            t.score(log, None)

    def test_do_not_assert_arming_below_reference_threshold(self):
        log = example()
        log["selected_ft"] = 6200
        for r in [*log["trace"], log["trace_selected"]]:
            r["altitude_dial_ft"] = 6200
        self.assertNotIn("altitude_armed", t.score(log, None)["checks"])


if __name__ == "__main__":
    unittest.main()
