"""Reject incomplete, unpaired, unsupported or duplicated runway evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runway_repeat as review


def session():
    acf = "D:/Trials/q138y/SR20_G6.acf"
    start = dict(trial="q138y", acf=review.AIRCRAFT, plugin=review.PLUGINS["q138y"])
    meta = dict(aircraft=acf, source_hashes=[dict(
        path="D:/Trials/q138y/plugins/TouchdownProbe/64/win.xpl", sha256=review.PROBE.upper())],
        mode="Field", visible_simulator=False, keep_custom_scenery=False,
        simulator=dict(arguments=["--no_sound", "--no_save_prefs", "--no_joysticks"]),
        rendering_preferences=dict(_fms_per_frame="2"))
    return meta, start


def series():
    expected = review.conditions()
    numbers = [*range(6, 65), *range(81, 85)]
    return {f"{n:04d}-flight": dict(trace_sha256=str(n), field=f, point=p, day=d, screen=s, interpolate=i)
            for n, (f, p, d, s, i) in zip(numbers, expected.elements(), strict=True)}


class Repeat(unittest.TestCase):
    def test_session_hash_and_settings(self):
        meta, start = session()
        review.validate_session(meta, start)
        for update in (dict(trial="q138x"), dict(plugin=review.PLUGINS["q138k"]), dict(acf="other")):
            with self.assertRaises(ValueError):
                review.validate_session(meta, start | update)
        for update in (dict(source_hashes=[]), dict(visible_simulator=True), dict(keep_custom_scenery=True),
                       dict(rendering_preferences=dict(_fms_per_frame=2.5)), dict(simulator=dict(arguments=[])),
                       dict(source_hashes=meta["source_hashes"]*2)):
            with self.assertRaises(ValueError):
                review.validate_session(meta | update, start)

    def test_counts_and_ordered_ids(self):
        rows = series()
        review.check_manifest(rows)
        self.assertEqual(sum(r["screen"] for r in rows.values()), 5)
        self.assertEqual(sum(r["point"].startswith("landing") for r in rows.values()), 10)
        row = rows.pop("0006-flight")
        with self.assertRaises(ValueError):
            review.check_manifest(rows)
        with self.assertRaises(ValueError):
            review.check_manifest(rows | {"0085-flight": row})
        with self.assertRaises(ValueError):
            review.check_manifest(rows | {"0006-flight": dict(row, day="80")})
        with self.assertRaises(ValueError):
            review.check_manifest(rows | {"0006-flight": dict(row, trace_sha256="7")})
        with self.assertRaises(ValueError):
            review.check_manifest(rows | {"0006-flight": dict(row, interpolate=True)})

    def test_request_matches_only_after_path_substitution(self):
        def flight(acf):
            return dict(acf=acf, request=dict(data=dict(aircraft=dict(path=acf), weather=dict(t=10))),
                        pilot=dict(rotate=71), script_sha256="original", fuel_kg=[20])
        a = review.request_signature(flight("K"))
        b = flight("Y")
        self.assertEqual(a, review.request_signature(b))
        for edit in (dict(pilot=dict(rotate=72)), dict(script_sha256="changed"), dict(fuel_kg=[21])):
            self.assertNotEqual(a, review.request_signature(b | edit))
        b["request"]["data"]["weather"]["t"] += 1
        self.assertNotEqual(a, review.request_signature(b))
        with self.assertRaises(ValueError):
            review.request_signature(b | dict(acf="V"))

    def test_keep_failed_row_and_sign_of_difference(self):
        card = dict(field="KEWR", point="takeoff-3150", day="ISA", input_sha256="pilot", screen=False,
                    interpolate=False, trace_sha256="A", returns=1, roll_ft=1700., total_ft=2500.,
                    roll_error_pct=1., total_error_pct=1., liftoff_kias=75., crossing_kias=81.,
                    failures=["wheel recontact"])
        a = dict(trial="q138k", runs=dict(heavy=card))
        b = dict(trial="q138y", runs=dict(heavy=dict(card, failures=[], returns=0, roll_ft=1697.,
                                                     trace_sha256="B")))
        original = deepcopy(a)
        delta = review.compare(a, b)["heavy"]
        self.assertEqual(delta["roll_ft"], -3.)
        self.assertEqual(delta["first_failures"], card["failures"])
        self.assertFalse(delta["second_failures"])
        self.assertEqual(a, original)
        with self.assertRaises(ValueError):
            review.compare(a, a)
        for change in (dict(trace_sha256="A"), dict(field="KCDW"), dict(input_sha256="pilot2")):
            with self.assertRaises(ValueError):
                review.compare(a, dict(b, runs=dict(heavy=b["runs"]["heavy"] | change)))
