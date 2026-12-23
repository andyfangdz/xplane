"""Evidence grouping for the KCDW runway regression. Event scoring has separate tests."""
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runway_gate as gate


class DiagnosticRollout(unittest.TestCase):
    def test_distances_and_contact_are_independent(self):
        errors = dict(roll_ft=10., total_ft=-10.)
        card = dict(pilot_variant=True, distance_eligible=False, brake_profile="gradual",
                    landing_sha256=gate.distance.DRIVERS["landing"][1],
                    comparison=dict(error_pct=errors, limit_pct=gate.landing.LIMITS),
                    recorder=dict(brake_skid=0.))
        with patch.object(gate, "check_capture", return_value=[]), patch(
                "rollout_response.review", side_effect=lambda *_: dict(roll_error_pct=9., failures=["Bounce"])):
            first = gate.diagnostic_rollout("hold", card, None)
            self.assertEqual(first["failures"], ["Bounce"])
            self.assertFalse(first["distance_eligible"])
            self.assertEqual(len(first["distances"]["previous_misses"]), 3)
            errors.update(roll_ft=-10.01, total_ft=10.01)
            card["recorder"]["brake_skid"] = .2
            second = gate.diagnostic_rollout("hold", card, None)
            self.assertEqual(second["failures"], ["Bounce", "braking skid", "roll_ft", "total_ft"])
            with self.assertRaises(ValueError):
                gate.diagnostic_rollout("hold", dict(card, distance_eligible=True), None)


def matrix():
    for oat, (kind, value) in product((14.66, 30., 5., 22.),
                                     (("takeoff", 3150), ("takeoff", 2600), ("landing", 50), ("landing", 100))):
        target = dict(oat_c=oat, pa_ft=171.)
        errors = dict(roll_ft=1., total_ft=-2.)
        card = dict(acf="test.acf", version=131, pilot_profile="revised", script_sha256=kind,
                    status="within_tolerance_pending_log_review", restore_errors=[])
        point = gate.landing.RW.point(gate.landing.START)
        card.update(request=dict(data=dict(
            aircraft=dict(path="test.acf"), runway_start=dict(airport_id="KCDW", runway="22"),
            lle_air_start=dict(latitude=point[0], longitude=point[1]))),
            after={gate.takeoff.c.LOCK: 0, gate.takeoff.t.PAUSED: 1, gate.landing.TOES: 0},
            pump_before=0, pump_after=0, settling=[target],
            trace=[dict(active=1, version=131, lock=1, path_override=0, servos=0, paused=0, running=1,
                        match=1, aircraft_match=1, prop_override=1, throttle_override=1, toes=1, wind_mps=0,
                        kg=(value if kind == "takeoff" else 3150) * gate.takeoff.t.KG)])
        if kind == "takeoff":
            card.update(weight_lb=value, pilot=gate.takeoff.pilot_settings(value, "revised"),
                        target=target, error_pct=errors, rejections=[])
        else:
            card.update(technique="maximum", brake_limit=1., flaps_pct=value, measurement_rejections=[],
                        roundout_ft=gate.landing.roundout_height("revised", value),
                        touchdown=dict(time=30., along=0.), braking=dict(time_to_95pct_s=1.2),
                        comparison=dict(expected=dict(target, roll_ft=900.), error_pct=errors,
                                        observed=dict(roll_ft=909.), contact_resolution_ft=4.))
        yield f"{kind}-{value}-{oat}", kind, card


class RunwayTest(unittest.TestCase):
    def setUp(self):
        for driver in (gate.takeoff, gate.landing):
            stub = patch.object(driver, "score")
            stub.start()
            self.addCleanup(stub.stop)
        self.cards = list(matrix())

    def test_flight_loop_peak_is_an_independent_gate(self):
        name, kind, card = self.cards[-1]
        base = card["trace"][0]
        card["trace"] = [dict(base, time=t, gear=[0, loaded, loaded], g=1.49)
                         for t, loaded in ((29.95, 0), (30., 1), (30.07, 1))]
        card["_impact"] = dict(peak_g=1.0)
        with TemporaryDirectory() as root:
            folder = Path(root)
            (folder/name).mkdir()
            (folder/name/"landing.json").write_text(json.dumps(card))
            self.assertNotIn("_impact", next(gate.load_session(folder))[2])
            with self.assertRaises(ValueError):
                list(gate.load_session(folder, require_impacts=True))
            log = folder/"Log.txt"
            entry = ("I/FLT: Init dat_p0 type:'lle_air_start'\n"
                     "[SR20 impact] t=29.99 vy=-1 peak_g=2.2 offset=0.03 "
                     "peak_gear_N=15000 frames=101 max_gap=0.01\n")
            log.write_text(entry)
            row = gate.evaluate(gate.load_session(folder, require_impacts=True))["runs"][0]
            self.assertFalse(row["failures"])
            self.assertEqual(row["impact"]["peak_g"], 2.2)
            log.write_text(entry.replace("2.2 ", "2.2001 "))
            report = gate.evaluate(self.cards[:-1]+list(gate.load_session(folder)))
            self.assertEqual(report["runs"][-1]["failures"], ["flight-loop touchdown load"])
            self.assertFalse(gate.passed(report))
            for invalid in (entry*2, "Loaded: observer (sr20g6.test.touchdown)"):
                log.write_text(invalid)
                with self.assertRaises(ValueError):
                    list(gate.load_session(folder))

    def test_complete_and_missing(self):
        self.assertTrue(gate.evaluate(self.cards)["extended"]["passed"])
        for key in ("set", "pilot_variant", "perturbations"):
            sample = list(matrix())
            sample[-1][2][key] = True
            r = gate.evaluate(sample)
            self.assertTrue(r["original_conditions"]["passed"])
            self.assertEqual(r["extended"]["missing"], [("landing-100", "22")])
            self.assertEqual(len(r["diagnostics"]), 1)

    def test_mixed_limit_replay_preserves_history(self):
        ok = "within_tolerance_pending_log_review"
        for i, (_, kind, card) in enumerate(self.cards):
            old = i < 4
            card["script_sha256"] = gate.distance.DRIVERS[kind][int(not old)]
            limits = gate.distance.PREVIOUS if old else gate.distance.LIMITS
            if kind == "takeoff":
                card["limits_pct"] = limits
                errors = card["error_pct"]
            else:
                card["comparison"]["limit_pct"] = limits
                errors = card["comparison"]["error_pct"]
            errors.update(roll_ft=-6., total_ft=8.)
            card["status"] = "out_of_tolerance" if old else ok
        for driver in (gate.takeoff, gate.landing):
            driver.score.side_effect = lambda replay: replay.update(status=ok)
        report = gate.evaluate(self.cards)
        self.assertTrue(gate.passed(report))
        self.assertEqual(report["distance_limits_pct"], dict(roll_ft=10., total_ft=10.))
        for i, row in enumerate(report["runs"]):
            distance = row["distances"]
            saved = "out_of_tolerance" if i < 4 else ok
            self.assertEqual(distance["saved_status"], saved)
            self.assertEqual(self.cards[i][2]["status"], saved)
            self.assertEqual(distance["rescored_status"], ok)
            self.assertEqual(distance["previous_misses"], ["roll_ft", "total_ft"])
            self.assertEqual(distance["current_misses"], [])
        self.cards[0][2]["status"] = ok
        with self.assertRaisesRegex(ValueError, "saved result"):
            gate.evaluate(self.cards)

    def test_keep_every_miss(self):
        repeat = dict(self.cards[0][2], status="rejected", rejections=["wheel recontact"])
        self.cards.append(("again", "takeoff", repeat))
        self.cards[-2][2]["comparison"]["error_pct"]["roll_ft"] = -10.01
        self.cards[-2][2]["status"] = "out_of_tolerance"
        r = gate.evaluate(self.cards)
        self.assertEqual(r["original_conditions"]["failed"], ["again"])
        self.assertEqual(r["extended"]["failed"], ["landing-100-22.0", "again"])

    def test_invalid_capture(self):
        for change in (dict(active=0), dict(version=129), dict(lock=0), dict(path_override=1),
                       dict(match=0), dict(wind_mps=1), dict(toes=0)):
            cards = list(matrix())
            cards[-1][2]["trace"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                gate.evaluate(cards)
        self.cards[0][2]["request"]["data"]["runway_start"]["runway"] = "04"
        with self.assertRaises(ValueError):
            gate.evaluate(self.cards)

    def test_independent_runway_never_substitutes_for_primary(self):
        extra = []
        for name, kind, card in matrix():
            if kind == "takeoff" and card["target"]["oat_c"] in (14.66, 30.):
                card.update(field="KMMU", request=gate.takeoff.request("test.acf", field="KMMU"))
                extra.append(("other-"+name, kind, card))
        report = gate.evaluate(self.cards[1:]+extra)
        self.assertEqual(report["extended"]["missing"], [("takeoff-3150", "ISA")])
        self.assertTrue(report["independent"]["passed"])
        extra[0][2].update(status="rejected", rejections=["wheel recontact"])
        report = gate.evaluate(self.cards+extra)
        self.assertTrue(report["extended"]["passed"])
        self.assertFalse(report["independent"]["passed"])

    def test_westchester_never_fills_another_field(self):
        extra = []
        for name, kind, card in matrix():
            if kind == "takeoff":
                card.update(field="KHPN", request=gate.takeoff.request("test.acf", field="KHPN"))
                card["settling"][0]["pa_ft"] = 437.
                self.assertEqual(card["request"]["data"]["runway_start"]["runway"], "16")
                extra.append(("fourth-"+name, kind, card))
        report = gate.evaluate(self.cards+extra)
        self.assertTrue(report["westchester"]["passed"])
        self.assertFalse(report["independent"]["passed"])
        self.assertFalse(report["holdout"]["passed"])
        self.assertFalse(gate.evaluate(self.cards+extra[:2])["westchester"]["passed"])
        for _, _, card in extra:
            card.update(field="KEWR", request=gate.takeoff.request("test.acf", field="KEWR"))
            card["settling"][0]["pa_ft"] = 17.
            self.assertEqual(card["request"]["data"]["runway_start"]["runway"], "11")
        report = gate.evaluate(self.cards+extra)
        self.assertTrue(report["newark"]["passed"])
        self.assertFalse(report["westchester"]["passed"])

    def test_salt_lake_uses_elevation_and_local_isa(self):
        extra = []
        for name, kind, card in matrix():
            if kind != "takeoff" or card["settling"][0]["oat_c"] not in (14.66, 30.):
                continue
            oat = 30. if card["settling"][0]["oat_c"] == 30. else 15.-4227*.00198
            card.update(field="KSLC", request=gate.takeoff.request("test.acf", oat=oat, field="KSLC"))
            card["settling"][0].update(pa_ft=4227., oat_c=oat)
            self.assertEqual(card["request"]["data"]["runway_start"]["runway"], "16L")
            extra.append(("elevated-"+name, kind, card))
        self.assertFalse(gate.passed(gate.evaluate(self.cards), {"elevated"}))
        self.assertFalse(gate.passed(gate.evaluate(self.cards + extra[:3])))
        self.assertTrue(gate.passed(gate.evaluate(self.cards + extra)))
        extra[0][2]["settling"][0]["pa_ft"] = 177.
        with self.assertRaisesRegex(ValueError, "pressure altitude"):
            gate.evaluate(self.cards + extra)

    def test_holdout_is_separate_and_keeps_extra_failures(self):
        extra = []
        for name, kind, card in matrix():
            if kind == "takeoff":
                card.update(field="KTEB", request=gate.takeoff.request("test.acf", field="KTEB"))
                card["settling"][0]["pa_ft"] = 4.
                self.assertEqual(card["request"]["data"]["runway_start"]["runway"], "24")
                extra.append(("third-"+name, kind, card))
        self.assertFalse(gate.evaluate(self.cards+extra[:2])["holdout"]["passed"])
        report = gate.evaluate(self.cards+extra)
        self.assertTrue(report["holdout"]["passed"])
        self.assertFalse(report["independent"]["passed"])
        extra[-1][2].update(status="rejected", rejections=["wheel recontact"])
        report = gate.evaluate(self.cards+extra)
        self.assertEqual(report["holdout"]["failed"], [extra[-1][0]])
        self.assertTrue(report["extended"]["passed"])

    def test_failed_first_frame_is_retained(self):
        trace = self.cards[-1][2]["trace"]
        trace.insert(0, dict(trace[0], kg=1100))
        report = gate.evaluate(self.cards)
        self.assertEqual(report["runs"][-1]["failures"], ["weight readback"])
        self.assertFalse(report["extended"]["passed"])

    def test_return_loads_keep_short_contacts_and_count_missing_intervals(self):
        def point(count, seconds, peak, wheels=0):
            return dict(wheels_off=count, wheels=wheels, gear_contact_s=seconds, gear_contact_peak_n=peak)
        rows = [point(5, 4., 9200., 2), point(6, 33., 14000.), point(7, .006, .45),
                point(7, .006, .45), point(8, .008, 3., 1), point(9, .012, 8.)]
        report = gate.return_loads(rows, 4)
        self.assertEqual(report["unresolved_returns"], 1)
        self.assertEqual(report["recorded_returns"], [
            dict(departure=2, seconds=.006, peak_n=.45), dict(departure=4, seconds=.012, peak_n=8.)])
        with self.assertRaises(ValueError):
            gate.return_loads(rows+[point(10, -1., 12.)], 5)

    def test_flight_loop_catches_returns_between_samples(self):
        rows = [dict(wheels_off=a, mains_off=b, brake_phase=0) for a, b in ((7, 3), (8, 3), (9, 4))]
        self.assertEqual(gate.frame_edges("takeoff", rows), 2)
        self.assertEqual(gate.check_recorder(dict(trace=rows), "takeoff")["failures"], ["frame wheel recontact"])
        self.assertEqual(gate.frame_edges("landing", rows), 1)
        with self.assertRaises(ValueError):
            gate.frame_edges("takeoff", rows[::-1])
        rows[1]["brake_phase"] = -1
        with self.assertRaises(ValueError):
            gate.frame_edges("takeoff", rows)

    def test_contacts_count_each_sample_and_keep_the_first_return(self):
        def sample(t, left=0, right=0, force=0):
            return dict(time=t, wheels=left+right, gear_left=left, gear_right=right, gear_nose=0,
                        gear=[0, left, right], Q=3., gear_y_n=force, ft=t*100., kias=70.+t)
        rows = [sample(0, 1, 1, 500), sample(.1), sample(.15, 0, 1, 80),
                sample(.2), sample(.3, 1, 0, 12), sample(.4)]
        result = gate.contact_evidence("takeoff", rows)
        self.assertEqual(result["first_departure_bracket_ft"], [0., 10.])
        self.assertEqual(result["returned"], ["left", "right"])
        self.assertAlmostEqual(result["first_fault_s"], .05)
        self.assertAlmostEqual(result["last_fault_s"], .2)
        self.assertEqual(result["fault_samples"], 2)
        self.assertEqual(result["peak_return_n"], 80)
        self.assertEqual(result["final_departure_bracket_ft"], [30., 40.])
        self.assertAlmostEqual(result["final_departure_kias"], 70.35)
        self.assertNotIn("final_departure_kias", gate.contact_evidence("takeoff", rows[:-1]))
        self.assertFalse(gate.contact_evidence("takeoff", rows[:2])["fault_samples"])
        landing = gate.contact_evidence("landing", rows[1:-1]+[sample(1., 1, 1, 900)])
        self.assertAlmostEqual(landing["first_fault_s"], .05)
        self.assertEqual(landing["fault_samples"], 1)
        self.assertEqual(landing["peak_gear_n"], 80)
        rows[-1]["wheels"] = 1
        with self.assertRaises(ValueError):
            gate.contact_evidence("takeoff", rows)
        rows[3]["Q"] = float("nan")
        with self.assertRaises(ValueError):
            gate.contact_evidence("landing", rows)

    def add_departure(self, card):
        row = card["trace"][0]
        row.update(ft=100., kias=70.)
        card["trace"].insert(0, dict(row, time=29.9, ft=90., kias=69., wheels=2, gear_left=1, gear_right=1))

    def test_trial_coefficients_must_read_back(self):
        for _, kind, card in self.cards:
            full = kind == "landing" and card["flaps_pct"] == 100
            card["version"] = 133
            card["trace"][0].update(version=133, time=30, along=-500, Q=0, gear_y_n=0.,
                                    wheels=0, gear_left=0, gear_right=0, gear_nose=0, gear=[0, 1, 1],
                                    rolling_co=.036, flap_cd=.062 if full else .044)
            if kind == "takeoff":
                self.add_departure(card)
        self.assertTrue(gate.evaluate(self.cards)["extended"]["passed"])
        self.cards[0][2]["trace"][0].update(rolling_co=.03)
        self.cards[3][2]["trace"][0].update(flap_cd=.0585)
        self.assertEqual(len(gate.evaluate(self.cards)["extended"]["failed"]), 2)

    def test_interrupted_roll_is_rejected_with_the_bounce_intact(self):
        rows = [dict(mains_off=0, brake_phase=2), dict(mains_off=1, brake_phase=4)]
        card = dict(trace=rows, recorder=dict(brake_phase=4, brake_roll_ft=0.))
        review = gate.check_recorder(card, "landing", 5.)
        self.assertEqual(review["departures"], 1)
        self.assertEqual(set(review["failures"]), {"frame bounce", "invalid frame roll", "incomplete frame recorder"})
        self.assertNotIn("roll_error_pct", review)
        for invalid in (-1, 2.5, 5, float("nan")):
            with patch.dict(rows[1], brake_phase=invalid), self.assertRaises(ValueError):
                gate.check_recorder(card, "landing", 5.)

    def test_fast_screens_cannot_qualify_release_or_skip_clock_restore(self):
        card = self.cards[0][2]
        card["screen"] = dict(restored=False, handoff_kias=43.)
        with self.assertRaisesRegex(ValueError, "release evidence"):
            gate.evaluate(self.cards)
        with self.assertRaisesRegex(ValueError, "screen clock"):
            gate.evaluate(self.cards[:1], screen_only=True)
        del card["screen"]
        with patch.dict(card["trace"][0], sim_rate=4), self.assertRaisesRegex(ValueError, "release evidence"):
            gate.evaluate(self.cards)

    def test_later_pilot_requires_full_matrix_and_own_inputs(self):
        for _, kind, card in self.cards:
            card["pilot_profile"] = "later"
            if kind == "takeoff":
                card["pilot"] = gate.takeoff.pilot_settings(card["weight_lb"], "later")
        self.assertTrue(gate.passed(gate.evaluate(self.cards)))
        self.assertFalse(gate.passed(gate.evaluate(self.cards[:-1])))
        self.cards[1][2]["pilot"] = gate.takeoff.pilot_settings(2600, "revised")
        with self.assertRaisesRegex(ValueError, "unexpected rotation"):
            gate.evaluate(self.cards)

    def test_speed_diagnostic_is_distinct_from_roll_error(self):
        card = self.cards[1][2]
        card["measured"] = dict(liftoff_kias=68.6, crossing_kias=73.,
                                ft_at_book_liftoff_kias=1100., accel_error_pct=6.)
        result = gate.evaluate(self.cards)
        row = result["runs"][1]
        self.assertEqual(row["speeds"]["target_liftoff_kias"], 69.)
        self.assertEqual(row["speeds"]["accel_error_pct"], 6.)
        self.assertEqual(row["errors"]["roll_ft"], 1.)
        self.assertEqual(row["failures"], [])

    def test_gradual_profile_checks_the_recorded_skid_even_between_samples(self):
        card = dict(recorder=dict(brake_skid=1.))
        self.assertEqual(gate.check_skid(card, "gradual"), ["braking skid"])
        self.assertEqual(gate.check_skid(card, "standard"), [])
        card["recorder"]["brake_skid"] = 0.
        self.assertEqual(gate.check_skid(card, "gradual"), [])
        card["recorder"]["brake_skid"] = float("nan")
        with self.assertRaisesRegex(ValueError, "invalid recorder skid"):
            gate.check_skid(card, "gradual")

    def test_separate_braking_series_share_only_departures(self):
        comparison = []
        for name, kind, card in self.cards:
            card["pilot_profile"] = "later"
            if kind == "takeoff":
                card["pilot"] = gate.takeoff.pilot_settings(card["weight_lb"], "later")
            else:
                rate = gate.landing.pressure_rate(card["flaps_pct"], "gradual")
                comparison.append((name+"-gradual", kind, dict(card, brake_profile="gradual",
                                                               pedal_rate=rate, script_sha256="new")))
        cases = self.cards + comparison
        self.assertTrue(gate.compare_brakes(cases)["passed"])
        repeat = [(n+"-whole", k, dict(c, script_sha256="new-takeoff", light_rotation="whole",
                                      pilot=gate.takeoff.pilot_settings(c["weight_lb"], "later", "whole")))
                  for n, k, c in cases if k == "takeoff"]
        self.assertTrue(gate.compare_brakes(cases+repeat)["braking"]["whole"]["passed"])
        self.assertFalse(gate.compare_brakes(cases+repeat[:-1])["braking"]["whole"]["passed"])
        with self.assertRaisesRegex(ValueError, "mixed"):
            gate.evaluate(cases)
        self.assertFalse(gate.compare_brakes(cases[:-1])["passed"])
        self.cards[-1][2].update(status="rejected", measurement_rejections=["Bounce"])
        result = gate.compare_brakes(cases)
        self.assertEqual(result["flights"], 24)
        self.assertEqual(result["shared_departures"], 8)
        self.assertFalse(result["passed"])
        self.assertTrue(result["braking"]["gradual"]["passed"])
        comparison[1][2]["pedal_rate"] = 1.5
        with self.assertRaisesRegex(ValueError, "brake profiles"):
            gate.compare_brakes(cases)

    def test_mixed_session_keeps_screen_failures_separate(self):
        card = self.cards[0][2]
        changes = [dict(request=n, readback=n, ground=1) for n in (4, 1, 1)]
        screen = dict(card, pilot_variant=True, status="rejected", rejections=["speed"],
                      pilot={}, trace=[dict(card["trace"][0], ground_rate=1, sim_rate=1, kias=56)],
                      screen=dict(restored=True, rate=4, handoff_kias=43., changes=changes))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"dev").mkdir()
            path = root/"dev"/"takeoff.json"
            path.write_text(json.dumps(screen))
            with self.assertRaisesRegex(ValueError, "No runway evidence"):
                list(gate.load_session(root, screens=[]))
            (root/"normal").mkdir()
            (root/"normal"/"takeoff.json").write_text(json.dumps(card))
            with self.assertRaisesRegex(ValueError, "release evidence"):
                gate.evaluate(gate.load_session(root))
            excluded = []
            result = gate.evaluate(gate.load_session(root, screens=excluded))
            self.assertEqual([r["run"] for r in result["runs"]], ["normal"])
            self.assertEqual(excluded[0]["failures"], ["speed"])
            self.assertFalse(gate.passed(result))
            changes[2]["readback"] = 4
            path.write_text(json.dumps(screen))
            with self.assertRaisesRegex(ValueError, "screen clock"):
                list(gate.load_session(root, screens=[]))

    def test_newer_builds_enforce_recorder_and_reject_historical_schedule(self):
        with self.assertRaisesRegex(ValueError, "unsupported runway recorder"):
            gate.evaluate([("trial", "takeoff", {"version": gate.VERSION + 1})])
        for version in (136, 137, 138):
            card = dict(version=version, restore_errors=[], set={"test": 1},
                        status="diagnostic_only", trace=[dict(wheels_off=n, brake_phase=0) for n in (1, 2, 3)])
            with self.assertRaisesRegex(ValueError, "historical schedule"):
                gate.evaluate([("trial", "takeoff", card)], replay="135c")
            card["trace"][2]["wheels_off"] = 1
            with self.assertRaisesRegex(ValueError, "Invalid wheel recorder"):
                gate.evaluate([("trial", "takeoff", card)])

    def test_134_replays_braking_moment_and_propeller_loss(self):
        for _, kind, card in self.cards:
            full = kind == "landing" and card["flaps_pct"] == 100
            card["version"] = 134
            row = card["trace"][0]
            row.update(version=134, time=30, along=-500, Q=0, gear_y_n=0., wheels=0,
                       gear_left=0, gear_right=0, gear_nose=0, gear=[0, 1, 1],
                       rolling_co=.036, flap_cd=.062 if full else .044,
                       flap_cm=-.40 if full else -.25, groundspeed=27., brake_co=.230,
                       rpm=2700., tas_mps=.394*45*1.8796, prop_loss_n=315., loss_thrust_n=3000.)
            if kind == "takeoff":
                self.add_departure(card)
        self.assertTrue(gate.evaluate(self.cards)["extended"]["passed"])
        for index, key, value, fault in ((0, "prop_loss_n", 490., "propeller loss"),
                                         (2, "flap_cm", -.22, "flap moment"),
                                         (3, "brake_co", .26, "brake coefficient"),
                                         (0, "brake_co", float("nan"), "brake coefficient")):
            row = self.cards[index][2]["trace"][0]
            with self.subTest(key=key, value=value), patch.dict(row, {key: value}):
                r = gate.evaluate(self.cards)
                self.assertIn(fault, r["runs"][index]["failures"])
                self.assertFalse(r["extended"]["passed"])

    def test_continuation_preserves_identity_and_failures(self):
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"first", Path(tmp)/"second"
            for i, (name, kind, card) in enumerate(self.cards):
                out = (a if i < 8 else b)/name
                out.mkdir(parents=True)
                (out/(kind + ".json")).write_text(json.dumps(card), encoding="utf8")
            self.assertFalse(gate.evaluate(gate.load_session(a))["extended"]["passed"])
            self.assertTrue(gate.evaluate(gate.load_session(a, b))["extended"]["passed"])
            with self.assertRaisesRegex(ValueError, "Duplicate run"):
                gate.evaluate(gate.load_session(a, a))
            with self.assertRaisesRegex(ValueError, "No runway evidence"):
                gate.evaluate(gate.load_session(a, b, Path(tmp)/"missing"))
            card["status"] = "rejected"
            card["measurement_rejections"] = ["Bounce"]
            (out/"landing.json").write_text(json.dumps(card), encoding="utf8")
            self.assertEqual(gate.evaluate(gate.load_session(a, b))["extended"]["failed"], [name])
            card["pilot_profile"] = "original"
            (out/"landing.json").write_text(json.dumps(card), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "mixed aircraft"):
                gate.evaluate(gate.load_session(a, b))

    def test_frame_recorder_catches_long_roll_and_missing_load(self):
        card = dict(recorder=dict(brake_roll_ft=999., brake_phase=3),
                    comparison=dict(expected=dict(roll_ft=1000.)),
                    trace=[dict(groundspeed=20., mains_off=1, brake_phase=2, gear=[1, 1, 1], left=1., right=1., brake_main_n=6000.,
                                brake_factor=1.5)]*20)
        self.assertEqual(gate.braking_checks(card), [])
        card["recorder"]["brake_roll_ft"] = 1051.
        self.assertIn("frame roll_ft", gate.check_recorder(card, "landing", 5.)["failures"])
        card["recorder"]["brake_phase"] = 2
        self.assertIn("incomplete frame recorder", gate.check_recorder(card, "landing", 5.)["failures"])
        card["trace"][0]["brake_factor"] = 1.
        self.assertIn("brake load response", gate.braking_checks(card))
        card["trace"][0]["brake_main_n"] = 0.
        self.assertIn("missing main wheel reaction", gate.braking_checks(card))

    def test_contact_bracket_only_extends_roll(self):
        speed = 50. * gate.landing.t.MPS
        card = dict(comparison=dict(observed=dict(roll_ft=899.), expected=dict(roll_ft=1000.),
                                    contact_resolution_ft=4.),
                    touchdown=dict(time=1., along=100.), braking=dict(time_to_95pct_s=1.4),
                    trace=[dict(time=t, along=x, groundspeed=v) for t, x, v in
                           [(0., 0., speed+1.), (.5, 10., speed-1.), (1., 100., speed+2.),
                            (2., 200., speed+1.), (3., 300., speed-1.)]])
        report = gate.rollout_evidence(card)
        self.assertEqual(report["touchdown_to_50kt_ft"], 150.)
        self.assertEqual(report["from_50kt_to_stop_ft"], 749.)
        self.assertEqual(report["roll_margin_ft"], -1.)
        self.assertTrue(report["spans_limit"])
        for distance, spans in [(901., False), (1099., True), (1101., False)]:
            card["comparison"]["observed"]["roll_ft"] = distance
            self.assertEqual(gate.rollout_evidence(card)["spans_limit"], spans)
        card["trace"] = card["trace"][:-1]
        self.assertIsNone(gate.rollout_evidence(card)["from_50kt_to_stop_ft"])
        card["comparison"]["contact_resolution_ft"] = float("nan")
        with self.assertRaises(ValueError):
            gate.rollout_evidence(card)

    def pilot_pair(self):
        original = []
        for name, kind, card in list(matrix())[:8]:
            card["pilot_profile"] = "original"
            if kind == "takeoff":
                card["pilot"] = gate.takeoff.pilot_settings(card["weight_lb"], "original")
            else:
                card["roundout_ft"] = gate.landing.roundout_height("original", card["flaps_pct"])
            original.append(("orig-" + name, kind, card))
        return self.cards + original

    def test_separate_pilot_matrices(self):
        pair = self.pilot_pair()
        self.assertTrue(gate.compare_pilots(pair)["passed"])
        self.assertFalse(gate.compare_pilots(pair[:-1])["passed"])
        report = gate.compare_pilots(pair, {"holdout"})
        self.assertFalse(report["passed"])
        self.assertTrue(report["pilots"]["original"]["passed"])
        with self.assertRaises(ValueError):
            gate.compare_pilots(self.cards)
        with self.assertRaises(ValueError):
            gate.evaluate(pair)

    def test_extra_failure_is_retained(self):
        pair = self.pilot_pair()
        repeat = pair[-8][2] | dict(rejections=["wheel recontact"], status="rejected")
        report = gate.compare_pilots(pair + [("repeat", "takeoff", repeat)])
        self.assertEqual((report["runs_scored"], report["runs_failed"]), (25, 1))
        self.assertTrue(report["pilots"]["revised"]["passed"])
        self.assertFalse(report["passed"])

    def test_cross_pilot_identity(self):
        for key, value in (("script_sha256", "other"), ("acf", "different.acf"),
                           ("pilot_profile", "unknown")):
            pair = self.pilot_pair()
            for _, kind, card in pair[-8:]:
                card[key] = value
                if key == "acf":
                    card["request"]["data"]["aircraft"]["path"] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.compare_pilots(pair)
        with self.assertRaises(ValueError):
            gate.compare_pilots(self.pilot_pair() + [self.cards[0]])

    def test_mixed_evidence(self):
        for change in (dict(version=130), dict(acf="other.acf"), dict(pilot_profile="original"),
                       dict(restore_errors=["lock"]), dict(script_sha256="other"),
                       dict(roundout_ft=36.), dict(technique="standard")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                gate.evaluate(self.cards[:-1]+[("last", "landing", self.cards[-1][2] | change)])
        with self.assertRaises(ValueError):
            gate.evaluate(self.cards+self.cards)
        self.cards[0][2]["pilot"]["climb_pitch"] = 9.
        with self.assertRaises(ValueError):
            gate.evaluate(self.cards)
