"""Input isolation for the hidden annunciator, VOR and power-change trials."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_usp as usp
import afcs_vor as vor
import annunciators as ann
import systems_entry as entry


class EntryTests(unittest.TestCase):
    def test_high_entry_keeps_the_published_setting_and_never_changes_other_setups(self):
        args = SimpleNamespace(alt=6000, map=22.3, rpm=2500, case="cruise", isa=0, offset=None,
                               lead=55., climbing=False, wb_route=True, vor=False, ils=False)
        ordinary = entry.setup_target(args)
        self.assertEqual(ordinary["pa_ft"], 6000)
        args.headroom = True
        for other in ("ils", "vor"):
            with self.assertRaises(RuntimeError):
                entry.setup_target(SimpleNamespace(**{**vars(args), other: True}))
        high = entry.setup_target(args)
        self.assertEqual(high["map_inhg"], ordinary["map_inhg"])
        self.assertEqual((high["power_setting_from_ft"], high["pa_ft"]), (6000, 6200))
        self.assertTrue(high["systems_only"])
        start = entry.flight_request(args, high)["data"]["lle_air_start"]
        self.assertAlmostEqual(start["elevation_in_meters"], 6200*.3048)

    def test_local_station_changes_only_start_and_weather_coordinates(self):
        args = SimpleNamespace(alt=6000, offset=None, lead=55., climbing=False,
                               wb_route=True, vor=False)
        target = dict(ktas=140)
        original = entry.t.request(args, target)
        self.assertEqual(entry.flight_request(args, target), original)
        args.vor = True
        local = entry.flight_request(args, target)
        start = local["data"]["lle_air_start"]
        weather = local["data"]["weather"]["definition"]
        self.assertEqual((start["latitude"], start["longitude"]), vor.Vor.entry_site)
        self.assertEqual((weather["latitude_in_degrees"], weather["longitude_in_degrees"]), entry.SXC)
        self.assertNotEqual(entry.STANDARD, entry.SXC)
        lat, lon = entry.STANDARD
        start.update(latitude=lat, longitude=lon)
        weather.update(latitude_in_degrees=lat, longitude_in_degrees=lon)
        self.assertEqual(local, original)

    def test_step_and_ramp_are_explicit(self):
        self.assertEqual(usp.recovery_power(0., 0), .96)
        for period in (2., 4.):
            self.assertEqual([usp.recovery_power(period*r, period)
                              for r in (-1, 0, .25, .5, 1, 2)], [0, 0, .24, .48, .96, .96])


class AnnunciatorTests(unittest.TestCase):
    def setUp(self):
        self.log = dict(observations=[], captures={})
        for name, count in (("before", 0), ("test", 1), ("cancel", 3), ("left", 4), ("returned", 4)):
            on = name == "test"
            row = dict(label=name, ann_test_chimes=count, page2="AUX - SYSTEM SETUP" if name == "left" else ann.STATUS,
                       ann_test=int(on), ap=0, flight_director_mode=0, gcu=2, afcs_pft_state=4, cas_chimes=7,
                       cas_practice=0, ann_test_played=0, brightness=.65, keypads_powered=1, cas_warnings=0)
            row.update({"lamp_"+k: .65 if on or k == "gcu_com" else 0. for k in ann.LAMPS})
            row.update({k: 0 for k in ann.RADIOS})
            shot = self.log["captures"][name] = dict(before=row, after=row.copy())
            self.log["observations"].extend(shot.values())
        self.log["after"] = dict(row, page2=ann.MAP)

    def check(self):
        def marks(label):
            return dict(key=850 if label == "test" else 95, label=60, overlap=0,
                        aircraft=120, software=65, units=80)
        with patch.object(ann, "frame_at", side_effect=lambda folder, log, key: key), \
                patch.object(ann, "pixels", side_effect=marks):
            return ann.assess(self.log, None)

    def test_each_controller_lamp_has_an_independent_readback(self):
        names = [ann.REFS["lamp_"+k] for k in ann.LAMPS]
        self.assertEqual(len(set(names)), 14)
        self.assertEqual(self.check()["requests"], 4)
        frame = self.log["captures"]["test"]["after"]
        for lamp in ann.LAMPS:
            key = "lamp_"+lamp
            original = frame[key]
            frame[key] = 0.
            with self.subTest(lamp=lamp), self.assertRaisesRegex(RuntimeError, "brightness"):
                self.check()
            frame[key] = original

    def test_changed_mode_or_radio_is_detected_even_if_restored(self):
        self.assertEqual(len(set(ann.RADIOS.values())), 10)
        frame = self.log["captures"]["cancel"]["before"]
        for k in ("ap", "gcu", "flight_director_mode", "cas_chimes", *ann.RADIOS):
            frame[k] += 1
            with self.subTest(readback=k), self.assertRaisesRegex(RuntimeError, "changed"):
                self.check()
            frame[k] -= 1


class RecoveryReportTests(unittest.TestCase):
    def test_only_contiguous_samples_at_the_crossing_count_as_fixed_trim(self):
        from afcs_recovery import trim_interval
        trace = [dict(time=t, trim=.4, kias=93.-t, running_s=100+t, wall_elapsed_s=t*2., servo_pitch=t/50.,
                      trim_ann_down=int(t == 4.25))
                 for t in (1., 1.25, 3., 3.25, 3.5, 3.75, 4., 4., 4.25, 4.5, 4.75, 6., 6.25)]
        trace[-3]["trim"] = .401
        data = trim_interval(trace, 4., 5.)
        self.assertEqual((data["still_start_s"], data["still_end_s"], data["still_s"]), (-2., -.5, 1.5))
        self.assertEqual((data["servo_min"], data["servo_max"], data["wall_s"]), (.06, .09, 3.))
        self.assertEqual(data["sim_running_s"], 1.5)
        for item in trace:
            del item["wall_elapsed_s"]
        self.assertNotIn("wall_s", trim_interval(trace, 4., 5.))
        self.assertEqual(data["any_trim_ann_down"], 1)
        self.assertNotIn("any_trim_ann_up", data)
        self.assertEqual(trim_interval(trace, 4.75, 5.), {})
        self.assertEqual(trim_interval(trace, 2., 5.), {})
        self.assertEqual(trim_interval([], 2., 5.), {})

    def test_trim_timing_and_late_rebound_survive_rejection(self):
        import afcs_recovery as report

        def row(sec, rate, trim, protection):
            return dict(phase="recovery", time=11.+sec, fpm=rate, kias=80.+sec, vvi_dial_fpm=-200.,
                        trim=trim, usp=protection)

        log = dict(mode="vs", event=dict(time=10.), power_time=11., status="observed",
                   trace=[row(-1, -800, .5, 2), row(0, -900, .5, 2), row(3, -350, .5, 4),
                          row(7, -120, .499, 0), row(9, -40, .48, 0),
                          row(14, 275, .05, 0), row(22, -210, .05, 0)])
        data = report.metrics(log)
        self.assertEqual((data["trim_lower_s"], data["back_s"], data["peak_s"], data["end_s"]),
                         (9., 7., 14., 22.))
        self.assertEqual((data["peak_error_fpm"], data["end_error_fpm"]), (475., -10.))
        self.assertEqual((data["wait_s"], data["observed_wait_s"], data["min_all_kt"]), (7, 1., 79.))
        path = Path("session/flight/usp.json")
        with patch.object(Path, "read_text", return_value=report.json.dumps(log)), \
                patch.object(usp, "assess", side_effect=RuntimeError("Peak too high")):
            result = report.evaluate(path, follow=True)
            self.assertIn("No extended", result["result"])
            self.assertIn("Peak too high", result["result"])
            self.assertEqual(result["peak_error_fpm"], 475.)
        log["trace"][4]["time"] = 8.
        with self.assertRaisesRegex(ValueError, "unordered"):
            report.metrics(log)


class RecoveryTests(unittest.TestCase):
    def test_only_descending_extended_vs_can_use_the_four_second_wait(self):
        usp.confirm_wait("alt", 0, False, 7, 7.15)
        usp.confirm_wait("vs", -200, True, 4, 4.21)
        for bad in (("alt", -200, True, 4, 4.), ("vs", 200, True, 4, 4.),
                    ("vs", -100, False, 4, 4.), ("vs", -200, True, 7, 4.),
                    ("vs", -300, True, 4, 4.5), ("vs", -200, True, 5, 5.)):
            with self.assertRaises(RuntimeError):
                usp.confirm_wait(*bad)

    def test_flight_floor_follows_only_the_extra_selected_descent(self):
        log = dict(mode="vs", rate=-300, follow=True, power_time=23., first_settled=31.)
        s = dict(vertical_mode=4, usp=0, vvi_dial_fpm=-300., time=41.)
        self.assertEqual(usp.altitude_floor(log, s), 5320.)
        self.assertEqual(usp.altitude_floor(log, dict(s, time=66.)), 5250.)
        for change in (dict(follow=False), dict(rate=0), dict(mode="alt"), dict(first_settled=24.)):
            self.assertEqual(usp.altitude_floor(dict(log, **change), s), 5370.)
        for change in (dict(vertical_mode=6), dict(usp=4), dict(vvi_dial_fpm=-200.), dict(time=27.)):
            self.assertEqual(usp.altitude_floor(log, dict(s, **change)), 5370.)

    def test_native_bus_arrays_are_not_reduced_to_bus_one(self):
        import afcs_card as card
        monitor = usp.MONITOR
        values = {k: 1. for k in monitor.values()}
        for k in ("native_bus_volts", "native_bus_load"):
            values[monitor[k]] = [28., 26., 24., 0., 0., 0.]
        log = dict(refs=monitor, trace=[])
        api = SimpleNamespace(get_batch=lambda refs: values)
        with patch.object(card.wb, "nav_id", return_value=""):
            row = card.sample(api, log, "power")
        self.assertEqual(row["native_bus_volts"][2], 24.)
        self.assertEqual(row["native_bus_load"][1], 26.)
        self.assertEqual(row["frame_s"], 1.)

    def test_both_intervals_and_the_second_settling_check_are_required(self):
        log = dict(power_time=50., first_settled=64., steady_s=2.)
        rows = [dict(time=51., usp=4), dict(time=62., usp=0), dict(time=69., usp=0)]
        usp.check_follow(log, rows, 70.)
        for bad, samples, end in [
                (dict(log, power_time=50.1), rows, 70.),
                (log, [dict(time=62.1, usp=0)], 70.),
                (log, rows+[dict(time=69.9, usp=4)], 70.),
                (log, rows[:1], 70.),
                (dict(log, steady_s=1.99), rows, 70.)]:
            with self.assertRaises(RuntimeError):
                usp.check_follow(bad, samples, end)

    def test_arrow_orientation_and_frame_consistency(self):
        from PIL import Image, ImageDraw

        for sign in (-1, 1):
            shot = dict(mistrim=sign, trim_required=sign, servos=1, flight_director_mode=2,
                        afcs_faults=0, paused=1)
            before, after = shot.copy(), shot.copy()
            log = dict(captures=dict(onset=dict(before=before, after=after)))
            image = Image.new("RGB", (1296, 759))
            pen = ImageDraw.Draw(image)
            pen.rectangle((318, 118, 377, 132), fill="yellow")
            y = 125-5*sign
            pen.line([(329, y), (329, y+10*sign)], fill="black", width=2)
            pen.line([(325, y+4*sign), (329, y), (333, y+4*sign)], fill="black", width=2)
            for x in (342, 352, 362):
                pen.line([(x, 121), (x, 130)], fill="black", width=2)
            with patch.object(usp, "frame_at", return_value=image):
                self.assertEqual(usp.check_mistrim(log, None, True)["onset"]["direction"], sign)
                after["mistrim"] = -sign
                with self.assertRaisesRegex(RuntimeError, "inconsistent"):
                    usp.check_mistrim(log, None)
                before["mistrim"] = before["trim_required"] = after["trim_required"] = -sign
                with self.assertRaisesRegex(RuntimeError, "direction"):
                    usp.check_mistrim(log, None)
                for state in (before, after):
                    state.update(mistrim=0, trim_required=0)
                with self.assertRaisesRegex(RuntimeError, "unexpected ELE"):
                    usp.check_mistrim(log, None)
                image.paste("black", (318, 118, 378, 133))
                usp.check_mistrim(log, None)
                with self.assertRaisesRegex(RuntimeError, "No sustained"):
                    usp.check_mistrim(log, None, True)


if __name__ == "__main__":
    unittest.main()
