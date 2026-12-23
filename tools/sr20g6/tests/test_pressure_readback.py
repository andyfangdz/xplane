"""Synthetic observations for the optional MAP channels."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pressure_readback as pr


def example():
    acf = "Aircraft/SR20 G6 Field Trials/r138k/SR20_G6.acf"
    request = pr.idle.sc.ground.request(acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    trace = []
    for phase in pr.PERIODS:
        run = phase != "cold"
        active = phase in ("both_right", "recovery")
        mp = 20 if active else 9 if run else 29
        for i in range(28):
            trace.append(dict(time=len(trace)*.25, phase=phase, key=3 if run else 0, gear=[1, 1, 1],
                              starter=0, running=run, coupled=run, mixture=1, paused=0, active=1,
                              path_override=0, groundspeed=0, oil_f=110, ambient_pa=101325,
                              rpm=2200 if active else 720 if run else 0, pressure_alt_ft=0,
                              map_inhg=mp, field_map_inhg=mp, gauge_map_inhg=mp+.2))
    return dict(request=request, acf=acf, status="diagnostic_only", version=138, thermal="cold",
                comparison=None, trace=trace, summary=[],
                sample_refs=dict(pr.idle.PRESSURE, map_inhg=pr.idle.t.REFS["map_inhg"]))


@patch.object(pr.idle, "review", return_value=[])
class PressureTrace(unittest.TestCase):
    def test_separate_sensor_and_engine(self, review):
        data = pr.review(example())
        self.assertEqual(list(data), list(pr.PERIODS))
        self.assertAlmostEqual(data["cold"]["residual"], -.92126)
        self.assertAlmostEqual(data["cold"]["pa_error"], 0)
        self.assertAlmostEqual(data["idle"]["field_error"], 0)
        self.assertAlmostEqual(data["load_2"]["gauge_error"], .2)
        review.assert_called_once()

    def test_reject_incomplete_or_wrong_source(self, review):
        for key in pr.idle.PRESSURE:
            log = example()
            log["sample_refs"][key] = "unrelated"
            with self.assertRaises(ValueError):
                pr.review(log)
        for key, value in (("ambient_pa", 29), ("pressure_alt_ft", float("nan")), ("gear", [0, 1, 1]),
                           ("starter", 1), ("rpm", 10), ("time", 2000)):
            log = example()
            log["trace"][26][key] = value
            with self.assertRaises(ValueError):
                pr.review(log)

    def test_reject_moving_or_wrong_rpm(self, review):
        for key, value in (("running", 0), ("groundspeed", 2), ("key", 1), ("rpm", 2200)):
            log = example()
            log["trace"][-1][key] = value
            with self.assertRaises(ValueError):
                pr.review(log)
        with self.assertRaises(ValueError):
            pr.review(dict(example(), trace=[]))


if __name__ == "__main__":
    unittest.main()
