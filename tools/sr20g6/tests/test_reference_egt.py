"""Replay and matching checks with synthetic cruise samples."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_egt as e


def cruise(n):
    return np.tile([11., 2500., 22.5, 15., 6000., 124., 0., 180.,
                    1410., 1430., 1422., 1448.], (n, 1))


class Replay(unittest.TestCase):
    def test_input_order_hides_targets_and_resets(self):
        a = cruise(6).reshape(2, 3, 12)
        a[:, :, 8:] = np.nan
        values = np.arange(48, dtype="<f8")
        with patch.object(e.subprocess, "run") as run:
            run.return_value.stdout = values.tobytes()
            target, response = e.replay("exhaust", a)
            r = np.frombuffer(run.call_args.kwargs["input"], dtype="<f8").reshape(2, 3, 6)
        np.testing.assert_equal(r[..., 5], [[-1, 1, 1], [-1, 1, 1]])
        np.testing.assert_equal(r[0, 0, :5], [2500, 22.5, 6000, 15, 11])
        np.testing.assert_equal(target[1, 2], [40, 41, 42, 43])
        np.testing.assert_equal(response[1, 2], [44, 45, 46, 47])

    def test_partial_and_nonfinite(self):
        with patch.object(e.subprocess, "run") as run:
            for n in (1, 8):
                run.return_value.stdout = np.full(n, np.nan, dtype="<f8").tobytes()
                with self.assertRaises(ValueError):
                    e.replay("exhaust", cruise(1))
            v = cruise(1)
            v[0, 1] = np.nan
            with self.assertRaises(ValueError):
                e.replay("exhaust", v)

    def test_all_channels_and_initial_condition(self):
        v = cruise(7)
        self.assertEqual(e.normalized(v[0]), 11.)
        v[0, 1] = 2700.
        v[1, 2] = 15.
        v[2, 7] = 120.
        v[3, 8] = np.nan
        v[4, 10] = 750.
        v[5, 6] = 600.
        np.testing.assert_equal(e.eligible(v), [False]*6+[True])
        self.assertFalse(e.eligible(v[None, ...], changes=True)[0])
        v = np.repeat(cruise(2)[:, None, :], 31, axis=1)
        v[1, 12, 11] = np.nan
        np.testing.assert_equal(e.eligible(v, True), [True, False])

    def test_equal_file_weight_and_channel_bias(self):
        a = np.zeros((5, 4))
        a[-1] = [4., 8., 12., 16.]
        m = e.metrics(a, np.array([1, 1, 1, 1, 5]))
        self.assertEqual((m["bias_f"], m["mae_f"], m["centered_mae_f"]), (5., 5., 2.))
        self.assertEqual(m["per_channel_mae_f"], [2., 4., 6., 8.])
        self.assertEqual(m["files"], 2)
        a[-1, 2] = np.inf
        with self.assertRaises(ValueError):
            e.metrics(a, np.arange(5))

    def test_dynamic_difference_removes_only_offset(self):
        a = np.repeat(cruise(4)[:, None, :], 31, axis=1)
        a[:, 4:, 8:] += 10.
        labels = np.array([[1, -1, 9], [1, 1, 8], [2, 0, 3], [1, 1, 11]])
        y = a[[1, 3], :, 8:]
        with patch.object(e, "replay", return_value=(y+25., y+50.)) as run:
            report = e.independent("exhaust", (a, labels), True)
            self.assertEqual(run.call_args.args[1].shape, (2, 31, 12))
        self.assertEqual((report["training"], report["overlap"], report["later"]), (1, 1, 2))
        self.assertEqual(report["groups"][1]["response"]["mae_f"], 0.)
        self.assertEqual(report["groups"][1]["instant"]["mae_f"], 0.)
        self.assertNotIn(2, report["groups"])

    def test_match_nearest_in_file_and_all_limits(self):
        candidates = cruise(5)
        candidates[:, 0] += [.18, .08, .25, .2501, .1]
        candidates[4, 3] += 7.01
        refs = np.array([[1, 1, i] for i in [0, 0, 1, 2, 3]])
        points = cruise(2)[:, :8]
        points[:, 7] = 1410.
        points[1, 1] = 2640.
        self.assertEqual(list(e.matches(points, candidates, refs)), [(0, 1), (0, 2)])
        refs[2, 1] = 0
        with patch.object(e, "replay", return_value=(cruise(1)[:, 8:]+1., None)):
            r = e.matched("exhaust", (candidates, refs), points, np.ones(4))
        self.assertEqual((r["matched_cases"], r["pairs"]), (1, 1))
        self.assertEqual(r["groups"][1]["sampled_c1"]["mae_f"], 0.)
        self.assertEqual(r["groups"][1]["predicted_four"]["mae_f"], 1.)
        self.assertGreater(r["groups"][1]["estimated_native_four"]["mae_f"], 1.)
