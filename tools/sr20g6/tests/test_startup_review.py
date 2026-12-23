"""A clean exit and good performance cannot erase a governor dropout."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import startup_review as sr


LOAD = sr.PREFIX + "Field Edition 1.38 loaded"
OK = sr.PREFIX + "Both overrides cleared at startup. Reacquired and verified at rest (t=1.532, dt=0.033)."
LOSS = sr.PREFIX + "Override readback lost (pitch=0, throttle=0, t=2.670, ground=1, speed=0.00)."
RESUME = sr.PREFIX + "The other writer let go of the throttle and propeller overrides. Governor resumed."


def fixture(root, name, *lines, dll="b"):
    root = Path(root) / name
    root.mkdir()
    base = "D:/Test/Aircraft/SR20 G6 Field Trials/r138h/"
    acf, plugin = base+"SR20_G6.acf", base+"plugins/SR20Field/64/win.xpl"
    log = [LOAD, f"Loaded: {plugin} (org.xplane.community.sr20g6.field).",
           name, *lines, "----- X-Plane has shut down -----"]
    (root/"Log.txt").write_text("\n".join(log))
    files = {"session": dict(aircraft=acf, source_hashes=[dict(path=acf, sha256="a"*64),
                                                         dict(path=plugin, sha256=dll*64)]),
             "quit": dict(clean=True, exited=True, forced_stop=False, identity_mismatch=False),
             "restoration": dict(restored=True, source_hashes_match=True, helpers_removed=True,
                                 exact_name_sets_verified=True),
             "protected-state-verification": dict(verified=True)}
    for k, data in files.items():
        (root / (k+".json")).write_text(json.dumps(data))
    return root


class StartupReview(unittest.TestCase):
    def test_sampled_conflict_counts_after_recovery_even_without_log_line(self):
        with TemporaryDirectory() as tmp:
            root = fixture(tmp, "a", OK)
            with self.assertRaises(FileNotFoundError):
                sr.review([root], require_samples=True)
            state = dict(ground=1, gs=.02, paused=0, active=1, pitch=1, throttle=1, coupled=1, conflict=0)
            rows = [dict(state, time=t) for t in (5.9, 6., 6.1, 6.2, 6.25)]
            path = root/"startup-sample.json"
            path.write_text(json.dumps(dict(ready=True, samples=rows)))
            self.assertEqual(sr.review([root], require_samples=True)["verified"], 1)
            rows[0].update(pitch=0, throttle=0, coupled=0, conflict=1)
            path.write_text(json.dumps(dict(ready=True, samples=rows)))
            result = sr.review([root])
            self.assertEqual((result["dispatches"], result["verified"], result["conflicts"]), (1, 0, ["a"]))
            report = result["sessions"][0]["dispatch"]
            self.assertEqual((report["conflict_samples"], report["incomplete_samples"]), (1, 1))
            self.assertEqual(report["healthy_s"], .25)

    def test_invalid_parked_state_and_short_recovery(self):
        state = dict(ground=1, gs=.02, paused=0, active=1, pitch=1, throttle=1, coupled=1, conflict=0)
        for change in (dict(time=6.4), dict(ground=0), dict(gs=.25), dict(gs=float("nan")),
                       dict(paused=1), dict(conflict=1), dict(throttle=0), dict(pitch=0)):
            rows = [dict(state, time=6.), dict(state, time=6.1) | change, dict(state, time=6.25)]
            with self.subTest(change=change), self.assertRaises(ValueError):
                sr.dispatch(json.dumps(dict(ready=True, samples=rows)).encode())

    def test_recovery_is_distinct_from_no_event(self):
        with TemporaryDirectory() as root:
            result = sr.review([fixture(root, "a"), fixture(root, "b", OK)])
            self.assertEqual((result["verified"], result["no_reset_observed"]), (1, 1))
            self.assertEqual(result["latest_verified_s"], 1.532)
            self.assertFalse(result["conflicts"])

    def test_resume_does_not_erase_a_loss(self):
        row = sr.events([LOAD, LOSS, RESUME], 138)
        self.assertEqual(row["losses"], [dict(t=2.67, pitch=0, throttle=0, ground=1, speed=0.)])
        self.assertEqual(row["status"], "conflict")

    def test_unexpected_loss_or_double_retry(self):
        for lines in ((OK, LOSS), (RESUME,), (OK, OK), (OK[:55],), (LOSS.replace("pitch=0", "pitch=1"),)):
            with self.subTest(lines=lines):
                self.assertEqual(sr.events([LOAD, *lines], 138)["status"], "conflict")

    def test_incomplete_logs_and_invalid_timing(self):
        for lines in ([], [OK, LOAD], [LOAD, LOAD], [LOAD.replace("1.38", "1.37")],
                      [LOAD, OK.replace("0.033", "0.000")]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                sr.events(lines, 138)

    def test_duplicate_and_mixed_evidence(self):
        with TemporaryDirectory() as root:
            a = fixture(root, "a", OK)
            b = fixture(root, "b", OK, dll="c")
            for paths in ([], [a, a], [a, b]):
                with self.subTest(paths=paths), self.assertRaises(ValueError):
                    sr.review(paths)

    def test_verify_condition_and_plugin_identity(self):
        with TemporaryDirectory() as root:
            for k in ("session.json", "quit.json", "restoration.json", "protected-state-verification.json"):
                path = fixture(root, k, OK)
                (path/k).write_text("{}")
                with self.subTest(key=k), self.assertRaises((ValueError, KeyError)):
                    sr.session(path)
            path = fixture(root, "other", OK)
            log = path/"Log.txt"
            log.write_text(log.read_text().replace("r138h", "r138b"))
            with self.assertRaises(ValueError):
                sr.session(path)


if __name__ == "__main__":
    unittest.main()
