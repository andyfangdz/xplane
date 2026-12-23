import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import condition_readback
import engine_cycle as c


class Cycle(unittest.TestCase):
    def test_two_fires_with_independent_starter_and_fuel_evidence(self):
        cold = dict(phase="crank", time=1., starter=1, running=0, mixture=0., prime_s=3., warm_charge=0.)
        warm = dict(cold, time=5., prime_s=0., warm_charge=.17)
        trace = [cold, dict(cold, time=2., running=1),
                 dict(cold, time=3., phase="soak", starter=0), warm, dict(warm, time=6., running=1)]
        self.assertEqual(c.start_evidence(trace, 3.)["warm_charge"], .17)
        for update in (dict(starter=0), dict(warm_charge=0.), dict(prime_s=.9),
                       dict(running=0), dict(mixture=.35)):
            with self.assertRaises(RuntimeError):
                c.start_evidence(trace[:3]+[r|update for r in trace[3:]], 3.)

    def test_reject_missing_time_or_condition_reset(self):
        trace = [dict(time=float(i), running=1, starter=0, hours=i/3600, since_service_h=i/3600, oil_qt=7-i/100000,
                      fouling=.12, wear=0.) for i in range(500)]
        self.assertAlmostEqual(c.confirm(trace)["recorded_s"], 499.)
        with self.assertRaises(RuntimeError):
            c.confirm(trace[:64] + trace[70:])
        for edit in (dict(hours=0.), dict(oil_qt=7.), dict(fouling=float("nan"))):
            with self.assertRaises(RuntimeError):
                c.confirm(trace[:300] + [trace[300] | edit] + trace[301:])

    def test_review_requires_observed_unload_and_fresh_plugin(self):
        from reference_cycle import verify_reload
        name = "Aircraft/SR20 G6 Field Trials/u139p/"
        acf = name + "SR20_G6.acf"
        short = "(org.xplane.community.sr20g6.field)"
        started = ("[SR20 G6] Field Edition 1.39 loaded\nLoaded: D:/Sim/" + name +
                   "plugins/SR20Field/64/win.xpl " + short + ".\n")
        stopped = "Unloading plugin SR20 G6 Field Edition " + short + "\n"
        done = "X-Plane has shut down"
        pair = started + stopped
        self.assertEqual(verify_reload(pair*2+done, acf), ["start", "stop"]*2)
        for text in (pair+done, pair*2, started*2+stopped*2+done, pair+"Loaded aircraft again\n"+done,
                     pair+pair.replace("u139p", "u139o")+done):
            with self.assertRaises(RuntimeError):
                verify_reload(text, acf)

    def test_readback_needs_actual_cold_switches_and_caps(self):
        cold = dict(active=1, state_ok=1, parked=1, aircraft_match=1, gear=[1, 1, 1], applied=1.,
                    cover=0., handle=0., deployed=0.,
                    groundspeed=.01, pin=1, battery=[0, 0], generators=[0, 0], running=0, starter=0,
                    key=0, auto_start=0, tanks=0, selector=0, avionics=0, pump=0, strobe=0,
                    guard=0, throttle=0., mixture=0., startup_pref=1)
        condition_readback.verify_cold(cold)
        for changed in (dict(tanks=1, selector=1, avionics=1), dict(pin=0), dict(gear=[0, 1, 1]),
                        dict(selector=1), dict(avionics=1), dict(guard=1), dict(battery=[1, 0]),
                        dict(cover=1.), dict(handle=.4), dict(deployed=1.), dict(mixture=-.3),
                        dict(generators=[0, 1]), dict(throttle=.3), dict(applied=0.), dict(auto_start=1)):
            with self.assertRaises(RuntimeError):
                condition_readback.verify_cold(cold | changed)

    def test_comparison_checks_history_and_exact_saved_bytes(self):
        import hashlib
        from reference_cycle import verify_record
        cold = dict(active=1, state_ok=1, parked=1, aircraft_match=1, gear=[1]*3, applied=1., groundspeed=.01,
                    pin=1, cover=0, handle=0, deployed=0, battery=[0,0], generators=[0,0],
                    running=0, starter=0, key=0, auto_start=0, tanks=0, selector=0, avionics=0,
                    pump=0, strobe=0, guard=0, throttle=0., mixture=0., startup_pref=1,
                    time=18., phase="cold", speed=1, rate=1, replay=0, paused=0, hours=.5,
                    since_service_h=.4, oil_qt=6.9, fouling=.2, wear=0.)
        trace = [dict(cold, time=t) for t in range(1,19)]
        text = "1 .5 .4 6.9 .2 0\n"
        data = dict(trace=trace, initial=cold, **condition_readback.compare(cold, cold, text))
        read = data | dict(record_ascii=text, record_sha256=hashlib.sha256(text.encode()).hexdigest(), reload=data)
        verify_record(read, cold)
        for change in (dict(record_ascii=text+" "), dict(record_sha256="x"), dict(trace=trace[3:]),
                       dict(trace=trace[:6]+trace[10:]), dict(inspection=.49), dict(readback=cold)):
            with self.assertRaises(RuntimeError):
                verify_record(read | change, cold)
        for bad in (dict(selector=1), dict(cover=1), dict(paused=1), dict(pin=0), dict(phase="post_start")):
            invalid = trace.copy()
            invalid[3] = invalid[3] | bad
            with self.assertRaises(RuntimeError):
                verify_record(read | dict(reload=data | dict(trace=invalid)), cold)

    def test_reload_requires_both_memory_and_disk(self):
        sample = dict(hours=.51, since_service_h=.51, oil_qt=6.91, fouling=.12, wear=0., state_ok=True, parked=True, running=0)
        record = "1 .51 .51 6.91 .12 0\n"
        self.assertEqual(condition_readback.compare(sample,sample,record)["saved"]["fouling"], .12)
        for edit in (dict(hours=.5), dict(fouling=.14), dict(oil_qt=7.), dict(parked=False), dict(wear=.04)):
            with self.assertRaises(RuntimeError):
                condition_readback.compare(sample, sample|edit, record)
        for text in ("2 .51 .51 6.91 .12 0", "1 .51 3 6.91 .12 0", record+"1", "1 .51 .51 7 .12 nan"):
            with self.assertRaises(RuntimeError):
                condition_readback.compare(sample,sample,text)

    def test_reload_refuses_running_or_changed_aircraft(self):
        ref = condition_readback
        api = Mock()
        api.commands = {ref.RELOAD: 1}
        args = SimpleNamespace(acf="Aircraft/SR20 G6 Field Trials/u139p/SR20_G6.acf")
        api.get_scalar.side_effect = [1, 1, 1, 1]
        with self.assertRaisesRegex(RuntimeError, "parked"):
            ref.reload_at_rest(api, args, {}, {}, None)
        api.get_scalar.side_effect = [1, 1, 1, 0]
        with patch.object(ref, "verify_aircraft", side_effect=RuntimeError("Wrong aircraft")):
            with self.assertRaisesRegex(RuntimeError, "Wrong aircraft"):
                ref.reload_at_rest(api, args, {}, {}, None)
        api.command.assert_not_called()

    def test_taxi_rolls_off_the_pedals_and_stops_at_idle(self):
        s = dict(groundspeed=0., heading_error=1., cross=0., R=0.)
        p = .05
        for _ in range(160):
            axes = c.taxi_control(s, p, .1, False)
            self.assertLessEqual(axes[3]-p, .00221)
            self.assertEqual(axes[4:], [0., 0.])
            p = axes[3]
        self.assertEqual(p, .35)
        s.update(groundspeed=1.5, heading_error=.7, cross=.5)
        rolling = c.taxi_control(s, p, .1, False)
        self.assertEqual(rolling[4:], [0., 0.])
        s["groundspeed"] = 2.05
        slow = c.taxi_control(s, rolling[3], .1, False)
        self.assertLess(slow[3], rolling[3]-.08)
        self.assertEqual(slow[4:], [0., 0.])
        s["groundspeed"] = 4.
        self.assertLess(c.taxi_control(s, p, .1, False)[3], p)
        stop = c.taxi_control(s, p, .1, True)
        self.assertEqual(stop[3], 0.)
        self.assertTrue(min(stop[4:]) > .1)

    def test_reject_conflicting_pilot_or_invalid_engine(self):
        ok = dict(lock=1, toes=1, version=139, paused=0, servos=0, path_override=0, speed=1, rate=1,
                  replay=0, wind_mps=.1, running=1, active=1, coupled=1, aircraft_match=1,
                  state_ok=1, prop_override=1, throttle_override=1, avionics=1, key=3,
                  generators=[1,1], battery=[1,1], starter=0, tanks=1, fuel_psi=12.,
                  power_loss=0., oil_psi=60., oil_f=180., rpm=2500., raw_cht_f=[301.]*4,
                  kg=1402., pitch=2., bank=22., kias=105., fpm=10., g=1.1)
        c.motion_guard(ok)
        for key, bad in (("g",2.5),("kias",200),("state_ok",0),("version",138),
                         ("wind_mps",3),("paused",1),("lock",0),("throttle_override",0),("rate",2),
                         ("power_loss",.06),("bank",-41.),("servos",1),("aircraft_match",0)):
            with self.assertRaises(RuntimeError):
                c.motion_guard(ok|{key:bad})


if __name__ == "__main__":
    unittest.main()
