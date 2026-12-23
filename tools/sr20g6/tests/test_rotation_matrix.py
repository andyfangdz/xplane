"""A repeat may change pilot commands, never the underlying weather, load or gates."""
from argparse import Namespace
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_matrix as matrix
import takeoff


class DepartureMatrix(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)/"0006-KEWR-3150-isa"
        path.mkdir()
        acf = sorted(matrix.timing.TRIALS)[0]
        self.args = Namespace(acf=acf, version=138, reference=path/"takeoff.json", out=path.parent/"new"/path.name)
        pa = takeoff.pressure_altitude(1013.25, takeoff.RUNWAYS["KEWR"][4])
        oat = 15-.00198*pa
        self.card = dict(acf=acf, version=138, field="KEWR", weight_lb=3150, qnh_hpa=1013.25,
                         request=takeoff.request(acf, oat, 1013.25, "KEWR"), expected_pa_ft=pa, requested_oat_c=oat,
                         limits_pct=takeoff.LIMITS, pilot_profile="later", light_rotation="whole",
                         pilot=takeoff.pilot_settings(3150, "later", "whole"),
                         script_sha256=matrix.timing.file_hash(takeoff.__file__),
                         trace_refs=takeoff.REFS | takeoff.GEAR_MOTION | takeoff.SCREEN_REFS | {
                             k: takeoff.t.MOD+k for k in ("wheels_off", "brake_phase", "gear_contact_s",
                                                          "gear_contact_peak_n")})

    def build(self, **updates):
        self.args.reference.write_bytes(json.dumps(self.card | updates).encode())
        return matrix.capture(self.args)

    def test_new_record(self):
        spec = self.build(trace=[{"pitch": -1}], status="rejected", rejections=["runway slope"])
        self.assertEqual(spec["trace"], [])
        self.assertEqual(spec["status"], "setup_failed")
        self.assertEqual(spec["request"], self.card["request"])
        meta = spec["rotation_matrix"]
        self.assertIs(meta["release_eligible"], False)
        self.assertEqual(meta["reference_sha256"], hashlib.sha256(self.args.reference.read_bytes()).hexdigest())
        self.assertEqual(self.args.climb_pitch, 5.4)
        self.assertEqual(self.args.pilot, "later")
        self.assertEqual(self.args.light_rotation, "whole")

    def test_block_changed_reference(self):
        for updates in (dict(version=137), dict(weight_lb=2600), dict(qnh_hpa=1011), dict(request={}),
                        dict(pilot_variant=True), dict(pilot={}), dict(interpolate_cue=True),
                        dict(screen={"rate": 4}), dict(limits_pct=dict(roll_ft=5., total_ft=7.)),
                        dict(requested_oat_c=20.), dict(script_sha256="a"*64), dict(restore_errors=["lock"])):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                self.build(**updates)
        self.args.out = Path("0007-KEWR-3150-isa")
        with self.assertRaises(ValueError):
            self.build()

    def test_only_weight_selects_pilot(self):
        row = dict(time=21., Q=.5, bank=.2, P=.3, R=.1, error_deg=.2, lateral_m=-.1,
                   pitch=0., kias=73., stick_pitch=.1)
        for w in (2600, 3150):
            p = takeoff.pilot_settings(w, "later", "whole")
            args = (row, 20., matrix.timing.CLIMB[w], .05, takeoff.SPEEDS[w]["crossing"], p["feed"], p["lift"])
            with matrix.setup(w):
                expected = (matrix.timing.commands(*args, profile="speed") if w == 2600
                            else matrix.rate.rate_command(*args, profile="moderate"))
                self.assertEqual(takeoff.pilot(*args), expected)
                with self.assertRaises(ValueError), matrix.setup(w):
                    self.fail("Nested pilots")
            self.assertIs(takeoff.pilot, matrix.timing.NORMAL)
        with self.assertRaises(RuntimeError), matrix.setup(3150):
            raise RuntimeError("interrupted flight")
        self.assertIs(takeoff.pilot, matrix.timing.NORMAL)


if __name__ == "__main__":
    unittest.main()
