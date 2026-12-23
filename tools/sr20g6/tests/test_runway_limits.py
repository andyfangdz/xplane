"""Distance policy, preserved pilot identity and historical results."""
import hashlib
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import landing
import runway_limits as d
import takeoff
import wheel_log


def before_axis_option(source):
    """Reverse only the ownership edits to reconstruct the 10 percent driver.

    The reconstructed bytes and the live script each have a pinned digest.
    This runs only in the historical scoring test. Flight records keep the
    hash of the driver they used.
    """
    def splice(data, start, end, old=b""):
        a = data.index(start)
        return data[:a]+old+data[data.index(end, a):]

    prior = splice(source, b"# Dedicated pilot-axis", b"def read(api, log, phase):")
    prior = prior.replace(b'not owns_pilot(s, log.get("axis_controls"))', b's["lock"] != 1')
    prior = prior.replace(b', *, axis_controls=False', b'')
    prior = splice(prior, b'    locks = list(AXIS_LOCKS', b'        raise RuntimeError("Conflicting control',
                   b'    before = log["before"] = api.get_batch([*c.YOKE.values(), *c.POWER, VALVE, BRAKE, c.LOCK])\n'
                   b'    if before[c.LOCK] or any(api.get_batch(c.FOREIGN).values()) or api.get_scalar(REFS["path_override"]):\n')
    prior = splice(prior, b'        for ref in locks:', b'            raise RuntimeError("Could not obtain',
                   b'        api.set_dataref(c.LOCK, 1)\n        if api.get_scalar(c.LOCK) != 1:\n')
    return splice(prior, b'        if axis_controls and api.get_scalar(c.LOCK):', b'        if errors or after[')


class DistanceTest(unittest.TestCase):
    def test_split_axis_driver_is_distinct(self):
        self.assertNotIn(d.AXIS_DRIVER, d.DRIVERS["takeoff"])
        self.assertEqual(d.pilot_id("takeoff", d.AXIS_DRIVER), d.AXIS_DRIVER)
        card = dict(script_sha256=d.AXIS_DRIVER, limits_pct=d.LIMITS)
        self.assertEqual(d.recorded("takeoff", card), d.LIMITS)
        for bad in (None, d.PREVIOUS):
            with self.assertRaises(ValueError):
                d.recorded("takeoff", dict(card, limits_pct=bad))

    def test_limits_and_roundoff(self):
        self.assertEqual(d.LIMITS, {"roll_ft": 10., "total_ft": 10.})
        for pilot in (takeoff, landing):
            self.assertIs(pilot.LIMITS, d.LIMITS)
            for roll, total in [(0., 10.), (-10., -10.), (100*(1100/1000-1), -9.999)]:
                self.assertFalse(d.compare(dict(roll_ft=roll, total_ft=total))["current_misses"])
        for value in (10.001, -10.001, math.nan, math.inf):
            for key in d.LIMITS:
                errors = dict.fromkeys(d.LIMITS, 0.)
                errors[key] = value
                self.assertEqual(d.compare(errors)["current_misses"], [key])
        for limit in (0., -1., math.nan, math.inf):
            with self.assertRaises(ValueError):
                d.outside(0., limit)

    def test_flight_loop_roll(self):
        card = dict(recorder=dict(brake_roll_ft=1000., brake_phase=3),
                    trace=[dict(mains_off=0, brake_phase=3)],
                    comparison=dict(expected=dict(roll_ft=1000.)))
        for ft, miss in [(899.99, True), (900., False), (949., False), (1051., False),
                         (1100., False), (1100.01, True)]:
            card["recorder"]["brake_roll_ft"] = ft
            old = wheel_log.check(card, "landing", d.PREVIOUS["roll_ft"])
            new = wheel_log.check(card, "landing", d.LIMITS["roll_ft"])
            self.assertIn("frame roll_ft", old["failures"])
            self.assertEqual("frame roll_ft" in new["failures"], miss)
            self.assertEqual(d.compare(dict(roll_ft=0., total_ft=0.),
                                       new["roll_error_pct"])["current_misses"],
                             ["frame roll_ft"] if miss else [])

    def test_legacy_limits_cannot_be_relabelled(self):
        for kind, (before, after) in d.DRIVERS.items():
            card = {"script_sha256": before, "limits_pct": d.PREVIOUS,
                    "comparison": {"limit_pct": d.PREVIOUS}}
            self.assertEqual(d.recorded(kind, card), d.PREVIOUS)
            card["script_sha256"] = after
            with self.assertRaises(ValueError):
                d.recorded(kind, card)
            card.update(limits_pct=d.LIMITS, comparison={"limit_pct": d.LIMITS})
            self.assertEqual(d.recorded(kind, card), d.LIMITS)
            card["script_sha256"] = before
            with self.assertRaises(ValueError):
                d.recorded(kind, card)

    def test_rescore_keeps_invalid_flights(self):
        old = "out_of_tolerance"
        new = "within_tolerance_pending_log_review"
        errors = dict(roll_ft=-5.01, total_ft=7.01)
        self.assertEqual(d.compare(errors), dict(previous_misses=list(d.LIMITS), current_misses=[]))
        d.verify_status(old, new, errors, d.PREVIOUS)
        d.verify_status("rejected", "rejected", errors, d.PREVIOUS)
        for saved, current, prior in [(new, new, d.PREVIOUS), (old, new, d.LIMITS),
                                       ("rejected", new, d.PREVIOUS), (old, "rejected", d.PREVIOUS)]:
            with self.assertRaises(ValueError):
                d.verify_status(saved, current, errors, prior)

    def test_equivalent_scoring_edits_only(self):
        for kind, (before, after) in d.DRIVERS.items():
            source = (ROOT/(kind+".py")).read_bytes().replace(b"\r\n", b"\n")
            if kind == "takeoff":
                self.assertEqual(hashlib.sha256(source).hexdigest(), d.AXIS_DRIVER)
                source = before_axis_option(source)
            self.assertEqual(hashlib.sha256(source).hexdigest(), after)
            prior = source.replace(b"from runway_limits import LIMITS, outside\n", b"")
            prior = prior.replace(b"any(outside(errors[k], v) for k, v in LIMITS.items())",
                                  b"any(abs(errors[k]) > v for k, v in LIMITS.items())")
            cue = b"\n\ndef " + (b"pressure_altitude" if kind == "takeoff" else b"roundout_height")
            word = "over" if kind == "takeoff" else "from"
            limits = (f"# Distance acceptance in percent: ground roll, then distance {word} 50 ft. "
                      f"See {kind}.md.\nLIMITS = dict(roll_ft=5., total_ft=7.)\n")
            self.assertEqual(hashlib.sha256(prior.replace(cue, limits.encode()+cue)).hexdigest(), before)
            self.assertEqual(d.pilot_id(kind, after), before)
            self.assertEqual(d.pilot_id(kind, "other"), "other")
