"""Guard against counting unflown, mismatched or bounced approaches."""
from contextlib import redirect_stdout
import io
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import landing as l
import landing_conditions as lc
import landing_envelope as envelope
import runway_gate
import wheel_log


def sample(kt=8., field="KCDW"):
    runway = lc.RUNWAYS[field]
    data = dict(wind_from=runway.heading_true_deg+math.copysign(90., kt),
                wind_mps=abs(kt)*l.t.MPS, wind_x=-kt*l.t.MPS*runway.unit_north,
                wind_z=-kt*l.t.MPS*runway.unit_east, local_vx=0., local_vz=0.,
                cross=0., heading_error=0., R=0., beta=0., tas_mps=40., gear=[1, 1, 1],
                side_n=0., bank=0., pitch=4., skid=[0.]*3, fpm=-200., kg=3150*l.t.KG,
                y_agl=0., elevation_m=0., cg=.11, sim_rate=1, ground_rate=1)
    lc.measure(runway, data)
    return data


class Envelope(unittest.TestCase):
    def test_runway_height_seed_is_distinct_from_observed_crossing(self):
        for seed in (437., 419.91):
            args = SimpleNamespace(runway_ft=seed, offset=0., field="KHPN")
            profile = dict(runway="16", lanes_ft={"0": [419.91]})
            def point(along, agl):
                z = 419.91 + 4 + agl
                return dict(along=along, agl=agl, elevation_m=z/l.FT, y_agl=agl/l.FT,
                            height=z-4-seed, gamma=-3.)
            card = dict(field="KHPN", runway_ft=seed, request=l.request(args),
                        threshold=point(0., 65.), gate=point(200., 50.))
            result = envelope.approach_reference(card, profile)
            self.assertAlmostEqual(result["seed_error_ft"], seed-419.91)
            self.assertEqual(result["threshold_agl_ft"], 65.)
            self.assertEqual(result["gate_along_ft"], 200.)
            with self.assertRaises(ValueError):
                envelope.approach_reference(card, dict(profile, runway="34"))
            with self.assertRaises(ValueError):
                envelope.approach_reference(dict(card, runway_ft=seed+1), profile)
            card["threshold"]["height"] += 1
            with self.assertRaises(ValueError):
                envelope.approach_reference(card, profile)

    def test_wind_projection_at_all_fields(self):
        for name, rw in lc.RUNWAYS.items():
            for kt in (0, -8, 12):
                s = sample(kt, name)
                self.assertAlmostEqual(s["crosswind_kt"], kt)
                self.assertAlmostEqual(s["vector_crosswind_kt"], kt)
                self.assertAlmostEqual(s["headwind_kt"], 0.)
                args = SimpleNamespace(runway_ft=rw.elevation_ft, offset=0., field=name, crosswind_kt=kt)
                data = l.request(args)["data"]
                start = data["lle_air_start"]
                self.assertEqual((start["latitude"], start["longitude"]), rw.point(l.START))
                self.assertEqual(data["weather"]["definition"]["wind"], lc.wind_layers(rw, kt))
                self.assertAlmostEqual(math.sin(math.radians(start["heading_true"]-rw.heading_true_deg))
                                       *start["speed_in_meters_per_second"], kt*l.t.MPS)

    def test_loadings(self):
        for weight, cases in lc.PAYLOAD.items():
            prev = 0.
            for key in cases:
                cfg = lc.loading(weight, key)
                self.assertEqual(sum(cfg["stations"]+cfg["fuel"]) + lc.EMPTY_LB, weight)
                self.assertGreaterEqual(cfg["stations"][0], 150.)
                self.assertLessEqual(cfg["stations"][2], 130.)
                self.assertLessEqual(sum(cfg["fuel"]), 336.)
                self.assertTrue(prev < cfg["fs_in"] <= 148.1)
                prev = cfg["fs_in"]
        self.assertAlmostEqual(lc.loading(3150, "fwd")["fs_in"], 146.12, places=2)

    def test_wind_correction_reverses(self):
        for side in (-1, 1):
            s = sample(10*side)
            pilot = lc.Crosswind()
            bank, yaw = pilot.approach(s, .1, 60., -lc.crab_deg(10*side, 40.))
            self.assertAlmostEqual(bank, 0.)
            self.assertAlmostEqual(yaw, 0.)
            bank, yaw = pilot.approach(s, .1, 5., 0.)
            self.assertGreater(bank*side, 0)
            self.assertLess(yaw*side, 0)
            self.assertGreater(pilot.rollout(dict(s, groundspeed=20.))*side, 0)

    def test_missing_wind_acceleration_drift_and_skid(self):
        trace = [dict(sample(), time=i*.1, along=i*10.) for i in range(150)]
        card = dict(trace=trace, crosswind_kt=8, gate=trace[80], threshold=trace[81])

        def problems():
            faults = []
            lc.review(card, 80, 90, faults)
            return faults

        self.assertFalse(problems())
        for key, value in [("crosswind_kt", -8), ("vector_crosswind_kt", -8), ("headwind_kt", 3),
                           ("wind_mps", 0.), ("skid", [0, .23, 0]), ("drift_fps", 5.), ("bank", -9.),
                           ("heading_error", 5.), ("ground_rate", 2.), ("sim_rate", 2.)]:
            prev = trace[90][key]
            trace[90][key] = value
            if key == "wind_mps":
                lc.measure(l.RW, trace[90])
            self.assertTrue(problems(), key)
            trace[90][key] = prev
            lc.measure(l.RW, trace[90])
            self.assertFalse(problems())

    def test_contact_and_braking_skid_remain_separate(self):
        base = dict(gear=[0, 1, 1], radius=[.2]*3, omega=[0., 40., 20.], groundspeed=30.,
                    skid=[0., 1., .18], left=.01, right=0.)
        rows = [dict(base, time=0., gear=[0, 0, 0]), dict(base, time=.1),
                dict(base, time=.25, left=.2, skid=[0., 0., .8]),
                dict(base, time=.5, skid=[0., .3, 0.]),
                dict(base, time=.6, right=.2, skid=[0., .19, .35])]
        report = envelope.skid_history(rows, .125, .4)
        self.assertEqual(report["onboard_braking_peak"], .4)
        self.assertEqual(report["sampled_braking_peak"], .35)
        events = report["events"]
        self.assertEqual(len(events), 5)
        self.assertLess(events[0]["elapsed_s"], 0.)
        self.assertEqual(events[0]["tread_mps"], 8.)
        self.assertEqual(events[1]["wheel"], "right")
        self.assertEqual([(e["within_first_quarter"], e["applied"]) for e in events],
                         [(True, False), (True, True), (False, False), (False, True), (False, True)])
        rows[1]["omega"] = [0., float("nan"), 0.]
        with self.assertRaises(ValueError):
            envelope.skid_history(rows, .125, .4)

    def test_recorders_and_separate_scoring(self):
        rows = [dict(mains_off=i, brake_phase=3) for i in (3, 3, 3)]
        record = dict(brake_phase=3, brake_roll_ft=1150.)
        card = dict(envelope=True, trace=rows, recorder=record)
        self.assertFalse(wheel_log.landing_contact(card)["failures"])
        rows[-1]["mains_off"] = 4
        self.assertIn("frame bounce", wheel_log.landing_contact(card)["failures"])
        with self.assertRaises(ValueError):
            wheel_log.check(card, "landing", 5.)
        with self.assertRaises(ValueError):
            runway_gate.check_capture("wind", "landing", card)
        with self.assertRaises(ValueError):
            wheel_log.landing_contact(dict(card, envelope=False))

    def test_approach_and_observer_contact(self):
        trace = [dict(sample(), time=1+i*.05, gear=[0, int(i > 0), int(i > 1)], local_x=0., local_z=0.,
                      g=1.6) for i in range(4)]
        info = dict(t=1.05, vy=-.9, peak_g=1.75, peak_gear_N=18000., frames=21, offset=.15,
                    trace=[dict(mains=1 if i < 2 else 3) for i in range(21)])
        arrival, faults = envelope.arrival(trace, info)
        self.assertFalse(faults)
        self.assertEqual(arrival["first_mains"], 1)
        self.assertEqual(arrival["wheel_returns"]["left"], 0)
        info["trace"][6]["mains"] = 0
        info.update(peak_g=2.25, vy=-1.9)
        arrival, faults = envelope.arrival(trace, info)
        self.assertEqual(arrival["wheel_returns"]["left"], 1)
        self.assertEqual(len(faults), 3)


if __name__ == "__main__":
    unittest.main()
