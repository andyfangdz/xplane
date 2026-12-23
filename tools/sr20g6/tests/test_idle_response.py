"""Synthetic stopped-engine pilot and trace checks."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import idle_response as p


def sample(phase, time, fraction, high):
    return dict(time=time, phase=phase, throttle=.27 if high else 0., mixture=fraction,
                rpm=1600. if high else 712., map_inhg=14. if high else 9., oil_f=174.,
                field_map_inhg=14. if high else 9., gauge_map_inhg=13.9 if high else 9.1,
                ambient_pa=100500, pressure_alt_ft=175., eis_oil_psi=65., oat_c=20., gph=4.,
                running=1, coupled=1, active=1, aircraft_match=1, nav=1, landing=1, pitot=0,
                applied=1., starter=0, pump=0, avionics=1, generators=[1, 1], battery=[1, 1],
                throttle_override=1, prop_override=1, interruptions=0, strobe=1, paused=0,
                path_override=0, groundspeed=.01, drift_m=.05, gear=[1, 1, 1], key=3,
                low_ratio=1.316, high_ratio=1.316, cht1_f=315., cht2_f=325., cht3_f=330., cht4_f=340.)


def card():
    acf = "Aircraft/SR20 G6 Field Trials/r138k/SR20_G6.acf"
    trace = []
    for i, fraction in enumerate(p.LEVELS):
        for high, phase, n in ((True, f"high_{i}" if i else "warmup", 80),
                               (False, f"low_{i}" if i else "idle", 151)):
            for _ in range(n):
                trace.append(sample(phase, 100+len(trace)*.2, fraction, high))
    return dict(acf=acf, request=p.sc.ground.request(acf, oat=20), version=138,
                sample_refs=dict(p.REFS, map_inhg=p.t.REFS["map_inhg"]),
                status="diagnostic_only", hot_reached=True, restore_errors=[], idle={"stable": True},
                starter_seen=True, prime_elapsed_sec=0., warm_stopped={"time": 10.},
                restored=dict(time=355., coupled=0, running=0, throttle_override=0, prop_override=0,
                              battery=[0, 0], generators=[0, 0], key=0, starter=0, pump=0, avionics=0,
                              selector=0, tanks=0, mixture=0., throttle=0.),
                trace=trace)


class Reductions(unittest.TestCase):
    def test_full_series_replays(self):
        results = p.review(json.loads(json.dumps(card())))
        self.assertEqual([r["mixture"] for r in results], list(p.LEVELS))
        for row in results:
            self.assertEqual(row["change"], 5)
            self.assertEqual(row["stopped_match"]["matched"], 25)
            self.assertEqual(row["stopped_match"]["medians"]["change_map_inhg"]["median"], 5)

    def test_idle_rpm_outside_band_not_forced_into_comparison(self):
        d = card()
        for row in d["trace"]:
            if row["phase"] == "low_1":
                row["rpm"] = 812
        result = p.review(d)[1]
        self.assertEqual(result["low"]["rpm"], 812)
        self.assertEqual(result["stopped_match"]["eligible"], 0)

    def test_original_controls_and_hold_conditions_required(self):
        for k, v in (("gear", [0, 0, 0]), ("applied", .2), ("pump", 1), ("mixture", .2),
                     ("low_ratio", 1.31), ("throttle", .02), ("paused", 1), ("interruptions", 1),
                     ("key", 1), ("oil_f", 140), ("oat_c", 12), ("cht3_f", 415), ("landing", 0),
                     ("field_map_inhg", float("nan")), ("phase", "unexpected")):
            d = card()
            d["trace"][-4][k] = v
            with self.subTest(key=k), self.assertRaises(ValueError):
                p.review(d)

    def test_bad_time_or_restoration_rejected(self):
        cases = [card() for _ in range(6)]
        cases[0]["restore_errors"] = ["failed"]
        cases[1]["trace"][-2]["time"] += 2
        cases[2]["restored"]["coupled"] = 1
        cases[3]["sample_refs"]["ambient_pa"] = "other"
        cases[4]["request"]["data"]["weather"]["definition"]["temperature_in_degrees_celsius"] = 30
        cases[5]["trace"] = cases[5]["trace"][:-21]
        for d in cases:
            with self.assertRaises(ValueError):
                p.review(d)

    def test_load_only_uninstrumented_138_trials(self):
        for package in ("r137g", "r138k/..", "q138k", "s138k", "..", "r138k.bak"):
            self.assertFalse(p.restrict(f"Aircraft/SR20 G6 Field Trials/{package}/SR20_G6.acf"))
        self.assertFalse(p.restrict("Aircraft/SR20 G6 Field Edition/SR20_G6.acf"))
        self.assertTrue(p.restrict("Aircraft/SR20 G6 Field Trials/r138k/SR20_G6.acf"))


if __name__ == "__main__":
    unittest.main()
