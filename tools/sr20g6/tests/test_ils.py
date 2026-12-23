"""The offshore LOC/GS exercise cannot admit another air-start geometry."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_ils as ils
import systems_entry as entry


class LocalizerTests(unittest.TestCase):
    @staticmethod
    def pair():
        return ["4 33.95 -118.40 111 11030 18 25283.5 IZZA KLAX K2 06R ILS-cat-I".split(),
                "6 33.95 -118.43 111 11030 18 300083.5 IZZA KLAX K2 06R GS".split()]

    def test_front_course_and_paired_transmitters(self):
        loc, gs = self.pair()
        self.assertEqual(ils.radio([gs, loc]), dict(ident="IZZA", channel=11030, mag=70., bearing=83.5))
        for subset in ([loc], [gs], [loc, loc], [loc, loc, gs]):
            with self.assertRaises(RuntimeError):
                ils.radio(subset)
        for column, value in ((1, "37."), (2, "-111.5"), (7, "IZZZ"), (4, "10830"),
                              (6, "300223.5"), (8, "KXXX"), (10, "24L")):
            other = gs.copy()
            other[column] = value
            with self.subTest(column=column), self.assertRaises(RuntimeError):
                ils.radio([loc, other])

    def test_equipment_and_coordinates_checked_even_for_a_valid_altitude(self):
        sample = dict(version=139, aircraft_match=1, enabled=1, running=1, avionics=1,
                      autopilot_has_power=1, on_ground=0, replay=0, gpu=0, path_override=0,
                      latitude=entry.ILS[0], longitude=entry.ILS[1],
                      pa_ft=2000., kias=128., bank=0., pitch=0., fpm=0., flaps=0.,
                      **{"override_"+k: 0 for k in ils.a.OVERRIDES})
        args = SimpleNamespace(version=139, ils=True, vor=False)
        entry.guard_entry(sample, args)
        for key, value in (("latitude", entry.SXC[0]), ("longitude", entry.STANDARD[1]), ("pa_ft", 6000.),
                           ("bank", 16.), ("kias", 95.), ("override_joystick", 1),
                           ("autopilot_has_power", 0), ("gpu", 1), ("avionics", 0)):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                entry.guard_entry(dict(sample, **{key: value}), args)
        args.ils = False
        for args.vor in (False, True):
            with self.assertRaises(RuntimeError):
                entry.guard_entry(sample, args)
            entry.guard_entry(dict(sample, pa_ft=6000.), args)

    def test_ils_request_matches_power_table_and_weather(self):
        args = SimpleNamespace(alt=2000, offset=None, lead=55., climbing=False, wb_route=True,
                               map=21.6, rpm=2500, case="cruise", isa=0, ils=True, vor=False)
        request = entry.flight_request(args, entry.t.targets(args))["data"]
        w = request["weather"]["definition"]
        start = request["lle_air_start"]
        self.assertAlmostEqual(start["elevation_in_meters"], 609.6)
        self.assertEqual((start["latitude"], start["longitude"]), entry.ILS)
        self.assertEqual((w["latitude_in_degrees"], w["longitude_in_degrees"]), entry.ILS)



class SlowerGoAround(unittest.TestCase):
    def test_setting_before_capture_and_timed_travel(self):
        self.assertEqual(ils.pace_power(.48, 100.5, 0.), .48)
        self.assertGreater(ils.pace_power(.48, 100., -.5), .48)
        self.assertLess(ils.pace_power(.48, 101., .5), .48)
        self.assertEqual(ils.pace_power(.73, 93., -1.), .74)
        self.assertEqual(ils.pace_power(.23, 114., .2), .22)
        self.assertAlmostEqual(ils.profile_power(.3, 1.), .63)
        self.assertAlmostEqual(ils.profile_power(.3, 3.), .96)

    def test_replay_uses_two_independent_speed_channels(self):
        for profile, ratio in (("clean", 0.), ("half", .5)):
            start = dict(paused=0, time=120., phase="before_go", kias=100., fpm=-510., vy=-2.55,
                         pilot_fpm=-505., flaps=ratio, handle=ratio, mixture=1., warning=0, usp=0,
                         servos=1, flight_director_mode=2, eis_power_pct=22., eis_map_inhg=13.,
                         heading_mode=2, vertical_mode=8, pitch=-2., kg=1200., map_inhg=13., throttle=.4)
            rows = [start]
            for i in range(1, 116):
                dt = i/10
                power = ils.profile_power(.4, dt-.1)
                rows.append(dict(start, time=120.+dt, heading_mode=10, vertical_mode=10,
                                 phase="advance" if i <= 20 else "climb", throttle=power,
                                 vy=2. if i >= 32 else -2.55, pilot_fpm=200. if i >= 46 else -505.))
            log = dict(profile=profile, go_time=120., after=dict(handle=0.), trace=rows)
            result = ils.profile_metrics(log, start)
            self.assertAlmostEqual(result["vy_positive_s"], 3.2)
            self.assertAlmostEqual(result["pilot_fpm_positive_s"], 4.6)
            for index, change in ((14, dict(throttle=.3)), (53, dict(flaps=1.)), (82, dict(servos=0)),
                                  (27, dict(vertical_mode=6)), (99, dict(warning=1))):
                altered = rows.copy()
                altered[index] = dict(altered[index], **change)
                with self.assertRaises(RuntimeError):
                    ils.profile_metrics(dict(log, trace=altered), start)


class Intercept(unittest.TestCase):
    def test_station_identification_can_precede_a_stable_needle(self):
        state = dict(source=0, flag=1, gs_flag=0, hsi_gs_flag=0, heading_mode=1, alt_status=2,
                     nav_status=0, hsi_dots=-2.50, dots=-2.50, hsi_gs=-2.50)
        rows = [dict(state, time=i*.1) for i in range(22)]
        self.assertFalse(ils.intercept_ready(rows[:8]))
        self.assertTrue(ils.intercept_ready(rows))
        self.assertFalse(ils.intercept_ready(rows[:-7]+rows[-1:]))
        for key, bad in (("source", 2), ("hsi_dots", -.18), ("gs_flag", 1), ("hsi_gs_flag", 1),
                         ("heading_mode", 2), ("flag", 0), ("nav_status", 2), ("dots", 1.)):
            self.assertFalse(ils.intercept_ready(rows[:-1]+[{**rows[-1], key: bad}]))
        # Both indications can agree but be in motion or close to the beam.
        for v in (-2.30, -1.10, 2.5):
            self.assertFalse(ils.intercept_ready(rows[:-1]+[dict(rows[-1], dots=v, hsi_dots=v)]))


class Selector:
    def __init__(self):
        self.states = dict.fromkeys(ils.FAULTS.values(), 0)
        self.events = []
        self.fail_once = False

    def get_scalar(self, ref):
        return self.states[ref]

    def set_dataref(self, ref, value):
        self.states[ref] = value
        self.events.append((ref, value))
        if self.fail_once:
            self.fail_once = False
            raise TimeoutError("Lost reply after write")


class InterruptionTests(unittest.TestCase):
    def test_only_selected_failure_changes_and_once(self):
        for choice, ref in ils.FAULTS.items():
            sim, log = Selector(), {}
            ils.interrupt_radio(sim, log, choice)
            self.assertEqual(log["pending"], choice)
            with self.assertRaises(RuntimeError):
                ils.interrupt_radio(sim, log, choice)
            ils.repair_radio(sim, log)
            ils.repair_radio(sim, log)
            self.assertEqual(log, {})
            self.assertEqual(sim.events, [(ref, 6), (ref, 0)])

    def test_never_clear_an_existing_or_changed_selector(self):
        sim, log = Selector(), {}
        ref = ils.FAULTS["locator"]
        sim.states[ref] = 6
        with self.assertRaises(RuntimeError):
            ils.interrupt_radio(sim, log, "slope")
        ils.repair_radio(sim, log)
        self.assertEqual(sim.events, [])
        sim.states[ref] = 0
        ils.interrupt_radio(sim, log, "locator")
        sim.states[ref] = 3
        with self.assertRaises(RuntimeError):
            ils.repair_radio(sim, log)
        self.assertEqual(sim.states[ref], 3)
        self.assertEqual(sim.events, [(ref, 6)])

    def test_timeout_still_owns_the_failure(self):
        sim, log = Selector(), {}
        sim.fail_once = True
        with self.assertRaises(TimeoutError):
            ils.interrupt_radio(sim, log, "receiver")
        ils.repair_radio(sim, log)
        self.assertEqual(set(sim.states.values()), {0})
        self.assertNotIn("pending", log)

    def test_mode_transfer_omits_neither_axis(self):
        row = dict(source=0, heading_mode=2, vertical_mode=6, nav_status=2, alt_status=2,
                   glideslope_status=1)
        ils.state("localizer", row)
        with self.assertRaises(RuntimeError):
            ils.state("localizer", dict(row, glideslope_status=0))
        joined = dict(row, vertical_mode=8, glideslope_status=2, alt_status=0)
        ils.state("glideslope", joined)
        with self.assertRaises(RuntimeError):
            ils.state("glideslope", dict(joined, nav_status=1))
        with self.assertRaises(RuntimeError):
            ils.state("glideslope", dict(joined, source=2))

    def test_white_and_green_transition_on_both_axes(self):
        green, white, empty = (150, 0, 0), (0, 122, 0), (0, 0, 0)
        armed = dict(side=green, vert=green, setting=(400, 0, 0), arm=white, loc=white)
        ils.check_display("armed", armed)
        ils.check_display("localizer", dict(armed, loc=empty))
        ils.check_display("glideslope", dict(armed, setting=empty, loc=empty, arm=empty))
        for damaged in (dict(armed, side=empty), dict(armed, vert=white), dict(armed, arm=empty)):
            with self.assertRaises(RuntimeError):
                ils.check_display("armed", damaged)
        with self.assertRaises(RuntimeError):
            ils.check_display("localizer", armed)


class AutopilotAfterLoss(unittest.TestCase):
    def test_fields_are_specific_to_the_trial(self):
        path = "Aircraft/SR20 G6 Field Trials/{}/SR20_G6.acf"
        for tag in ("r139z", "u139a", "u139b", "u139c", "u139f"):
            refs = ils.measurements(path.format(tag))
            self.assertEqual("ils_tracking" in refs, tag >= "u139c")
            self.assertEqual("eis_power_estimated" in refs, tag >= "u139b")
            self.assertIn("shaft_pct", refs)
            self.assertIn("eis_power_pct", refs)
        self.assertNotIn("ils_tracking", ils.REFS)

    def test_isolated_glideslope_requires_a_valid_localizer_and_one_confirmation(self):
        prior = dict(time=8., ils_tracking=1, nav_status=2, glideslope_status=2,
                     ils_loc_retained=1, ils_arms=2, ils_blocked=1)
        settled = dict(prior, source=0, heading_mode=2, vertical_mode=3, altitude_dial_ft=ils.GO_ALT,
                       glideslope_status=0, approach_status=0, bank=-.3, hsi_dots=-.1, flag=1, hsi_flag=1,
                       ils_tracking=0, pitch_status=2, ils_loc_retained=2, altitude_hold_armed=1, alt_status=1,
                       key_apr=0, key_nav=1)
        log = dict(interrupt="slope", before_loss=prior, loss_time=8., station=dict(ident="ICDE"),
                   trace=[prior, dict(settled, time=8.22, heading_mode=0, nav_status=0),
                          dict(settled, time=8.44)],
                   captures={name: dict(ident="ICDE") for name in ils.LOSS+("signal",)})
        metrics = {}
        ils.signal_modes(log, [settled], metrics)
        self.assertAlmostEqual(metrics["loc_confirmed_by_s"], .44)
        for key, value in (("ils_loc_retained", 1), ("ils_loc_retained", 3), ("hsi_flag", 0),
                           ("pitch_status", 0), ("key_nav", 0), ("alt_status", 0), ("approach_status", 1)):
            with self.assertRaises(RuntimeError, msg=key):
                ils.signal_modes(log, [dict(settled, **{key: value})], {})
        log["trace"][-1]["time"] = 10.
        with self.assertRaises(RuntimeError):
            ils.signal_modes(log, [settled], {})

    def test_either_axis_may_stop_flashing_before_the_other(self):
        yellow, white, green = (0, 0, 470), (0, 181, 0), (205, 0, 0)
        marks = dict(side=yellow, vert=green, arm=white, setting=green)
        row = dict(ils_tracking=0, ils_loc_flash_s=6., ils_gs_flash_s=0., time=8.14)
        log = dict(interrupt="receiver", loss_time=4., transfer=5.,
                   captures={"tracking": {"before": row}})
        ils.loss_marks(log, "tracking", marks)
        for bad in (dict(side=green), dict(vert=yellow), dict(arm=green)):
            with self.assertRaises(RuntimeError):
                ils.loss_marks(log, "tracking", dict(marks, **bad))
        del log["transfer"]
        with self.assertRaises(RuntimeError):
            ils.loss_marks(log, "tracking", marks)
        row.update(ils_gs_flash_s=6.)
        ils.loss_marks(log, "tracking", dict(marks, vert=yellow))


class LateralOnlyTests(unittest.TestCase):
    def path(self):
        baseline = dict(flag=1, gs_flag=0, hsi_gs_flag=0, hsi_dots=-.1, gs=-2.5, hsi_gs=-2.5,
                        source=0, alt_status=2, heading_mode=2, nav_status=2, vertical_mode=6,
                        glideslope_status=0, pa_ft=2001., fpm=-3., key_nav=1, key_apr=0)
        rows = [dict(baseline, nav_status=1 if i == 0 else 2, time=10.*i,
                     gs=x, hsi_gs=x) for i, x in enumerate((-2.5, -2.1, -1.6, -.04, .85))]
        captures = {label: dict(before=rows[n]) for n, label in ((0, "lateral"), (2, "beam"), (4, "through"))}
        return dict(captures=captures, nav_only=True, trace=rows), rows[1]

    def test_nav_only_keeps_alt_on_both_sides_of_a_live_signal(self):
        log, start = self.path()
        self.assertEqual(ils.nav_path(log, start)["level_s"], 30.)
        ils.state("beam", start)
        for key in ("gs_flag", "hsi_gs_flag", "flag", "hsi_gs", "gs", "source", "vertical_mode",
                    "alt_status", "glideslope_status", "nav_status", "pa_ft"):
            case, loc = self.path()
            case["trace"][3][key] = int(not case["trace"][3][key]) if key not in ("gs", "hsi_gs") else -2.
            with self.assertRaises(RuntimeError, msg=key):
                ils.nav_path(case, loc)
        for key in ("key_nav", "key_apr"):
            with self.assertRaises(RuntimeError):
                ils.state("beam", {**start, key: 1-start[key]})

    def test_no_gs_legend_on_nav_only(self):
        green, white, empty = (162, 0, 0), (0, 109, 0), (0, 0, 0)
        cells = dict(side=green, vert=green, setting=(400, 0, 0), arm=empty, loc=white)
        ils.check_display("lateral", cells)
        ils.check_display("beam", dict(cells, loc=empty))
        for stage in ("lateral", "inbound", "beam", "through"):
            with self.assertRaises(RuntimeError):
                ils.check_display(stage, dict(cells, arm=white, loc=white if stage == "lateral" else empty))

    def test_order_of_nav_then_apr_is_part_of_the_exercise(self):
        nav = ils.nav.NAV
        commands = [nav, ils.APR, ils.toga.TOGA]
        ils.check_keys(dict(nav_apr=True, commands=commands))
        ils.check_keys(dict(nav_only=True, commands=[nav]))
        self.assertEqual(ils.phases(dict(nav_apr=True)), ("tuned", "lateral", "beam", "inbound",
                         "localizer", "glideslope", "descent", "goaround", "climb"))
        for bad in (commands[1:], commands[:2], commands[::-1], commands+[nav]):
            with self.assertRaises(RuntimeError):
                ils.check_keys(dict(nav_apr=True, commands=bad))


if __name__ == "__main__":
    unittest.main()
