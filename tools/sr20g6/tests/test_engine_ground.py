import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine_ground as g


def sample(i):
    kg_per_s = 3.2 * 6 * g.t.KG / 3600
    return dict(time=i*.2, key=3, rpm=1208., mixture=1., throttle=.124, ground_map_weight=1.,
                pump=0., fuel_psi=15., feed_loss=0., fouling=.4+i*.00001, power_loss=.0001 if i > 0 else 0.,
                deposit_loss=.0001 if i > 0 else 0., roughness=.002 if i > 0 else 0., oil_f=80., oil_psi=55.,
                bsfc_ratio=2.3, shaft_pct=9., gph=3.2, map_inhg=12.93, native_kg_s=kg_per_s,
                tank_kg=100.-kg_per_s*i*.2, eis_used_gal=10.+3.2*i*.2/3600,
                **{f"{k}{n}_f": t for k,t in (("egt",1100.),("cht",190.)) for n in range(1,5)})


class GroundTests(unittest.TestCase):
    def test_transition_catches_one_bad_sample_and_native_mismatch(self):
        rows = [sample(i) for i in range(-60, 61)]
        self.assertTrue(g.deposit_crossing(rows)["passed"])
        for k,v in (("gph",1.89), ("native_kg_s",0.)):
            altered = [dict(r) for r in rows]
            altered[61][k] = v
            self.assertFalse(g.deposit_crossing(altered)["passed"])

    def test_coverage_and_controls_required(self):
        rows = [sample(i) for i in range(-60,61)]
        for bad in [rows[:61], rows[21:], rows[:58]+rows[62:],
                    [dict(r, mixture=.95) for r in rows], [dict(r, power_loss=0.) for r in rows]]:
            with self.assertRaises(RuntimeError):
                g.deposit_crossing(bad)

    def test_steady_runup_checks_fuel_and_every_egt_channel_on_each_magneto(self):
        positions = (("both_right", 3), ("right", 1), ("both_left", 3), ("left", 2), ("recovery", 3))

        def windows():
            out = {}
            for i, (name, key) in enumerate(positions):
                rows = [dict(sample(10*i+j), key=key, running=1, starter=0) for j in range(7)]
                if key != 3:
                    for row in rows:
                        row.update({f"egt{k}_f": 1140. for k in range(1, 5)})
                out[name] = rows
            return out

        self.assertTrue(g.runup_response(windows())[1]["passed"])
        for change in (dict(gph=2.8, native_kg_s=2.8*6*g.t.KG/3600), dict(native_kg_s=0.),
                       dict(egt3_f=1090.)):
            w = windows()
            w["left"] = [v | change for v in w["left"]]
            self.assertFalse(g.runup_response(w)[1]["passed"])
        for bad in (dict(throttle=.25), dict(key=2), dict(fuel_psi=0.), dict(time=3.8)):
            w = windows()
            w["right"][1].update(bad)
            with self.assertRaises(RuntimeError):
                g.runup_response(w)

    def test_fuel_conservation(self):
        rows = [sample(i) for i in range(321)]
        for k in ("tank_pct", "eis_pct", "native_pct"):
            self.assertAlmostEqual(g.balance(rows)[k], 0.)
        self.assertTrue(g.balanced(g.balance(rows)))
        low = [dict(r, native_kg_s=r["native_kg_s"]*.9) for r in rows]
        self.assertAlmostEqual(g.balance(low)["native_pct"], -10.)
        self.assertFalse(g.balanced(g.balance(low)))
        with self.assertRaises(RuntimeError):
            g.balance(rows[:100]+rows[114:])
        with self.assertRaises(RuntimeError):
            g.balance([dict(r, tank_kg=100.) for r in rows])

    def test_disposable_only(self):
        args = SimpleNamespace(acf=g.t.PATH, version=139)
        with self.assertRaises(ValueError):
            g.configure(args)
        args.acf = "Aircraft/SR20 G6 Field Trials/u139p/SR20_G6.acf"
        g.configure(args)
        self.assertFalse(args.warm_restart)
