"""A complete-looking POH report must agree with the actual flight samples."""
import contextlib
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matrix_review as review
import trial


def flight(card, delta=0.):
    args = SimpleNamespace(isa=0, flaps=0, map=None, rpm=2500, weight=3150,
                           wb_route=False, offset=790., lead=55., version=138,
                           acf="Aircraft/trial/SR20_G6.acf", baseline=False,
                           throttle=None, mixture=None, set=None, bug_offset=0.)
    for key, value in zip(card["argv"][::2], card["argv"][1::2], strict=True):
        setattr(args, key[2:], value)
    args.climbing = args.case == "climb"
    t = trial.targets(args)
    oat = 15 - .00198*args.alt
    s = dict(active=1, version=args.version, paused=0, path_override=0, running=1,
             avionics=1, throttle_override=1, prop_override=1, mixture_override=0,
             servos=1, heading_status=2, vertical_mode=5 if args.climbing else 6,
             speed_status=2, alt_status=2, kias=t.get("kias", 130.), ktas=t.get("ktas", 100.),
             fpm=t.get("fpm", 0.), rpm=t["rpm"], throttle=1., mixture=.65, bank=0.,
             flaps=args.flaps/100, kg=t["weight_lb"]*trial.KG, pa_ft=args.alt, isa_delta=0.,
             oat_c=oat, wind_mps=0., fuel_0=30., fuel_1=30., map_inhg=t.get("map_inhg", 25.),
             gph=t["gph"], power_pct=t.get("power_pct", 100.))
    s["fpm" if args.climbing else "ktas"] += delta
    j = dict(args=vars(args), acf=args.acf, request=trial.request(args, t), target=t,
             script_sha256=review.PILOT, samples=[dict(s, time=i) for i in range(15)])
    with contextlib.redirect_stdout(io.StringIO()):
        trial.score(args, j)
    return card["name"], card["name"], j


class Replay(unittest.TestCase):
    def test_cruise_and_climb(self):
        cards = [review.matrix.COVERAGE[0], review.matrix.COVERAGE[-1]]
        result = review.review(map(flight, cards), cards)
        self.assertTrue(result["passed"])
        self.assertEqual((result["points"], result["samples"]), (2, 30))
        self.assertFalse(review.review([flight(cards[0])], cards)["passed"])

    def test_repeats_keep_original_miss(self):
        c = review.matrix.CARDS[0]
        rows = [flight(c, 4.), flight(c)]
        r = review.review(rows, [c])
        self.assertFalse(r["passed"])
        self.assertEqual([v["result"] for v in r["attempts"]], ["miss", "pass"])
        self.assertEqual(r["points"], 1)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            review.review([rows[0], rows[0]], [c])

    def test_identity_and_authority(self):
        cards = review.matrix.CARDS[:2]
        a, b = map(flight, cards)
        b[2]["args"]["version"] = 137
        with self.assertRaisesRegex(ValueError, "Mixed"):
            review.review([a, b], cards)
        for key in ("throttle_override", "servos", "prop_override"):
            with self.subTest(key=key):
                attempt = flight(cards[0])
                attempt[2]["samples"][5][key] = 0
                self.assertEqual(review.review([attempt], cards)["attempts"][0]["result"], "rejected")

    def test_inconsistent_or_incomplete_evidence(self):
        c = review.matrix.CARDS[0]
        for mutate in (lambda j: j["samples"].pop(),
                       lambda j: j["samples"][1].update(ktas=123.),
                       lambda j: j["samples"][1].update(fpm=float("nan")),
                       lambda j: j["comparison"].update(limit=5),
                       lambda j: j["stats"]["power_pct"].update(mean=1),
                       lambda j: j["request"]["data"].clear(),
                       lambda j: j["args"].update(alt=5000),
                       lambda j: j.update(settings={"temporary": 1}),
                       lambda j: j.update(script_sha256="old"),
                       lambda j: j.update(pause_error="failed")):
            attempt = flight(c)
            mutate(attempt[2])
            r = review.review([attempt], [c])
            self.assertFalse(r["passed"])
            self.assertEqual(r["attempts"][0]["result"], "rejected")


if __name__ == "__main__":
    unittest.main()
