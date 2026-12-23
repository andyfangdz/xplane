"""Synthetic traces for the common 0.75 lever stall regression."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stall_gate as gate
from maneuvers import LOADS


def flight():
    args = dict(weight=3150, cg="aft", power=.75, flaps=0, bank=0., rate=1., trim=.16,
                pull=None, hold=1.5, aileron=0., set=None)
    common = dict(bank=0., hdg=359., kcas=64., kias=66., throttle=.75, elevator=.7, aileron=0., rudder=0.,
                  version=131, active=True, running=True, coupled=True, conflict=0, lock=1, paused=0,
                  servos=0, path_override=0, cg_offset_m=.1628, kg=3150*gate.t.KG, trim=.16, flaps=0., wind_mps=0.,
                  warning=1, stalled=.4, fpm=-300.)
    trace = [dict(common, phase="approach", time=0.)]
    trace += [dict(common, phase="hold", time=i/10, hdg=1.) for i in range(1, 16)]
    trace += [dict(common, phase="recovery", time=i/10, throttle=1., warning=0,
                   stalled=0., fpm=100.) for i in range(16, 41)]
    return {"mode": "stall", "version": 131, "acf": "test.acf", "args": args, "restore_errors": [],
            "after": {gate.t.PAUSED: 1, gate.c.LOCK: 0}, "status": "observation_pending_log_review",
            "break": trace[0], "trace": [dict(trace[0], time=-.1, kias=66.1), *trace],
            "warning": {"kias": 72.}, "unloaded": trace[16], "summary": {"secondary_stall": False}}


def envelope_flight(case=(3150, "aft", 0., 0, 0, 0)):
    weight, cg, lever, flaps, bank, pulse = case
    card = flight()
    a = card["args"]
    a.update(weight=weight, cg=cg, power=lever, flaps=flaps, bank=bank, aileron=pulse,
             version=131, acf=card["acf"], onset_recovery=True, confirm_recovery=True)
    seats, fuel = LOADS[weight]
    ref = gate.poh_stall(flaps, abs(bank), cg)
    entry = dict(kias=gate.stall_entry_kias(flaps, bank, None), bank=bank, beta=0., fpm=0., phase="entry")
    card.update(stations=[lb*gate.t.KG for lb in seats[cg]], fuel=[lb*gate.t.KG for lb in fuel],
                before={gate.c.LOCK: 0}, request={"data": {"aircraft": {"path": card["acf"]}}},
                entries=[entry], script_sha256="abc")
    approach = [dict(card["break"], time=i/10.) for i in range(-60, 0)]
    card["trace"] = [entry, *approach, *card["trace"][1:]]
    card["warning"] = approach[0]
    for r in card["trace"][1:]:
        recovered = r["phase"] == "recovery"
        r.update(flaps=flaps/100, bank=0 if recovered else bank, g=1., alpha=5. if recovered else 15.,
                 alt_ft=6000., shaft_w=100., kg=weight*gate.t.KG, cg_offset_m=gate.offset_m(weight, cg),
                 Q=-5. if r is card["break"] else 0., P=10.*pulse, prop_override=1, throttle_override=1,
                 separated_elements=[], kcas=ref["kcas"], kias=ref["kias"]+(6. if recovered else -r["time"]),
                 throttle=1. if recovered else lever, aileron=pulse if r["phase"] == "hold" else 0.)
    return card


class StallGate(unittest.TestCase):
    def test_turn_pilot_cannot_replace_an_original_repetition(self):
        cards = [(str(i), envelope_flight(case)) for i, case in enumerate(gate.cases()) if case[4]]
        for i, (_, flight) in enumerate(cards):
            flight["trace"][1]["kg"] -= i*.001
        self.assertEqual(len(cards), 16)
        self.assertTrue(gate.evaluate(cards, turns=True)["passed"])
        cards[0][1]["args"]["track_turn"] = True
        with self.assertRaisesRegex(ValueError, "mix turning"):
            gate.evaluate(cards, turns=True)
        for _, flight in cards:
            flight["args"]["track_turn"] = True
        self.assertTrue(gate.evaluate(cards, turns=True)["passed"])
        next(r for r in cards[0][1]["trace"] if r["phase"] == "hold")["aileron"] = .05
        with self.assertRaisesRegex(ValueError, "fixed hold"):
            gate.evaluate(cards, turns=True)

    def test_each_configuration_and_repeat_is_required(self):
        cards = [(str(i), envelope_flight(case)) for i, case in enumerate(gate.cases())]
        for index, (_, card) in enumerate(cards):
            card["trace"][1]["kg"] -= .001 * index
        self.assertEqual(len(cards), 92)
        self.assertTrue(gate.evaluate(cards, envelope=True)["passed"])
        with self.assertRaisesRegex(ValueError, "Repeated stall trace"):
            gate.evaluate(cards + [("renamed", cards[0][1])], envelope=True)
        extra = envelope_flight()
        extra["trace"][1]["kg"] -= .15
        missing = gate.evaluate(cards[1:] + [("extra", extra)], envelope=True)
        self.assertFalse(missing["passed"])
        self.assertEqual(missing["missing"], [next(gate.cases())])

    def test_requested_bank_and_commanded_roll_are_distinct(self):
        card = envelope_flight((3150, "aft", 0., 50, -30, 0))
        card["trace"][65].update(bank=32., kcas=90.)
        card["break"]["kias"] += 3.1
        for r in card["trace"]:
            if r["phase"] == "recovery":
                r["kias"] += 3.1
        self.assertEqual(gate.score(card, envelope=True)["failures"], ["break speed", "turning roll", "warning"])
        pulse = envelope_flight((3150, "aft", .75, 0, 0, -.5))
        for r in pulse["trace"]:
            if r["phase"] == "hold":
                r.update(bank=19., P=1., separated_elements=[41, 53, 60])
        result = gate.score(pulse, envelope=True)
        self.assertEqual(result["failures"], ["aileron direction"])
        self.assertEqual(result["separated_aileron_elements"], 2)
        self.assertIsNone(result["reference"])

    def test_sixty_is_bank_from_level_in_either_direction(self):
        for side in (-1, 1):
            card = envelope_flight((3150, "aft", 0., 50, 30*side, 0))
            card["trace"][65].update(bank=60*side)
            self.assertFalse(gate.score(card, envelope=True)["failures"])
            card["trace"][65].update(bank=61*side)
            score = gate.score(card, envelope=True)
            self.assertEqual(score["failures"], ["turning roll"])
            self.assertEqual(score["into_deg"], 61.)
            self.assertEqual(score["additional_roll_deg"], 31.)

    def test_load_control_and_warning_evidence(self):
        for field in ("stations", "fuel"):
            card = envelope_flight()
            card[field][0] += 2.
            with self.assertRaisesRegex(ValueError, "station"):
                gate.score(card, envelope=True)
        for change in ({"prop_override": 0}, {"throttle": .5}, {"cg_offset_m": .1}, {"alpha": float("nan")}):
            card = envelope_flight()
            card["trace"][67].update(change)
            with self.assertRaises(ValueError):
                gate.score(card, envelope=True)
        card = envelope_flight()
        card["warning"] = card["break"]
        with self.assertRaisesRegex(ValueError, "warning"):
            gate.score(card, envelope=True)

    def test_single_outlier_fails_series_even_if_average_passes(self):
        runs = [("a", flight()), ("b", flight()), ("c", flight())]
        self.assertTrue(gate.evaluate(runs)["passed"])
        runs[1][1]["trace"][14]["bank"] = 27.
        result = gate.evaluate(runs)
        self.assertFalse(result["passed"])
        self.assertEqual(result["mean_roll_deg"], 9.)
        self.assertEqual(result["runs"][1]["heading_deg"], 2.)
        self.assertEqual(result["runs"][1]["failures"], ["roll"])

    def test_recovery_clock_resets_and_renewed_separation_is_independent(self):
        j = flight()
        j["trace"][20]["stalled"] = .2
        report = gate.score(j)
        self.assertEqual(report["failures"], ["renewed separation"])
        self.assertAlmostEqual(report["confirmed_s"], 4.)
        j["trace"][32]["warning"] = 1
        self.assertIn("sustained recovery", gate.score(j)["failures"])

    def test_bank_before_break_and_bad_loading_are_not_hidden_by_a_quiet_hold(self):
        trial = flight()
        trial["trace"][0]["bank"] = -5.
        self.assertEqual(gate.score(trial)["failures"], ["pre-break bank"])
        trial["trace"][7]["cg_offset_m"] = 0.
        with self.assertRaisesRegex(ValueError, "CG"):
            gate.score(trial)

    def test_changed_inputs_or_duplicate_do_not_qualify(self):
        with self.assertRaises(ValueError):
            gate.evaluate([("a", flight())]*3)
        altered = flight()
        altered["args"]["onset_recovery"] = True
        with self.assertRaisesRegex(ValueError, "pullout"):
            gate.evaluate([("a", flight()), ("b", flight()), ("c", altered)])
        j = flight()
        j["trace"][7]["aileron"] = .5
        with self.assertRaises(ValueError):
            gate.score(j)
