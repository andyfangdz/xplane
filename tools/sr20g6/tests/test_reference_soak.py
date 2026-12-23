from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_soak as rs


def record():
    data = np.tile([750., 2.1, 12.5, 170., 20., 180., *[1000.]*4, *[300.]*4, 0., 0., 0.], (530, 1))
    data[10:, 0] = 0.
    data[10:, 6:10] -= np.linspace(0., 800., 520)[:, None]
    return np.rec.fromarrays(data.T, names=rs.COLUMNS)


def soak():
    base = dict.fromkeys(rs.th.CYLINDERS, 300.)
    base.update(field_rpm=0., active=1, state_ok=1, running=0, paused=0, replay=0, rate=1, speed=1,
                parked=1, battery=[0, 0], generators=[0, 0], key=0, starter=0, pump=0,
                mixture=0., throttle=0., phase="soak", oil_f=145.)
    return dict(warm_restart=True, heated_restart=True, soak_seconds=20, soak_start=base | dict(time=0.),
                warm_stopped=base | dict(time=20.), trace=[base | dict(time=i/4.) for i in range(1, 81)])


class SoakTests(unittest.TestCase):
    def test_stop_requires_stable_ground_before_cutoff_and_ends_on_spin(self):
        a = record()
        initial, stopped = rs.cutoff(a, 10)
        self.assertEqual((initial[-2], initial[-1]), (1000., 300.))
        self.assertEqual(len(stopped), 520)
        for key, value in (("rpm", 155.), ("gs_kt", 8.), ("egt4_f", np.nan), ("cht2_f", 0.)):
            z = a.copy()
            z[key][178] = value
            self.assertEqual(len(rs.cutoff(z, 10)[1]), 168)
        self.assertIsNone(rs.cutoff(a, 9))
        for key, value in (("rpm", 450.), ("gs_kt", 4.), ("oil_f", 70.), ("egt4_f", np.nan)):
            z = a.copy()
            z[key][9] = value
            self.assertIsNone(rs.cutoff(z, 10))

    def test_gaps_stay_separate_and_a_failed_crank_blocks_the_pair(self):
        before = np.array([0., 155., 20., 180., 169., 220.])
        origin = np.array([720., 180., 19., 185., 1000., 295.])
        starts = [(1, 703, (2, 0), before)]
        prior = (2, 0), origin, 601
        activity = {1: {100: prior, 701: None, 703: None}, 2: {200: None}}
        end = rs.endpoints(starts, activity)
        self.assertEqual(end[0, 1:3].tolist(), [1., 601.])
        self.assertEqual(rs.endpoints([(1, 704, (2, 0), before)], activity).shape, (0, 7))
        old = [(1, 703, (4, 1), before)]
        paired = rs.endpoints(old, activity)
        self.assertEqual(paired[0, 1], 0.)
        data = rs.summarize(2, [], old, paired)
        self.assertEqual(data["gaps"]["count"], 1)
        self.assertEqual(data["below_head"], 1)
        self.assertEqual(data["direct"]["count"], 0)
        activity[1][590] = None
        self.assertEqual(len(rs.endpoints(starts, activity)), 0)
        self.assertEqual(len(rs.endpoints(old, activity)), 0)

    def test_ambient_cooling_is_gradual_and_bounded(self):
        t = np.array([0., 10., 135., 500., 1800., 36000.])
        old, new = rs.estimate(t, 1020., 220., 20.).T
        self.assertLess(abs(old[2]-new[2]), 1.)
        self.assertTrue(18. < old[3]-new[3] < 21.)
        self.assertTrue((np.diff(new) < 0.).all())
        self.assertLess(new[-1], 220.)
        self.assertGreater(new[-1], 220.-.44*(220.-68.))
        cold = rs.estimate(t, 59., 59., 20.)
        self.assertTrue((cold == 59.).all())

    def test_previous_flow_requires_a_separate_stationary_window(self):
        a = record()[10:].copy()
        a.gph[:] = 0.
        a.gph[20:23] = 2.
        self.assertEqual(rs.previous_flow(a, 23), 0.)
        a.gph[9] = 1.6
        self.assertEqual(rs.previous_flow(a, 23), 1.6)
        self.assertIsNone(rs.previous_flow(a, 22))
        for field, value in (("rpm", 50.), ("gph", np.nan), ("gph", -1.), ("gs_kt", 4.)):
            b = a.copy()
            b[field][7] = value
            self.assertIsNone(rs.previous_flow(b, 23))
        a.oil_f[20] = 109.9
        self.assertIsNone(rs.previous_flow(a, 23))
        r = rs.flow_history([(1, 0.), (2, 1.1), (2, 1.)])
        self.assertEqual(r["all"]["files"], 3)
        self.assertEqual(r["zero"]["groups"], {1: 1})
        self.assertEqual(r["over_one_gph"]["groups"], {2: 1})

    def test_film_transfer_needs_park_crank_and_release(self):
        def trial():
            j = soak()
            parked = [j["soak_start"], *j["trace"]]
            for row in parked:
                row.update(prime_s=0., wet_reserve=0, warm_film=.24-.001*row["time"],
                           warm_charge=0., intake_fuel=0.)
            j["warm_ready"] = parked[-1] | dict(intake_fuel=0., time=20.1, warm_film=.219)
            first = j["warm_ready"] | dict(phase="crank", warm_charge=.218, warm_film=0.,
                                           intake_fuel=.217, starter=1, time=20.2)
            fire = first | dict(time=20.4, running=1, intake_fuel=.20)
            free = fire | dict(phase="pressure", time=22., starter=0, rpm=830.,
                               oil_psi=42., start_caught=1, mixture=1.)
            j["trace"].extend([first, fire, free])
            return j

        self.assertEqual(rs.warm_transfer(trial())["delivered"], .218)
        for index, change in ((10, dict(warm_film=.25)), (7, dict(warm_charge=.09)),
                              (13, dict(intake_fuel=.10)), (-2, dict(wet_reserve=1)),
                              (-2, dict(warm_film=.12)), (-2, dict(mixture=1.)),
                              (-2, dict(warm_charge=.24)), (-3, dict(intake_fuel=.23)),
                              (-1, dict(start_caught=0)), (-1, dict(starter=1))):
            j = trial()
            j["trace"][index].update(change)
            with self.assertRaises(ValueError):
                rs.warm_transfer(j)

    def test_postflight_soak_requires_landing_restart_and_all_stopped_samples(self):
        j = soak()
        j["soak_s"] = j.pop("soak_seconds")
        j.pop("heated_restart")
        j.pop("warm_restart")
        j["checks"] = dict(landing=True, restart=True, soak=True)
        self.assertEqual(rs.parked(j, postflight=True)["duration"], 20.)
        for key in j["checks"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                rs.parked(dict(j, checks=j["checks"] | {key: False}), postflight=True)
        for invalid in (dict(soak_s=21), dict(trace=j["trace"][5:])):
            with self.assertRaises(ValueError):
                rs.parked(j | invalid, postflight=True)

    def test_parked_uses_real_stopped_time_and_switch_history(self):
        j = soak()
        self.assertEqual(rs.parked(j)["duration"], 20.)
        for edit in (dict(running=1), dict(field_rpm=200.), dict(time=30.), dict(battery=[0, 1]),
                     dict(field_rpm=np.nan), dict(mixture=np.nan), dict(throttle=-.5),
                     dict(egt2_f=np.nan), dict(pump=1), dict(replay=1)):
            q = soak()
            q["trace"][31].update(edit)
            with self.assertRaises(ValueError):
                rs.parked(q)
        for short in (j["trace"][:-1], j["trace"][:4]+j["trace"][14:]):
            with self.assertRaises(ValueError):
                rs.parked(j | dict(trace=short))


if __name__ == "__main__":
    unittest.main()
