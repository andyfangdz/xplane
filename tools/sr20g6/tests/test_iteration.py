"""Offline queue checks. Never start a simulator or touch installed packages."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import iteration
import standby


class Iteration(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.name = f"r{iteration.VERSION}b"
        self.folder = self.root / "Aircraft/SR20 G6 Field Trials" / self.name
        files = {}
        for name in ("SR20_G6.acf", "plugins/SR20Field/64/win.xpl"):
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
            files[name] = hashlib.sha256(name.encode()).hexdigest()
        (self.folder / "field-build.json").write_text(json.dumps(dict(files=files, baseline=False)))
        self.args = SimpleNamespace(mode="queue", queue=self.root / "queue", xp=self.root, first=1,
                                    port=8097, field="KEWR", weight=2600, pilot="revised",
                                    trials=[self.name], rate=4, oat=None, light_rotation="standard",
                                    interpolate_cue=False)

    def test_verified_job_uses_its_own_trial(self):
        self.args.light_rotation = "whole"
        with self.assertRaisesRegex(ValueError, "later pilot"):
            iteration.enqueue(self.args)
        self.args.pilot = "later"
        stem, = iteration.enqueue(self.args)["queued"]
        cmd = standby.command(self.args.queue / (stem+".json"), "run", 0)
        self.assertEqual(cmd[cmd.index("--screen")+1], "4")
        self.assertEqual(cmd[cmd.index("--light-rotation")+1], "whole")
        self.assertEqual(cmd[cmd.index("--acf")+1], f"Aircraft/SR20 G6 Field Trials/{self.name}/SR20_G6.acf")
        self.assertEqual(cmd[cmd.index("--out")+1], "run/"+stem)
        with self.assertRaises(ValueError):
            iteration.enqueue(self.args)

    def test_validate_all_before_publishing(self):
        self.args.trials.append("../"+self.name)
        with self.assertRaises(ValueError):
            iteration.enqueue(self.args)
        self.assertFalse(self.args.queue.exists())
        (self.folder / "SR20_G6.acf").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            iteration.enqueue(self.args)
        self.assertFalse(self.args.queue.exists())

    def test_normal_verification_schedule(self):
        self.args.mode = "verify"
        self.args.trial = self.name
        self.args.pilot = "later"
        self.args.brake_profile = "gradual"
        self.args.interpolate_cue = True
        self.args.light_rotation = "whole"
        self.args.fields = ["KEWR", "KCDW"]
        names = iteration.enqueue(self.args)["queued"]
        self.assertEqual(len(names), 20)
        self.assertEqual(len(list(iteration.verification_cases(["KCDW"], "original"))), 8)
        jobs = [json.loads((self.args.queue/(n+".json")).read_bytes()) for n in names]
        self.assertTrue(all("--screen" not in j and j[j.index("--pilot")+1] == "later" for j in jobs))
        self.assertEqual(sum("--maximum" in j for j in jobs), 8)
        self.assertEqual(sum("gradual" in j for j in jobs), 8)
        self.assertEqual(sum("whole" in j for j in jobs), 12)
        self.assertEqual(sum("--interpolate-cue" in j for j in jobs), 12)
        self.assertEqual(sum("--oat" in j for j in jobs), 14)
        self.assertTrue(all("KEWR" in j and j[0] == "takeoff.py" for j in jobs[:4]))
        self.args.fields = ["KMMU"]
        self.args.brake_profile = "standard"
        with self.assertRaisesRegex(ValueError, "already used"):
            iteration.enqueue(self.args)

    def test_clock_comparison_excludes_accelerated_roll(self):
        rows = [dict(kias=v, time=t, wall_s=w) for v, t, w in ((15, 0, 0), (50, 8, 2), (70, 20, 12))]
        self.assertAlmostEqual(iteration.rotation_rate(dict(trace=rows)), 1.2)
        rows[-1]["wall_s"] = 2
        with self.assertRaises(ValueError):
            iteration.rotation_rate(dict(trace=rows))

    def test_active_takeoff_placeholder_requires_runner_marker(self):
        run = self.root/"runs"
        flight = run/"001-test"
        flight.mkdir(parents=True)
        (flight/"takeoff.json").touch()
        self.args.queue.mkdir()
        marker = self.args.queue/(flight.name+".running")
        marker.touch()
        with self.assertRaisesRegex(ValueError, "No completed"):
            iteration.report(run, None, self.args.queue)
        marker.rename(marker.with_suffix(".done"))
        with self.assertRaises(json.JSONDecodeError):
            iteration.report(run, None, self.args.queue)
