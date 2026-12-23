from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import restart_sequence as retry


def crank(running=False):
    return [dict(time=.2*i, field_rpm=0 if i==0 else 1000 if running else 0,
                 starter=0<i<11, crank_s=min(2., .2*i), running=i>1 and running,
                 starter_cooldown_s=0., version=139, active=True, gear=[1,1,1], applied=1.,
                 speed=1, rate=1, paused=0, replay=0, start_caught=i>1 and running,
                 oil_psi=50. if running else 0., oil_f=170., warm_film=.2, warm_charge=.2 if i else 0.,
                 intake_fuel=.2, wet_reserve=False, flooded=False, underprimed=False, failure=0,
                 mixture=1. if running and i>2 else 0., rpm=1000 if running and i>1 else 0,
                 start_factor=1., start_weak_s=0., start_weak_peak=0., shaft_pct=0.,
                 parked=not running, prime_s=0., egt1_f=100., egt2_f=102., egt3_f=98., egt4_f=100.) for i in range(16)]


class Sequence(unittest.TestCase):
    def test_starter_is_not_a_success(self):
        rows = crank()
        rows[4].update(running=True, start_factor=.06, wet_reserve=True, flooded=True, egt3_f=130.)
        rows[5].update(running=True, start_factor=1.)  # queried across the release boundary
        for row in rows[4:]:
            row.update(start_weak_peak=.06, start_weak_s=.2)
        v = retry.summarize_attempt(rows)
        self.assertTrue(v["fired"] and v["wet"] and v["flooded"] and v["stopped"])
        self.assertFalse(v["caught"] or v["sustained"])
        self.assertEqual(v["weak_factor"], .06)
        self.assertEqual(v["weak_s"], .2)
        self.assertEqual(v["peak_egt_rise_f"], 8.)
        self.assertEqual(v["queried_factor"], 1.)
        self.assertAlmostEqual(v["release_s"], 2.2)

    def test_detect_transient_and_sustained_firing(self):
        rows = crank(True)
        self.assertTrue(retry.summarize_attempt(rows)["sustained"])
        rows[-1].update(running=False, rpm=0, field_rpm=0., parked=True)
        v = retry.summarize_attempt(rows)
        self.assertTrue(v["stopped"] and v["caught"])
        self.assertFalse(v["sustained"])

    def test_missing_evidence_or_bad_clock(self):
        for changes in (dict(egt1_f=float("nan")), dict(replay=True),dict(gear=[1,0,1]),dict(rate=4),dict(paused=1),
                        dict(time=10.),dict(crank_s=11.)):
            rows = crank()
            rows[7].update(changes)
            with self.assertRaises(RuntimeError):
                retry.summarize_attempt(rows)
        rows = crank()
        rows[0]["starter_cooldown_s"] = 15.
        with self.assertRaises(RuntimeError):
            retry.summarize_attempt(rows)
        with self.assertRaises(RuntimeError):
            retry.summarize_attempt(crank()[:5])
