"""Exercise the isolated power application from brake release to 52 KIAS."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rolling_power as r


def recording(hold=0):
    path = "Aircraft/SR20 G6 Field Trials/r138a/SR20_G6.acf"
    baseline = dict.fromkeys({*r.c.YOKE.values(), *r.c.POWER, r.to.BRAKE, r.to.VALVE, r.c.LOCK}, 0.)
    restored = baseline | {r.t.PAUSED: 1, r.REFS["pump"]: 0}
    start = dict.fromkeys(r.REFS, 0.)
    start.update(sim_rate=1, ground_rate=1, running=1, throttle_override=1, prop_override=1, lock=1,
                 active=1, aircraft_match=1, pump=1, version=138, kg=2600*r.t.KG, oat_c=22, pa_ft=175,
                 mixture=1., flaps=.5, wheels=3, time=10., rpm=1600, map_inhg=13.5,
                 throttle=r.PART, applied=1.)
    rows = []
    command = r.PART
    for n in range(1, 301):
        t = n*.04
        speed = t*52/12
        new = r.lever(t-.04, 6., hold)
        s = dict(start, time=10+t, local_z=-t*speed/(2*r.KNOTS), applied=0.,
                 groundspeed=speed/r.KNOTS, kias=speed, rpm=1600+1100*min(1., t/7),
                 map_inhg=13.5+15*min(1., t/6), throttle=command, lever_cmd=new)
        r.to.relative(s, start)
        rows.append(s)
        command = new
    return dict(acf=path, request=r.to.request(path, oat=22.), before=baseline, after=restored,
                initial_pump=0, set=[], perturbations={}, weight_lb=2600, start_kt=0, ramp_s=6,
                settling=[dict(start, time=5.)], release=start, detent_hold_s=hold,
                runup=[dict(start, time=5.+i/5) for i in range(1, 26)],
                trace=rows, trace_refs=r.REFS, version=138, restore_errors=[])


class Roll(unittest.TestCase):
    def test_detent_stops_travel_then_resumes_original_rate(self):
        for duration in (6, 10):
            arrival = duration*(r.DETENT-r.PART)/(1-r.PART)
            for delta in (-.2, 0, .1, 1., 2., 2.2):
                value = r.lever(arrival+delta, duration, 2)
                if 0 <= delta <= 2:
                    self.assertEqual(value, .875)
                else:
                    time = arrival+delta-(2 if delta > 2 else 0)
                    self.assertAlmostEqual(value, r.lever(time, duration))
            self.assertEqual(r.lever(duration+2, duration, 2), 1.)
        with self.assertRaises(ValueError):
            r.lever(1., 6, -1)

    def test_cannot_relabel_a_hold_as_a_continuous_advance(self):
        log = recording(2)
        r.score(log)
        del log["detent_hold_s"]
        with self.assertRaises(ValueError):
            r.score(log)
        old = recording()
        del old["detent_hold_s"]
        r.score(old)

    def test_no_dip_is_also_an_observation(self):
        result = r.score(recording())
        self.assertEqual(result["dip_range"], [0., 0.])
        self.assertEqual(result["samples"], 300)
        self.assertAlmostEqual(result["duration_s"], 12.)
        self.assertIsNone(result["primary"]["peak_rpm"])

    def test_throttle_contact_and_aircraft_must_match(self):
        for key, value in (("throttle", 1.), ("lever_cmd", .1), ("path_override", 1), ("wheels", 2),
                           ("applied", .3), ("ft", 20.), ("mixture", .8), ("time", 50.), ("rpm", float("nan"))):
            with self.subTest(key=key):
                log = recording()
                log["trace"][60][key] = value
                with self.assertRaises(ValueError):
                    r.score(log)
        log = recording()
        log["after"][r.c.LOCK] = 1
        with self.assertRaises(ValueError):
            r.score(log)

    def test_whole_hold_matters_even_if_last_sample_is_good(self):
        for key, value in (("applied", .5), ("throttle", .4), ("groundspeed", 1.), ("time", 8.),
                           ("kg", float("nan")), ("prop_override", 0)):
            with self.subTest(key=key):
                log = recording()
                log["runup"][7][key] = value
                with self.assertRaises(ValueError):
                    r.score(log)
        log = recording()
        log["settling"][-1]["time"] += .1
        with self.assertRaises(ValueError):
            r.score(log)

    def test_dropouts_and_truncated_trace_are_rejected(self):
        for section in (slice(20, 30), slice(220, None)):
            log = recording()
            del log["trace"][section]
            with self.assertRaises(ValueError):
                r.score(log)
