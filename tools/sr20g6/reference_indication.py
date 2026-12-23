"""Replay SR20 power indication using local GIFD recordings.

Build the sr20g6-core example named indication in release mode and supply
it as --program. Give one --recordings directory per private collection.
Requires NumPy for fitting. No raw recording fields are written to disk.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np

import reference_garmin as g


EXTRA = {"E1 %Pwr": ("pct", "%")}
FIELDS = ("rpm", "map_inhg", "pa_ft", "oat_c", "gph", "pct")
WIDTH = 9
LABELS = ("intercept", "rpm", "map", "rpm_map", "rpm2", "altitude", "oat", "oat_map",
          "oat_rpm", "flow")


def stable(values):
    """Separate nine-second windows of steady RPM, pressure and fuel flow."""
    n = len(values)//WIDTH
    if not n:
        return np.empty((0, 6))
    blocks = values[:n*WIDTH].reshape(n, WIDTH, 6)
    keep = ((np.ptp(blocks[:, :, 0], axis=1) < 50.)
            & (np.ptp(blocks[:, :, 1], axis=1) < .35)
            & (np.ptp(blocks[:, :, 4], axis=1) < .45))
    return np.median(blocks[keep], axis=1) if keep.any() else np.empty((0, 6))


def valid(x):
    n, m, h, t, f, pct = x.T
    return ((n > 700) & (n < 2720) & (m > 7) & (m < 31.6) & (h > -2000) & (h < 12500)
            & (t > -50) & (t < 55) & (f >= .6) & (f <= 23) & (pct >= 0) & (pct <= 140))


def design(x):
    n, m, h, t, f, _ = x.T
    n = (n-2500.)*.001
    m = m-20.
    t = (t-15.)*.01
    return np.array((np.ones_like(n), n, m, n*m, n*n, h*.001, t, t*m, t*n, f-11.))


def fit(features, target):
    """Ordinary regression followed by three robust weighted fits."""
    if len(target) < 10 or np.linalg.matrix_rank(features @ features.T) < 10:
        raise ValueError("Not enough independent operating conditions")
    weights = np.ones_like(target)
    for _ in range(4):
        weighted = features*weights
        coeff = np.linalg.solve(weighted @ features.T, weighted @ target)
        error = target-coeff @ features
        weights = .69/np.maximum(.69, np.abs(error))
    return coeff


def scores(predicted, measured):
    delta = predicted-measured
    error = np.abs(delta)
    digits = np.abs(np.rint(predicted)-measured)
    if not len(delta) or not np.isfinite(delta).all():
        raise ValueError("No valid prediction or observation")
    return dict(n=len(delta), mae=round(float(np.mean(error)), 5),
                bias=round(float(np.median(delta)), 5), p95=round(float(np.quantile(error, .95)), 5),
                maximum=round(float(np.max(error)), 5), exact=int((digits < .01).sum()),
                within_one=int((digits <= 1.01).sum()))


def replay(program, rows):
    """Six doubles per record. Send only five input channels and a relative step."""
    inputs = np.asarray(rows, dtype="<f8")
    if inputs.ndim != 2 or inputs.shape[1] != 6:
        raise ValueError("Expected five input columns and dt")
    result = subprocess.run([str(program.resolve(strict=True))], input=inputs.tobytes(),
                            stdout=subprocess.PIPE, check=True)
    if len(result.stdout) != len(inputs)*16:
        raise ValueError("Incomplete indicator replay")
    return np.frombuffer(result.stdout, dtype="<f8").reshape(-1, 2)


def calibration(program, values, unit, source):
    keep = valid(values)
    x, unit, source = values[keep], unit[keep], source[keep]
    channels, target = design(x), x[:, 5]
    # Censor floor observations during fitting only. Score them normally.
    fitted = target >= 1.
    devices = np.unique(unit)
    if len(devices) < 2:
        raise ValueError("Cross-validation needs at least two independent systems")
    folds = []
    for d in devices:
        training, withheld = fitted & (unit != d), unit == d
        coef = fit(channels[:, training], target[training])
        prediction = np.maximum(0., coef @ channels[:, withheld])
        folds.append(dict(files=len(np.unique(source[withheld])), training=int(training.sum()),
                          **scores(prediction, target[withheld])))
    coeff = fit(channels[:, fitted], target[fitted])
    matrix = x.copy()
    matrix[:, 5] = -1.
    raw, shown = replay(program, matrix).T
    fitted_value = np.maximum(0., np.round(coeff, 3) @ channels)
    used = np.isfinite(raw)
    if not np.allclose(raw[used], shown[used], rtol=0., atol=1e-9):
        raise ValueError("Startup does not take the first measurement")
    if not used.any():
        raise ValueError("No calibrated readings")
    by_speed = {}
    for lo, hi in ((700, 1700), (1700, 2400), (2400, 2600), (2600, 2720)):
        use = used & (x[:, 0] >= lo) & (x[:, 0] < hi)
        if use.any():
            by_speed[str(lo)] = scores(raw[use], target[use])
    return dict(windows=len(values), valid=len(x), files=len(np.unique(source)), systems=len(devices),
                floor_excluded_from_fit=int((~fitted).sum()), withheld=folds,
                fit={k: round(float(v), 6) for k, v in zip(LABELS, coeff)},
                max_difference_from_rounded_fit=round(float(np.max(abs(fitted_value[used]-raw[used]))), 9),
                fallback=int((~used).sum()), display=scores(raw[used], target[used]), by_rpm=by_speed)


def dynamics(program, blocks):
    """Replay contiguous one-second samples. Ignore times of day and navigation."""
    result, recovery = [], []
    for pairs in blocks:
        rows = np.vstack(pairs)
        values = rows[:, :6]
        predicted, shown = replay(program, rows[:, [0, 1, 2, 3, 4, 6]]).T
        usable = valid(values) & np.isfinite(predicted) & np.isfinite(shown)
        # Select a change by its inputs, never by its indication error.
        step = np.abs(np.diff(predicted, prepend=np.nan))
        use = (rows[:, 6] > 0) & usable & np.roll(usable, 1) & (step > 6.)
        result.append(np.stack((predicted[use], shown[use], values[use, 5]), axis=1))
        # Record the error after three quieter intervals as well. Require
        # a real clock sequence and a change below two points each second.
        settled = np.roll(use, 3)
        settled[:3] = False
        for i in range(3):
            settled &= np.roll((rows[:, 6] > 0) & usable & (step < 2.), i)
        recovery.append(np.stack((shown[settled], values[settled, 5]), axis=1))
    raw, meter, target = np.vstack(result).T
    settled, observed = np.vstack(recovery).T
    return dict(unfiltered=scores(raw, target), filtered=scores(meter, target),
                quiet_after_three=scores(settled, observed))


def chunks(recordings, windows, counts):
    current, length = [], 0
    for index, (unit, rows) in enumerate(recordings):
        counts["files"] += 1
        counts["seconds"] += len(rows)
        for run in g.continuous(rows):
            if len(run) < 2:
                continue
            values = np.array([[r[key] for key in FIELDS] for r in run], dtype=float)
            values[:, 5] *= 100.
            points = stable(values)
            if len(points):
                windows.append(np.column_stack((points, np.full(len(points), unit), np.full(len(points), index))))
            dt = np.ones(len(run))
            dt[0] = -1.
            current.append(np.column_stack((values, dt)))
            length += len(run)
            if length >= 360000:
                yield current
                length, current = 0, []
    if current:
        yield current


def analyze(program, roots):
    counts, totals = Counter(), Counter()
    recordings = g.recordings(roots, counts, defaultdict(Counter), defaultdict(Counter), extra=EXTRA)
    windows = []
    dynamic = dynamics(program, chunks(recordings, windows, totals))
    steady = np.vstack(windows)
    return dict(input=dict(counts), coverage=dict(totals), changes=dynamic,
                steady=calibration(program, steady[:, :6], steady[:, 6], steady[:, 7]),
                program_sha256=hashlib.sha256(program.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--recordings", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report path")
    result = analyze(args.program, args.recordings)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    print(result["coverage"], result["steady"]["display"], result["changes"])


if __name__ == "__main__":
    main()
