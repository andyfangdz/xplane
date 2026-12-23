"""Image identity, position and restoration for the separate climate view."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import climate_view as v


class ClimateViews(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        base = dict(zip(v.CAMERA, (.1, .2, .3, 0., -1., 0., 1), strict=True))
        acf = "Aircraft/SR20 G6 Field Trials/r138s/SR20_G6.acf"
        still = dict.fromkeys(v.READS, 0)
        still.update(ground=1, paused=1, version=138)
        self.log = dict(status="captured", version=138, acf=acf, request=v.e.scene(acf, False),
                        errors=[], before=base, after=dict(base), stationary=still, poses={}, captures={},
                        script_sha256=v.checksum(Path(v.__file__)))
        for name in v.VIEWS:
            file = self.folder/(name+".png")
            file.write_bytes(name.encode())
            self.log["poses"][name] = v.pose(base, name) | still
            state = {v.t.PAUSED: 1, v.capture.VIEW+"view_is_external": 0}
            self.log["captures"][name] = dict(sha256=v.checksum(file), readback=state)

    def test_poses_and_changed_image(self):
        v.review(self.log, self.folder)
        a, b = [self.log["poses"][k] for k in ("front", "hotspots")]
        self.assertEqual([k for k in a if a[k] != b[k]], [v.SPOTS])
        (self.folder/"front.png").write_bytes(b"other")
        with self.assertRaises(ValueError):
            v.review(self.log, self.folder)

    def test_stationary_pilot_and_correct_aircraft_required(self):
        for key, bad in dict(ground=0, paused=0, speed=.25, external=1, version=137,
                             running=1, path_override=1).items():
            with self.assertRaises(ValueError):
                v.review(self.log | dict(stationary=self.log["stationary"] | {key: bad}), self.folder)
        for field, bad in (("acf", v.t.PATH), ("version", 137), ("errors", ["failed"]),
                           ("status", "incomplete"), ("script_sha256", "changed")):
            with self.assertRaises(ValueError):
                v.review(self.log | {field: bad}, self.folder)

    def test_check_camera_placement_and_return(self):
        for data in (self.log["poses"]["left"], self.log["after"]):
            for k in v.CAMERA:
                data[k] += .02
                with self.assertRaises(ValueError):
                    v.review(self.log, self.folder)
                data[k] -= .02
            v.review(self.log, self.folder)


if __name__ == "__main__":
    unittest.main()
