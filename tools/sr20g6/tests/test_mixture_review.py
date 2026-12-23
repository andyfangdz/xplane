"""Use ordinary flight values and synthetic EGTs to check the independent replay."""
import copy
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mixture_review as a


def fake():
    m = a.m
    start = dict(dict.fromkeys(m.REFS, 0.), shaft_pct=66., oil_f=190., rpm=2500., kias=128., rate=1., speed=1.,
                 fuel_kg_s=11.*m.t.KG/600., gph=11., mixture=.55, map_inhg=22.3,
                 pa_ft=6000., oat_c=3., throttle=.8, time=53., native_f=[1390.]*4,
                 egt_f=[1440.]*4, cht_f=[318.]*4, weight=1.)
    for sensor in ("egt", "cht"):
        start.update({f"{sensor}{i+1}_f": v for i, v in enumerate(start[sensor+"_f"])})
    target = start["mixture"]
    trace = []
    for n in range(1, 389):
        t = n*.25
        phase, cmd = m.command(start["mixture"], t, 30)
        trace.append(dict(start, mixture=target, time=start["time"]+t, phase=phase, commanded=cmd,
                          elapsed=t, interval=.25))
        target = cmd
    return dict(alt=6000, map=22.3, deep=False, seconds=30, version=139, trace=trace,
                status="observed", initial=dict(start, paused=1, speed=0),
                restored=dict(start, paused=1, speed=0, time=start["time"]+98),
                acf="Aircraft/SR20 G6 Field Trials/u139i/SR20_G6.acf",
                script_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())


class Review(unittest.TestCase):
    def test_complete(self):
        j = fake()
        out = a.summarize(j)
        self.assertEqual(out["max_difference_f"], 50.)
        self.assertEqual(out["limits"]["weight"], [1., 1.])
        self.assertEqual(out["native"]["peak_f"], [1390.]*4)
        self.assertEqual(out["indicated"]["end_drop_f"], [0.]*4)
        self.assertEqual(out["holds"]["lean"]["mixture"], round(.55*.905, 4))

    def test_guards_and_inputs(self):
        for key, value in (("speed", 0), ("paused", 1), ("rpm", 2050), ("interval", float("nan")), ("bank", 3.1),
                           ("shaft_pct", 47.), ("gph", 12.), ("phase", "unknown"), ("weight", -.1),
                           ("egt3_f", 1200), ("commanded", .3), ("mixture", .31)):
            data = fake()
            data["trace"][19][key] = value
            with self.subTest(key=key), self.assertRaises((RuntimeError, ValueError)):
                a.check(data)
        j = fake()
        for bad in (dict(j, trace=j["trace"][:-1]), dict(j, deep=True),
                    dict(j, script_sha256="wrong"), dict(j, status="failed"),
                    dict(j, restored=dict(j["restored"], throttle=.5))):
            with self.assertRaises(ValueError):
                a.check(bad)

    def test_display_replay_uses_raw_egt_only(self):
        j = fake()
        n = len(j["trace"])+1

        def run(cmd, input, **kw):
            rows = np.frombuffer(input, dtype="<f8").reshape(n, 15)
            self.assertEqual(rows[0, 10], 0.)
            self.assertTrue((rows[1:, 10] == .25).all())
            self.assertTrue((rows[:, 11:] == 1390.).all())
            self.assertFalse((rows == 1440.).any())
            return a.subprocess.CompletedProcess(cmd, 0, np.tile([.75, 1432., 1432., 1432., 1432.],
                                                                (n, 1)).astype("<f8").tobytes())
        with patch.object(a.subprocess, "run", side_effect=run):
            z = a.replay(j, Path(__file__))
        self.assertEqual(z["weight_difference"], .25)
        self.assertEqual(z["indicated_difference_f"], {"median": 8., "p95": 8., "maximum": 8.})
        self.assertEqual(z["predicted"]["end_drop_f"], [0.]*4)

    def test_missing_or_corrupt_replay_rejected(self):
        j = fake()
        for w, value in ((.5, float("nan")), (0., 0.), (-.1, 1400.), (1., 1430.)):
            n = len(j["trace"])+int(value != 1430.)
            data = np.tile([w, *[value]*4], (n, 1)).astype("<f8").tobytes()
            with patch.object(a.subprocess, "run", return_value=a.subprocess.CompletedProcess([], 0, data)):
                with self.assertRaises(ValueError):
                    a.replay(j, Path(__file__))

    def test_compare_same_inputs(self):
        j = fake()
        k = copy.deepcopy(j)
        for r in k["trace"]:
            r["shaft_pct"] += 2.
        res = a.compare(j, k)
        self.assertEqual(res["shaft_pct"]["p95"], 2.)
        self.assertEqual(res["rpm"]["maximum"], 0.)
        with self.assertRaises(ValueError):
            a.compare(j, dict(k, map=22.5))
