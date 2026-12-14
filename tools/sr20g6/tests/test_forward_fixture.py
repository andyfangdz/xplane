"""Offline checks for the isolated virtual ballast fixture."""
from decimal import Decimal
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import forward_fixture as fixture
import stalls


class ForwardFixture(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "source"
        self.out = self.root / "diagnostic"
        acf = self.source / fixture.ACF
        plugin = self.source / fixture.PLUGIN
        plugin.parent.mkdir(parents=True)
        plugin.write_bytes(b"synthetic")
        fields = {"ICAO": "SR20", "name": "Cirrus SR20 G6 Field Edition", "m_max": 3150,
                  "m_empty": 2184, "m_fuel_max_tot": 336, "cgZ": "0.181666667",
                  "fixed_ref/0,2": "0.333333333", "fixed_ref/1,2": "3.375000000"}
        for i in (0, 1):
            fields[f"tank_xyz/{i},2"] = fields[f"tank_xyz_full/{i},2"] = "1.283333333"
            fields[f"tank_rat/{i}"] = "0.500000000"
        self.data = b"I\r\n1200 Version\r\nACF\r\n" + b"".join(
            f"P acf/_{name} {value}\r\n".encode() for name, value in fields.items())
        acf.write_bytes(self.data)
        manifest = dict(baseline=False, files={fixture.ACF: fixture.digest(acf),
                                               fixture.PLUGIN: fixture.digest(plugin)})
        (self.source / fixture.MANIFEST).write_text(json.dumps(manifest), encoding="utf8")
        (self.source / "unlisted-state.ini").write_text("state", encoding="ascii")

    def test_verified_duplicate_and_loading(self):
        fixture.build(self.source, self.out)
        stage = self.out / "stage"
        audit = json.loads((self.out / fixture.AUDIT).read_text(encoding="utf8"))
        self.assertTrue(audit["diagnostic_only"])
        self.assertEqual((self.source / fixture.ACF).read_bytes(), self.data)
        self.assertEqual((stage / fixture.ACF).read_bytes(), self.data.replace(b"0.333333333", b"-2.960525002"))
        self.assertFalse((stage / "unlisted-state.ini").exists())
        self.assertEqual(audit["original_sha256"], fixture.digest(self.source / fixture.ACF))
        self.assertEqual(audit["fixture_sha256"], fixture.digest(stage / fixture.ACF))
        for name in (fixture.PLUGIN, fixture.MANIFEST):
            self.assertEqual(audit["stage_sha256"][name], fixture.digest(self.source / name))
        self.assertEqual(audit["total_lb"], 3150)
        self.assertEqual([fixture.MASSES[k] for k in ("front", "rear")], stalls.STATIONS["fwd"])
        fs = float(audit["after"]["fs_in"])
        self.assertAlmostEqual(fs, stalls.FS["fwd"], places=8)
        self.assertAlmostEqual((fs - stalls.EMPTY_FS) * .0254, -.014732, places=8)
        self.assertEqual(Decimal(audit["after"]["moment_lb_in"]), Decimal("444464.999997792"))
        with self.assertRaises(FileExistsError):
            fixture.build(self.source, self.out)

    def test_reject_other_changes(self):
        modified = fixture.prepare(self.data)
        for bad in (modified + b"X", modified.replace(b"\r\n", b"\n"),
                    modified.replace(b"3.375000000", b"3.675000000"), self.data):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                fixture.verify_arm(self.data, bad)
        for bad in (modified, self.data + b"P acf/_fixed_ref/0,2 0.333333333\r\n",
                    self.data.replace(b"2184", b"2200"), self.data.replace(b"SR20", b"SR22")):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                fixture.prepare(bad)

    def test_reject_installed_and_nested_paths(self):
        for path in (self.source / "nested", self.root / "Aircraft" / "test"):
            with self.assertRaises(ValueError):
                fixture.build(self.source, path)
            self.assertFalse(path.exists())
        (self.source / fixture.PLUGIN).write_bytes(b"modified")
        with self.assertRaises(ValueError):
            fixture.build(self.source, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
