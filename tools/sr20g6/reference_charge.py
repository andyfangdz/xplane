"""Compare the SR20 BAT 1 charge response to anonymous engine starts.

The recorder does not give alternator selection, starter current, cable
losses, battery history, or a direct indication of state of charge.
Use a sustained voltage rise and recharge as observable time markers.
Treat each continuous clock segment separately and report only aggregates.
"""
import argparse
from collections import Counter, defaultdict
import itertools
import json
from pathlib import Path

import numpy as np

import reference_garmin as g


FIELDS = ("rpm", "v1", "v2", "amps", "gs_kt", "oil_f", "oat_c")
TIMES = np.array([3, 6, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 300, 420, 600, 900, 1200, 1800, 2700])
# Earlier simulator start, just before the switch, at the first measured
# charging rate. Small differences from sampling one frame into charging.
SOC, RECENT_AH = .9785, .14


def starts(a):
    """Use measured signals only. The initial plateau may be brief."""
    if len(a) < 80:
        return
    regulated = (a.v1 >= 27.35) & (a.v1 <= 28.45) & (a.rpm > 600.)
    last = -1
    for k in np.flatnonzero(regulated & ~np.roll(regulated, 1)):
        if (k < 20 or k+60 > len(a) or not regulated[k:k+20].all()
                or not 0 <= a.gs_kt[k] <= 6.):
            continue
        lo = max(0, k-160)
        off = a[lo:k]
        idle = np.flatnonzero((off.rpm < 50.) & (off.v1 > 19.) & (off.v1 < 26.3) & (off.amps < -1.))
        if len(idle) < 6 or idle[-1]-idle[-6] != 5:
            continue
        before = off[idle[-6:]]
        if (not np.all(np.isfinite(before.v1+before.v2+before.amps)) or np.ptp(before.v1) > .75
                or not (a.amps[k] >= -6 and a.v2[k] > 19.)):
            continue
        zero = lo+idle[-1]
        rise = a[zero:k]
        if (zero <= last or not np.all(np.isfinite(rise.rpm+rise.v1+rise.amps+rise.gs_kt))
                or np.any(rise.rpm > 2000.) or np.any(np.abs(rise.gs_kt) > 8.) or np.any(rise.v1 >= 27.35)):
            continue
        firing = zero+np.flatnonzero(a.rpm[zero:k+1] >= 500.)[0]
        if k-firing > 40 or firing-zero > 20 or np.any(a.rpm[firing:k+20] < 350.):
            continue
        # Last discharge before the plateau. Clock uncertainty is at least a second.
        negative = np.flatnonzero((rise.amps < -.5) & (rise.v1 < 26.5))
        if not len(negative):
            continue
        start = zero+negative[-1]+1
        if not 6 <= k-start <= 13:
            continue
        warm = a[k:k+3601]
        cut = np.flatnonzero((warm.rpm < 550.) | (warm.v1 < 27.25) | (warm.v1 > 28.6)
                             | ~np.isfinite(warm.amps+warm.v1+warm.rpm))
        end = k+(int(cut[0]) if len(cut) else len(warm))
        if end-k < 20:
            continue
        last = k
        yield a[start-6:start-1], start-firing, a[start:end]


def eligible(prior, delay, trace):
    """Temperate, relatively cool starts with grounded, stable precharge."""
    if not (len(trace) > 120 and 3 <= delay <= 29 and len(prior) == 5):
        return False
    rpm, v, _, amps, _, oil, oat = [np.median(prior[key]) for key in FIELDS]
    return bool(10 <= oat <= 30 and 45 <= oil <= 90 and 600 < rpm < 1750
                and np.ptp(prior.v1) < 1.2 and v > 23.1 and -25 <= amps < 0
                and trace.amps[3] > 1. and (trace.amps[3:15] > 0.).all())


def current(trace):
    """Three-sample medians, never carry forward after the recording ends."""
    return np.array([np.median(trace.amps[i-1:i+2]) if i+2 <= len(trace) else np.nan for i in TIMES])


def original():
    """One-second steps of the earlier response with full alternator headroom."""
    value = np.empty(TIMES.max()+1)
    debt, fast = 11.*(1.-SOC), RECENT_AH
    for t in range(len(value)):
        value[t] = min(25., .33+2.5*debt+80.*fast)
        fast = max(0., fast-value[t]/3600.)
        debt = max(0., debt-.95*value[t]/3600.)
    return value[TIMES]


def response(fast_s, immediate_a, residual_a, slow_s):
    """Unrestricted charge at two relaxation rates with the old capacity term."""
    t = TIMES[:, None]
    rate = 2.5*.95/3600.

    def integral(seconds):
        return (np.exp(-t/seconds)-np.exp(-rate*t))/(rate-1./seconds)

    debt = ((11.*(1.-SOC)+.33/2.5)*np.exp(-rate*t)-.33/2.5
            - .95*(immediate_a*integral(fast_s)+residual_a*integral(slow_s))/3600.)
    return (.33+2.5*np.maximum(0., debt)+immediate_a*np.exp(-t/fast_s)
            + residual_a*np.exp(-t/slow_s))


def fit(target):
    """Select a common response using absolute current error, in small batches."""
    grid = itertools.product([10., 12., 14., 16., 18., 20., 24., 30.], [6., 7., 8., 9., 10., 11., 12.],
                             [1., 1.5, 1.8, 2., 2.2, 2.4, 2.6, 2.8, 3., 3.3],
                             [650., 800., 950., 1100., 1250., 1400., 1550., 1700., 2000.])
    keep = np.isfinite(target).sum(axis=0) >= 4
    if not keep.any():
        raise ValueError("Not enough independent starts")
    best = None
    while batch := list(itertools.islice(grid, 128)):
        predictions = response(*np.asarray(batch).T)
        error = np.nanmean(np.abs(target[:, keep, None]-predictions[None, keep, :]), axis=(0, 1))
        index = np.argmin(error)
        trial = (float(error[index]), batch[index])
        if best is None or trial < best:
            best = trial
    return best[1]


def score(target, candidate):
    diff = np.abs(target-candidate)
    return dict(n=int(np.isfinite(diff).sum()), mae=round(float(np.nanmean(diff)), 5),
                p95=round(float(np.nanpercentile(diff, 95)), 5))


def aggregate(rows):
    """Report identically selected readings on both sides of each comparison."""
    if not rows:
        raise ValueError("No measured starts")
    group = np.array([entry[0] for entry in rows])
    data = np.vstack([entry[1] for entry in rows])
    if len(np.unique(group)) < 2:
        raise ValueError("Need at least two independent systems to validate")
    params = fit(data)
    original_a = original()
    fitted_a = response(*params).ravel()
    folds = []
    for system in np.unique(group):
        test = group == system
        refit = fit(data[~test])
        folds.append(dict(n=int(test.sum()), fit=refit, baseline=score(data[test], original_a),
                          withheld=score(data[test], response(*refit).ravel())))
    summary = []
    for t, expected, old, model in zip(TIMES, data.T, original_a, fitted_a):
        obs = expected[np.isfinite(expected)]
        if not len(obs):
            continue
        summary.append(dict(seconds=int(t), n=len(obs), observed_a=np.percentile(obs, [10, 50, 90]).round(2).tolist(),
                            before_a=round(float(old), 3), fit_a=round(float(model), 3)))
    return dict(starts=len(rows), fit=params, baseline=score(data, original_a),
                fitted=score(data, fitted_a), folds=folds, windows=summary)


def analyze(roots):
    counts, coverage = Counter(), Counter()
    rows = []
    for key, samples in g.recordings(roots, counts, defaultdict(Counter), defaultdict(Counter)):
        coverage["files"] += 1
        coverage["seconds"] += len(samples)
        for run in g.continuous(samples):
            if len(run) < 80:
                continue
            a = np.rec.fromarrays([[r[k] for r in run] for k in FIELDS], names=FIELDS)
            for prior, delay, trace in starts(a):
                coverage["candidates"] += 1
                if eligible(prior, delay, trace):
                    rows.append((key, current(trace)))
    return dict(input=dict(counts), coverage=dict(coverage), calibration=aggregate(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report path")
    result = analyze(args.recordings)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    calibration = result["calibration"]
    print(result["coverage"], calibration["starts"], calibration["fit"],
          calibration["baseline"], calibration["fitted"])


if __name__ == "__main__":
    main()
