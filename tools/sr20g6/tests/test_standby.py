"""Offline checks for the standby step and the stale-catalog guard."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import standby  # noqa: E402
import trial  # noqa: E402


class Standby(unittest.TestCase):
    def observe(self, frames):
        class API:
            def refresh_catalogs(self): pass
            def require_datarefs(self, names): pass

            def get_batch(self, names):
                time, delta = next(frames)
                row = dict.fromkeys(names, 1)
                row.update({trial.REFS["time"]: time, trial.PAUSED: 0,
                            trial.MOD+"conflict": 0, trial.POS+"groundspeed": .02})
                row.update(delta)
                return row

        samples = []
        with patch.object(standby.time, "sleep"):
            self.assertTrue(standby.observe_startup(API(), samples, self.queued([]).parent/"stop"))
        return samples

    def test_wait_for_initial_idle_and_keep_interruption(self):
        frames = iter([(2., {}), (5.8, {}), (6.2, {trial.MOD+"conflict": 1}),
                       (6.25, {}), (6.4, {}), (6.5, {})])
        samples = self.observe(frames)
        self.assertEqual(samples[-1]["time"], 6.5)
        self.assertEqual(samples[2]["conflict"], 1)

    def test_no_flight_change_or_motion_before_dispatch(self):
        for obs in ((2., {}), (7., {trial.POS+"groundspeed": .3}),
                    (7., {"sim/flightmodel/failures/onground_any": 0}), (float("nan"), {})):
            with self.subTest(obs=obs), self.assertRaises(ValueError):
                self.observe(iter([(6., {}), obs]))

    def queued(self, value):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = folder / "01.running"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_battery_and_warmup_sessions_reserve_the_long_holds(self):
        def seconds(*args):
            return standby.reserve_seconds([self.queued(list(args))])
        self.assertGreater(seconds("engine_cycle.py"), 1800)
        self.assertGreater(seconds("restart_sequence.py", "cold_dry"), 250)
        self.assertGreater(seconds("restart_sequence.py", "hot_wet"), 900)
        self.assertGreater(seconds("engine_ground.py", "deposits"), 1500)
        self.assertGreater(seconds("engine_ground.py", "mixture"), 800)
        self.assertGreater(seconds("main_battery.py"), 2020)
        self.assertLess(seconds("main_battery.py", "--preview"), 300)
        self.assertGreater(seconds("power_loss_card.py", "reserve"), 2040)
        self.assertLess(seconds("power_loss_card.py", "air"), 300)
        start = ("start_card.py", "--warmup")
        self.assertGreater(seconds(*start), 180)
        self.assertGreater(seconds(*start, "--hot-hold"), 500)
        self.assertGreaterEqual(seconds(*start, "--heated-restart"), 1000)
        self.assertGreater(seconds(*start, "--hot-hold", "--hot-mixture"), 660)

    def test_long_exercises_keep_the_entry_and_observation_together(self):
        entry = self.queued(["systems_entry.py"])
        heading = self.queued(["afcs_lateral.py", "--mode", "heading"])
        roll = self.queued(["afcs_lateral.py", "--mode", "roll"])
        loc = self.queued(["afcs_ils.py", "--capture"])
        vs = self.queued(["afcs_usp.py", "--mode", "vs", "--follow"])
        self.assertGreater(standby.reserve_seconds([heading]), 600)
        self.assertLess(standby.reserve_seconds([roll]), standby.reserve_seconds([heading]))
        for item in (heading, loc, vs):
            with self.subTest(item=item):
                self.assertGreater(standby.reserve_seconds([entry, item]), standby.reserve_seconds([item]))
        self.assertEqual(standby.reserve_seconds([self.queued(["matrix.py"])]), 120)
        for labels, n in [([], 140), (["--slow"], 220)]:
            assist = self.queued(["lean_check.py", *labels])
            self.assertEqual(standby.reserve_seconds([assist]), n)
            self.assertEqual(standby.reserve_seconds([self.queued(["trial.py"]), assist]), 150+n)
        curve = self.queued(["mixture_response.py", "--seconds", "60"])
        self.assertEqual(standby.reserve_seconds([curve]), 300)
        self.assertEqual(standby.reserve_seconds([self.queued(["trial.py"]), curve]), 450)

    def test_short_session_defers_both_jobs_without_claiming_them(self):
        path = self.queued(["systems_entry.py"])
        start = path.with_name("01.json")
        path.rename(start)
        case = start.with_name("02.json")
        case.write_text(json.dumps(["afcs_usp.py", "--mode", "vs"]), encoding="utf8")
        args = ["standby.py", "--dir", str(path.parent), "--run", "test", "--deadline", "1200"]
        with patch.object(sys, "argv", args), patch.object(standby.time, "time", return_value=1000.), \
                patch.object(standby.subprocess, "run") as execute:
            self.assertEqual(standby.main(), 0)
            execute.assert_not_called()
            self.assertTrue(start.is_file() and case.is_file())
            self.assertFalse(path.exists())

    def test_command_fills_the_session_tokens(self):
        argv = standby.command(self.queued(["matrix.py", "run", "--out", "{run}/a", "--deadline", "{deadline}"]),
                               "D:/run", 1234)
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(Path(argv[1]), HERE.parent / "matrix.py")
        self.assertEqual(argv[2:], ["run", "--out", "D:/run/a", "--deadline", "1234"])

    def test_only_scripts_of_this_folder_run(self):
        for bad in (["../flight-test-harness/Run-XPlaneTest.ps1"], ["tests/contract.py"], ["poh/cruise.csv"],
                    ["missing.py"], [str(HERE / "test_trial.py")], "matrix.py", [], ["matrix.py", 3]):
            with self.assertRaises(ValueError, msg=bad):
                standby.command(self.queued(bad), "run", 0)

    def test_low_memory_keeps_unclaimed_cards(self):
        path = self.queued(["trial.py"]).with_suffix(".json")
        path.with_suffix(".running").rename(path)
        args = ["standby.py", "--dir", str(path.parent), "--run", "run", "--deadline", "4102444800",
                "--check-memory"]
        for reading in ((11.9, 30), (35, 5.9), OSError("offline")):
            with patch.object(sys, "argv", args), patch.object(standby, "memory_reserve_gib", side_effect=[reading]), \
                    patch.object(standby.subprocess, "run") as execute:
                self.assertEqual(standby.main(), 4)
                execute.assert_not_called()
                self.assertTrue(path.is_file())

    @unittest.skipUnless(sys.platform == "win32", "Windows performance counters")
    def test_windows_memory_reserves(self):
        commit, physical = standby.memory_reserve_gib()
        self.assertGreaterEqual(commit, 0)
        self.assertGreater(physical, 0)

    def test_answering_follows_the_listener(self):
        import socket
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            port = server.getsockname()[1]
            self.assertTrue(standby.answering(port, tries=1))
        self.assertFalse(standby.answering(port, tries=2, wait=0.))

    def test_name_does_not_shadow_the_standard_library(self):
        # A script named after a standard module breaks every tool beside it.
        import sys as system
        names = {p.stem for p in HERE.parent.glob("*.py")}
        self.assertFalse(names & set(system.stdlib_module_names), names & set(system.stdlib_module_names))


class Catalog(unittest.TestCase):
    def test_live_skips_ids_of_an_unloaded_plugin(self):
        class Api:
            datarefs = {"a": 1, "stale": 2, "b": 3}

            def get_raw(self, name):
                if name == "stale":
                    raise trial.XPlaneApiError('HTTP 404 GET /datarefs/2/value: {"error_code":"invalid_dataref_id"}')
                return 1.0

        self.assertEqual(trial.live(Api(), ["a", "stale", "absent", "b"]), ["a", "b"])

    def test_live_keeps_other_failures(self):
        class Api:
            datarefs = {"a": 1}

            def get_raw(self, name):
                raise trial.XPlaneApiError("HTTP 500")

        with self.assertRaises(trial.XPlaneApiError):
            trial.live(Api(), ["a"])


if __name__ == "__main__":
    unittest.main()
