"""Synthetic comparisons for the scripted go-around. No simulator needed."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import go_gate as gate


def flight(weight=3150, cg="aft", pilot="arrest"):
    smooth = pilot != "original"
    args = dict(weight=weight, cg=cg, set=None, staged=True, hold_power=False, hold_kias=False,
                path_deg=3., ramp=3., seconds=40., kias=80., accel=.8, trim=.16,
                smooth_climb=smooth, arrest_sink=pilot == "arrest", damping=.12 if smooth else .04)
    common = dict(phase="go", tas_mps=45., rpm=2700., g=1., bank=0., trim=.16, version=135,
                  kg=weight*gate.t.KG, lock=1, coupled=1, active=1, running=1, prop_override=1,
                  throttle_override=1, paused=0, servos=0, path_override=0, conflict=0, wind_mps=0.,
                  stalled=0., warning=0, elevator=0., cg_offset_m=gate.offset_m(weight, cg))
    trace = []
    for i in range(401):
        elapsed = i / 10.
        target, rate = (gate.climb_reference(elapsed-10.1, .8) if smooth else
                        (min(96., 81.+.8*max(0., elapsed-10.)), 0.))
        trace.append(dict(common, time=elapsed, kias=80.+min(1., elapsed/4.)+max(0., elapsed-12.)*15./28.,
                          throttle=min(1., .4+.2*elapsed), flaps=1. if i <= 30 else .5 if i <= 100 else 0.,
                          alt_ft=5000. - min(4., elapsed)*2.5 + max(0., elapsed-4.)*10.,
                          fpm=-math.sin(math.radians(3.))*45./.00508 if i < 40 else 600.,
                          damping=args["damping"] if i >= 100 else .04,
                          target_kias=target, target_rate_kt_s=rate,
                          arrest_sink=args["arrest_sink"] and i < 40))
    stations, fuel = gate.LOADS[weight]
    return dict(mode="go", status="observation_pending_log_review", version=135, script_sha256="test",
                acf="fixture.acf", request=dict(data=dict(aircraft=dict(path="fixture.acf"))), args=args,
                entries=trace[:1], trace=trace[1:], summary=dict(half_at_s=3., clean_at_s=10.),
                before={gate.c.LOCK: 0}, after={gate.t.PAUSED: 1, gate.c.LOCK: 0}, restore_errors=[],
                stations=[v*gate.t.KG for v in stations[cg]], fuel=[v*gate.t.KG for v in fuel])


class GoGate(unittest.TestCase):
    def test_trimmed_entries_need_the_whole_reference_window(self):
        card = flight()
        card.update(version=137)
        card["args"]["center_entry"] = True
        for row in card["trace"]:
            row.update(trim=.03, version=137)
        entry = card["entries"][0]
        entry.update(phase="approach", Q=0., trim=.03, version=137)
        card["trimmed_entry"] = entry
        with self.assertRaisesRegex(ValueError, "trimmed entry"):
            gate.score(card)
        card["trace"][:0] = [dict(entry, time=i/10) for i in range(-60, 1)]
        self.assertEqual(gate.score(card)["entry_trim"], .03)
        for field, value in (("trim", .16), ("elevator", -.1), ("kias", 82.), ("fpm", -260.)):
            sample = card["trace"][8]
            old = sample[field]
            sample[field] = value
            with self.assertRaises(ValueError):
                gate.score(card)
            sample[field] = old
        card["trace"][-5]["trim"] = .16
        with self.assertRaises(ValueError):
            gate.score(card)

    def test_indicated_climb_can_follow_the_elevation_minimum(self):
        card = flight(pilot="original")
        for row in card["trace"]:
            if 4. <= row["time"] < 5.:
                row["fpm"] = -110.
        result = gate.score(card)
        self.assertEqual(result["initial_loss_ft"], 10.)
        self.assertEqual(result["initial_bottom_s"], 4.)
        self.assertEqual(result["indicated_at_bottom_fpm"], -110.)
        self.assertEqual(result["first_climb_s"], 5.)

    def test_complete_matrix_keeps_failed_repeats_and_controls(self):
        cards = [("a", flight(pilot="original")), ("b", flight(pilot="smooth")),
                 ("c", flight()), ("d", flight()), ("e", flight(cg="mid")),
                 ("f", flight(2600)), ("g", flight(2600, "mid"))]
        for i, (_, card) in enumerate(cards, 1):
            card["trace"][-1]["kias"] += i*.001
        cards[0][1]["trace"][180]["fpm"] = -50.
        report = gate.evaluate(cards)
        self.assertTrue(report["arrest_series_passed"])
        self.assertEqual(report["runs"][0]["failures"], ["secondary descent"])
        self.assertFalse(gate.evaluate(cards[1:])["arrest_series_passed"])
        self.assertFalse(gate.evaluate(cards[:-1])["arrest_series_passed"])
        repeat = flight()
        repeat["trace"][40]["alt_ft"] = 4970.
        report = gate.evaluate(cards + [("h", repeat)])
        self.assertFalse(report["arrest_series_passed"])
        self.assertEqual(report["runs"][-1]["failures"], ["initial loss"])
        with self.assertRaises(ValueError):
            gate.evaluate(cards+[cards[0]])
        with self.assertRaises(ValueError):
            gate.evaluate(cards+[("renamed", cards[2][1])])
        with self.assertRaises(ValueError):
            gate.evaluate(cards+[("h", repeat | dict(script_sha256="changed"))])

    def test_bad_setup_and_discontinuous_evidence(self):
        for key, bad in (("time", 88.), ("wind_mps", 6.), ("kias", math.nan),
                         ("trim", .3), ("throttle", .8), ("arrest_sink", True),
                         ("flaps", .5), ("lock", 0), ("conflict", 1),
                         ("target_kias", 95.), ("cg_offset_m", .05)):
            card = flight()
            card["trace"][220][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.score(card)
        card = flight()
        card["after"][gate.c.LOCK] = 1
        with self.assertRaises(ValueError):
            gate.score(card)

    def test_recompute_from_trace(self):
        card = flight()
        card["summary"].update(clean_dip_ft=0., initial_min_ft=0.)
        card["trace"][20].update(alt_ft=4984., kias=76.)
        card["trace"][200].update(rpm=2710., warning=1, g=1.31, alt_ft=5100.)
        card["trace"][-1]["kias"] = 93.
        r = gate.score(card)
        self.assertEqual(r["initial_loss_ft"], 16.)
        self.assertGreater(r["dip_ft"], 0.)
        self.assertEqual(len(r["failures"]), 7)
