"""Replay the multistage simulator pilot against deterministic synthetic inputs."""
from argparse import Namespace
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import attitude_card as ac


def fake(weight, cg, offset=0., warm=False):
    t = ac.t
    args = Namespace(**(ac.WARM if warm else ac.FIXED), acf="Aircraft/SR20 G6 Field Trials/r138h/SR20_G6.acf",
                     weight=weight, cg=cg, version=138)
    pilot = {ac.m.c.LOCK: 0, t.THROTTLE: .4}
    seats, fuel = ac.m.loading(weight, cg)
    card = dict(args=vars(args), version=args.version, acf=args.acf, mode="attitude",
                before=pilot, after={**pilot, t.PAUSED: 1}, restore_errors=[], trace=[],
                stations=[w*t.KG for w in seats], fuel=[w*t.KG for w in fuel],
                request=ac.request(args), status="observation_pending_log_review",
                script_sha256="test", pilot_sha256="pilot")
    x, y, dt = 0., 595. if warm else 1100., .05
    angles = (-.4, 0., .6, 6., 2., -1., -.5, .5, 1.7) if warm else (0., 6., 2., -1., .5)
    for (name, (kias, flaps, angle)), alpha in zip(
            (ac.SPEEDS if warm else ac.HOLDS).items(), angles, strict=True):
        tas = kias*1.06*t.MPS
        vx, vy = tas*math.cos(math.radians(angle)), -tas*math.sin(math.radians(angle))
        for _ in range(240):
            sec = len(card["trace"])*dt
            card["trace"].append(dict(
                phase=name, time=sec, running_s=sec+10, wall_s=sec+20, sim_rate=1, ground_rate=1,
                actual_rate=1, period=dt, local_x=x, local_y=y, local_z=0., local_vx=vx, local_vy=vy,
                local_vz=0., elevation_m=y, kias=kias, kcas=kias, tas_mps=tas, bank=0., beta=0.,
                pitch=offset+alpha-angle, Q=0., g=1., pa_ft=args.alt, alpha=alpha, throttle=.6, rpm=2500,
                rho=1.13, oat_c=18., fuel_kg_s=.009, map_inhg=22., flaps=flaps, mixture=.8 if kias > 100 else 1.,
                fpm=vy/.00508, trim=0., kg=weight*t.KG, cg_offset_m=ac.offset_m(weight, cg),
                elev_deg=0., wind_mps=0., warning=0, stalled=0., running=1, active=1, lock=1,
                prop_override=1, throttle_override=1, coupled=1, path_override=0, version=138,
                servos=0, paused=0, conflict=0))
            x, y = x+dt*vx, y+dt*vy
    return card


class AttitudeCard(unittest.TestCase):
    def test_offshore_floor_cannot_leak_into_other_exercises(self):
        card = fake(2600, "fwd", warm=True)
        row = dict(card["trace"][-1], pa_ft=255., elevation_m=80.)
        self.assertTrue(ac.m.height_ok(card, row))
        self.assertFalse(ac.m.height_ok({}, row))
        self.assertFalse(ac.m.height_ok(fake(2600, "fwd"), row))
        self.assertTrue(ac.m.height_ok({}, dict(pa_ft=2000.)))
        for key, bad in (("pa_ft", 199.), ("elevation_m", 59.), ("bank", 16.),
                         ("fpm", -1501.), ("kias", 71.), ("warning", 1)):
            self.assertFalse(ac.m.height_ok(card, dict(row, **{key: bad})))
        for mode in ("go", "stall", "free", "stability"):
            self.assertFalse(ac.m.height_ok(dict(card, mode=mode), row))
        card["request"]["data"]["lle_air_start"]["longitude"] = -121.
        self.assertFalse(ac.m.height_ok(card, row))

    def test_warm_speed_band_and_replay(self):
        card = fake(2600, "fwd", warm=True)
        result = ac.score(card)
        self.assertEqual(tuple(result["holds"]), tuple(ac.SPEEDS))
        self.assertAlmostEqual(result["final_minus_fast_deg"], .5)
        final = result["holds"]["slow_final"]
        self.assertAlmostEqual(final["q_pa"], .5*1.13*(74*1.06*ac.t.MPS)**2)
        with self.assertRaisesRegex(ValueError, "mixed"):
            ac.review([card, fake(2400, "solo")])
        for key, bad in (("oat_c", 7.), ("rho", math.nan), ("pa_ft", 3900.), ("mixture", .8)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                c = fake(2400, "solo", warm=True)
                c["trace"][-5][key] = bad
                ac.score(c)

    def test_all_loads_and_reference_offset(self):
        data = ac.review(fake(*case, offset=1.5) for case in ac.CASES)
        self.assertFalse(data["missing"])
        for result in data["flights"]:
            self.assertEqual(result["drop_at_90"], {"half": 4., "full": 7.})
            self.assertAlmostEqual(result["final_minus_fast_deg"], .5)
            final = result["holds"]["final"]
            self.assertAlmostEqual(final["relative_deg"], final["geometric_deg"])
            self.assertAlmostEqual(final["relative_deg"], 2.)

    def test_selection_and_identity(self):
        first = fake(3150, "fwd")
        second = fake(2600, "bags")
        self.assertEqual(len(ac.review([first])["missing"]), len(ac.CASES)-1)
        with self.assertRaisesRegex(ValueError, "Repeated"):
            ac.review([first, first])
        with self.assertRaisesRegex(ValueError, "mixed"):
            ac.review([first, dict(second, pilot_sha256="changed")])
        self.assertFalse(ac.valid_trial(138, "Aircraft/SR20 G6 Field Edition/SR20_G6.acf"))
        self.assertFalse(ac.valid_trial(138, "Aircraft/SR20 G6 Field Trials/r137g/SR20_G6.acf"))

    def test_reject_unsteady_and_mixed_state(self):
        for changes in (dict(flaps=.5), dict(kias=80), dict(warning=1), dict(servos=1),
                        dict(kg=1030), dict(trim=.3), dict(cg_offset_m=.3), dict(sim_rate=2),
                        dict(fpm=0), dict(mixture=.8), dict(beta=4), dict(pitch=math.nan),
                        dict(elevation_m=1345), dict(phase="half"), dict(time=0.)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                card = fake(2600, "fwd")
                card["trace"][-1].update(changes)
                ac.score(card)

    def test_restoration_and_sampling(self):
        for key in ("restore", "settings", "loading", "truncated", "weather"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                card = fake(2400, "solo")
                if key == "restore":
                    card["after"][ac.t.THROTTLE] += .2
                if key == "settings":
                    card["args"]["set"] = ["changed"]
                if key == "loading":
                    card["fuel"][1] += 3
                if key == "weather":
                    card["request"]["data"]["weather"]["definition"]["temperature_in_degrees_celsius"] = 25.
                if key == "truncated":
                    del card["trace"][-80:]
                ac.score(card)
