"""Airspeed feedback is a separate comparison from fixed pitch input."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flap_review as fr
from maneuver_checks import c, loading, t


def flight(tracking=False):
    cfg = dict(set=None, start_flaps=50, flaps=0, trim=.16, seconds=10, weight=3150, cg="mid",
               kias=85, hold_kias=tracking)
    entry = dict(time=15., kias=85., fpm=600., g=1., alt_ft=6000., pitch=5., Q=0., rpm=2700., throttle=1.,
                 elevator=-.1, trim=.16, flaps=.5, bank=0., wind_mps=0., stalled=0., warning=0, running=1,
                 active=1, lock=1, coupled=1, prop_override=1, throttle_override=1, paused=0, servos=0,
                 path_override=0, conflict=0, kg=3150*t.KG, version=137, cg_offset_m=fr.offset_m(3150, "mid"))
    trace = [dict(entry, phase="go", time=15+i*.1, alt_ft=6000.+i, flaps=max(0., .5-i*.025),
                  elevator=-.07 if tracking else -.1) for i in range(1, 101)]
    return dict(mode="go", args=cfg, status="observation_pending_log_review", version=137, acf="fixture.acf",
                script_sha256="example", request=dict(data=dict(aircraft=dict(path="fixture.acf"))),
                entries=[entry], trace=trace, restore_errors=[], before={c.LOCK: 0}, after={t.PAUSED: 1, c.LOCK: 0},
                stations=[335*t.KG, 295*t.KG, 0.], fuel=[168*t.KG, 168*t.KG])


def extension(name, weight, cg, speed):
    card = flight()
    first = name == "first"
    start = 0. if first else .5
    duration = 8 if first else 14
    card.update(mode="free")
    card["args"].update(start_flaps=start*100, flaps=start*100+50, weight=weight, cg=cg,
                        kias=speed, seconds=duration)
    seats, fuel = loading(weight, cg)
    card.update(stations=[n*t.KG for n in seats], fuel=[n*t.KG for n in fuel])
    entry = card["entries"][-1]
    entry.update(kias=speed, fpm=0., flaps=start, throttle=.6, kg=weight*t.KG,
                 cg_offset_m=fr.offset_m(weight, cg))
    slope = 1. + (weight-2600)*.001 + entry["cg_offset_m"]
    card["trace"] = [dict(entry, time=entry["time"]+i*.11, phase="free",
                          flaps=start+min(.5, i*.11*.25), pitch=entry["pitch"]+slope*i*.11)
                     for i in range(1, int(duration/.11)+2)]
    return card


def path(half):
    card = flight()
    card["args"].update(start_flaps=0, path_deg=3., kias=80., seconds=12.)
    entry = card["entries"][-1]
    entry.update(flaps=1., kias=80., throttle=.45, tas_mps=45., fpm=-463.6, flap_cm=-.4, flap_cd=.062)
    card["trace"] = []
    for i in range(1, 121):
        ratio = max(0., 1.-i/40.)
        f = max(0., 2.*ratio-1.)
        card["trace"].append(dict(entry, phase="go", time=entry["time"]+i/10, throttle=1.,
                                  flaps=ratio, flap_cm=half+(-.4-half)*f, flap_cd=.044+.018*f,
                                  alt_ft=6000.+half*min(i, 60)))
    if half == -.22:
        card["args"]["set"] = [fr.MOMENT+"=-0.22"]
        card.update(status="diagnostic_only", settings_before={fr.MOMENT: -.25}, settings={fr.MOMENT: half})
    return card


class Flaps(unittest.TestCase):
    def test_diagnostic_pair_is_separate_and_verifies_restored_command(self):
        diagnostic, default = path(-.22), path(-.25)
        result = fr.compare_moment(diagnostic, default)
        self.assertTrue(result["diagnostic_only"])
        self.assertAlmostEqual(result["additional_loss_ft"], 1.8)
        self.assertEqual(result["runs"][1]["bottom_s"], 6.)
        with self.assertRaises(ValueError):
            fr.evaluate([("diagnostic", diagnostic)])
        with self.assertRaises(ValueError):
            fr.compare_moment(default, diagnostic)
        for key, bad in (("flap_cm", -.22), ("flap_cd", .062)):
            wrong = path(-.25)
            wrong["trace"][40][key] = bad
            with self.assertRaisesRegex(ValueError, "schedule mismatch"):
                fr.compare_moment(diagnostic, wrong)
        diagnostic["settings_before"][fr.MOMENT] = -.22
        with self.assertRaises(ValueError):
            fr.compare_moment(diagnostic, default)

    def test_matched_extensions_do_not_change_original_gate(self):
        series = [(str(k), extension(*k)) for k in fr.extensions()]
        self.assertEqual(len(series), 12)
        self.assertEqual(len(list(fr.cases())), 17)
        report = fr.evaluate(series, matched=True)
        self.assertFalse(report["missing"])
        self.assertFalse(report["flags"])
        first = report["runs"][0]
        self.assertAlmostEqual(first["interpolated_pitch_change_deg"]["6"], 6*(1.55 + fr.offset_m(3150, "fwd")))
        self.assertGreater(first["pitch6_deg"], first["interpolated_pitch_change_deg"]["6"])
        for weight in (3150, 2600):
            arms = {round(r["entry_arm_in"], 2) for r in report["runs"] if r["case"][1] == weight}
            self.assertEqual(len(arms), 3)
        self.assertTrue(all(j["stations"][0] > 0 for _, j in series))
        self.assertEqual(fr.evaluate(series[:-1], matched=True)["missing"], [("second", 2600, "bags", 95)])
        with self.assertRaisesRegex(ValueError, "Unexpected case"):
            fr.evaluate(series)
        with self.assertRaisesRegex(ValueError, "Unexpected case"):
            fr.evaluate([("retraction", flight())], matched=True)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            fr.evaluate(series + [("copy", series[0][1])], matched=True)

    def test_fixed_and_feedback(self):
        report = fr.evaluate([("pilot1", flight()), ("pilot2", flight(True))])
        self.assertEqual(len(report["missing"]), 15)
        a, b = report["runs"]
        self.assertEqual(a["flap_s"], 2.)
        self.assertEqual(a["correction_pp"], 0.)
        self.assertAlmostEqual(b["correction_pp"], 3.)
        self.assertEqual(a["case"][0], "fixed")
        self.assertEqual(b["case"][0], "tracking")

    def test_rejects_drift_and_incomplete_flap(self):
        for name, value in (("elevator", .1), ("time", 90.), ("lock", 0), ("trim", 0.), ("flaps", .5),
                            ("throttle", .6), ("kias", float("nan"))):
            j = flight()
            j["trace"][42][name] = value
            with self.assertRaises(ValueError):
                fr.score(j)

    def test_keep_a_loss_of_climb(self):
        j = flight(True)
        j["trace"][10]["fpm"] = -200.
        j["trace"][21]["alt_ft"] -= 8.
        j["trace"][29]["warning"] = 1
        r = fr.score(j)
        self.assertEqual(len(r["flags"]), 2)
        self.assertEqual(r["dip_ft"], 7.)
        self.assertEqual(r["min_fpm"], -200.)


if __name__ == "__main__":
    unittest.main()
