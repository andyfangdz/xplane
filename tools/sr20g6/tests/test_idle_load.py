"""Guard the idle/load experiment and the independent trace review."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import idle_load as m  # noqa: E402


def experiment():
    ratios = {m.sc.LOW: 1.326, m.sc.HIGH: 1.326}
    log = dict(restore_errors=[], starter_seen=True, idle={"stable": True}, thermal="hot", hot_reached=True,
               comparison=1.33, ratios_before=ratios, ratios_after=ratios.copy(), trace=[])
    for j, (ratio, lights) in enumerate(m.sequence(1.326, 1.33)):
        for i in range(160):
            s = dict.fromkeys(m.KEYS, 1.)
            s.update(phase=f"load_{j}", time=34*j+i/5, rpm=698 if lights else 740, low_ratio=ratio,
                     high_ratio=ratio, nav=lights, landing=lights, strobe=1, pitot=0, battery=[1, 1],
                     generators=[1, 1], avionics=1, key=3, throttle=0, pump=0, mixture=1, interruptions=0,
                     paused=0, path_override=0, running=1, coupled=1, active=1, gear=[1, 1, 1],
                     applied=1, groundspeed=0, drift_m=.01)
            log["trace"].append(s)
    return log


class LoadCheck(unittest.TestCase):
    def test_ratio_reversal_includes_original_pilot_configuration(self):
        self.assertEqual(m.sequence(1.326, None), [(1.326, True), (1.326, False), (1.326, True)])
        rows = m.review(experiment())
        self.assertEqual([s["rpm"] for s in rows], [698, 740, 740, 698, 698])
        self.assertEqual(rows[0], rows[-1])

    def test_stationary_configuration_is_required_throughout(self):
        for k in ("low_ratio", "high_ratio", "nav", "landing", "key", "pitot", "pump", "time",
                  "interruptions", "drift_m", "paused"):
            log = experiment()
            log["trace"][412][k] += 1.
            with self.assertRaises(ValueError):
                m.review(log)

    def test_ratio_restoration_required(self):
        log = experiment()
        log["ratios_after"][m.sc.LOW] = 1.33
        with self.assertRaises(ValueError):
            m.review(log)


if __name__ == "__main__":
    unittest.main()
