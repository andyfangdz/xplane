"""Check the cruise EGT display model against private SR20 data.

Build the release example exhaust. Supply --program and one --recordings
directory per collection. The four temperatures from the aircraft are
targets only. The compiled calculation receives engine and air inputs
and elapsed time. The output has aggregates and source digests only.

Optional --cruise and --native-hold compare the same model at actual
simulator inputs against matched cruise recordings. Use the original
matrix reviewer and its original pilot for earlier saved cruises.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np

import reference_egt_windows as windows


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(x):
    """Mass-flow proxy, normalized to 2500 RPM, 22.5 in Hg and 15 C."""
    return x[..., 0]*(2500./x[..., 1])*(22.5/x[..., 2])*((x[..., 3]+273.15)/288.15)


def actual(x):
    return x[..., 8:12]


def usable(x):
    return (np.isfinite(x[..., :12]).all(axis=-1) & (x[..., 7] > 138.)
            & (actual(x).min(axis=-1) > 950.) & (actual(x).max(axis=-1) < 1690.)
            & (x[..., 1] > 2420.) & (x[..., 1] < 2600.))


def eligible(x, changes=False):
    q = normalized(x)
    if changes:
        return (usable(x) & (q > 8.1) & (q < 15.5)).all(axis=1)
    return (usable(x) & (x[:, 7] > 140.) & (np.abs(x[:, 6]) < 400.)
            & (q > 9.1) & (q < 14.5))


def replay(program, x):
    """One hold per row or sequences at 1 Hz. Every first sample resets."""
    if x.ndim not in (2, 3) or x.shape[-1] < 5 or not np.isfinite(x[..., :5]).all():
        raise ValueError("Invalid cruise replay inputs")
    rows = np.empty((*x.shape[:-1], 6), dtype="<f8")
    rows[..., :5] = x[..., [1, 2, 4, 3, 0]]
    rows[..., 5] = -1.
    if x.ndim == 3:
        rows[:, 1:, 5] = 1.
    out = subprocess.run([program], input=rows.tobytes(), stdout=subprocess.PIPE, check=True)
    data = np.frombuffer(out.stdout, dtype="<f8")
    if data.size != rows.size//6*8 or not np.isfinite(data).all():
        raise ValueError("Missing or invalid exhaust result")
    data = data.reshape(*rows.shape[:-1], 8)
    return data[..., :4], data[..., 4:]


def center(v):
    return v-v.mean(axis=-1, keepdims=True)


def delta(v):
    """Compare changes from each cylinder's first four seconds."""
    return v[:, 4:]-v[:, :4].mean(axis=1, keepdims=True)


def metrics(error, ids):
    """First weight each file equally within its own recorder group."""
    if not len(ids) or len(error) != len(ids) or not np.isfinite(error).all():
        raise ValueError("Missing temperature observations")
    _, row, count = np.unique(ids, return_inverse=True, return_counts=True)
    w = 1./(len(count)*count[row])
    per = error.reshape(len(error), -1, 4)
    mean = per.mean(axis=-1)
    avg = lambda e: round(float(w @ e.reshape(len(ids), -1).mean(axis=1)), 4)
    return dict(files=len(count), samples=len(ids), bias_f=avg(per), mae_f=avg(abs(per)),
                mean_channel_mae_f=avg(abs(mean)), centered_mae_f=avg(abs(center(per))),
                per_channel_mae_f=[avg(abs(per[:, :, i])) for i in range(4)],
                p95_absolute_unweighted_f=round(float(np.percentile(abs(per), 95)), 4))


def independent(program, data, changes):
    values, labels = data
    valid = eligible(values, changes)
    selection = valid & (labels[:, 1] == 1)
    result = dict(total=len(values), valid=int(valid.sum()),
                  training=int((valid & (labels[:, 1] == 0)).sum()),
                  overlap=int((valid & (labels[:, 1] == -1)).sum()), later=int(selection.sum()),
                  groups={})
    if not selection.any():
        return result
    values, labels = values[selection], labels[selection]
    target = actual(values)
    steady, moving = replay(program, values)
    for group in np.unique(labels[:, 0]):
        at = labels[:, 0] == group
        ids = labels[at, 2]
        if changes:
            error = delta(moving[at])-delta(target[at])
            base = delta(steady[at])-delta(target[at])
            result["groups"][int(group)] = dict(response=metrics(error, ids), instant=metrics(base, ids))
        else:
            result["groups"][int(group)] = metrics(steady[at]-target[at], ids)
    return result


def simulation(paths, hold):
    """Validate native readings with the original pilot. Only C1 was
    sampled in the matrix. Label other columns as estimates, separately.
    """
    import cylinder_response
    import reference_power
    reference_power.cruise_points(paths)
    ratios = np.asarray(cylinder_response.reference(json.loads(hold.read_bytes())))
    if ratios.shape != (4,) or not np.isfinite(ratios).all() or ratios[0] != 1.:
        raise ValueError("Invalid native channel diagnostic")
    points = []
    digests = {}
    for path in paths:
        card = json.loads(path.read_bytes())
        name = path.parent.name.split("__")[0]
        if name in digests:
            raise ValueError("Repeated cruise case")
        digests[name] = digest(path)
        values = np.asarray([[r[k] for k in windows.COLUMNS[:7]]+[r["egt_c"]*1.8+32.]
                             for r in card["samples"]])
        if (not np.isfinite(values).all() or not (values[:, 7] > 900.).all()
                or not (values[:, 7] < 1700.).all()):
            raise ValueError("Missing first EGT channel")
        points.append(np.median(values, axis=0))
    return np.asarray(points), ratios, dict(cruise=digests, native_hold=digest(hold))


def matches(points, later, membership):
    """Nearest hold per flight and operating point within all five limits."""
    for i, p in enumerate(points):
        if not (2420. < p[1] < 2600. and 18. <= p[2] <= 26. and 1500. <= p[4] <= 8500.
                and 9.1 < normalized(p) < 14.5):
            continue
        diff = abs(later[:, :5]-p[:5]) / [.25, 50., .5, 7., 1000.]
        idx = np.flatnonzero((diff <= 1.).all(axis=1))
        if len(idx):
            order = idx[np.argsort((diff[idx]**2).sum(axis=1), kind="stable")]
            _, first = np.unique(membership[order, 2], return_index=True)
            for h in order[first]:
                yield i, h


def first_channel(error, ids):
    _, row, count = np.unique(ids, return_inverse=True, return_counts=True)
    w = 1./(len(count)*count[row])
    return dict(mae_f=round(float(w @ abs(error)), 4), bias_f=round(float(w @ error), 4))


def matched(program, data, points, ratios):
    x, r = data
    mask = eligible(x) & (r[:, 1] == 1)
    x, r = x[mask], r[mask]
    pairs = list(matches(points, x, r))
    if not pairs:
        raise ValueError("No matching cruise holds")
    pi, hi = np.asarray(pairs).T
    ids, remap = np.unique(pi, return_inverse=True)
    candidate = replay(program, points[ids])[0][remap]
    observed = actual(x[hi])
    c1 = points[pi, 7]
    native = c1[:, None]*ratios
    out = dict(pairs=len(pi), matched_cases=len(ids), groups={})
    for group in np.unique(r[hi, 0]):
        use = r[hi, 0] == group
        f = r[hi[use], 2]
        a, b = native[use]-observed[use], candidate[use]-observed[use]
        out["groups"][int(group)] = dict(cases=len(set(pi[use])),
                                         sampled_c1=first_channel(a[:, 0], f),
                                         estimated_native_four=metrics(a, f),
                                         predicted_c1=first_channel(b[:, 0], f),
                                         predicted_four=metrics(b, f))
    return out


def analyze(program, data, baseline=None):
    stats, blocks = data
    report = dict(coverage=stats, program_sha256=digest(program),
                  hold=independent(program, blocks["hold"], False),
                  drop=independent(program, blocks["drop"], True),
                  add=independent(program, blocks["add"], True))
    if not report["hold"]["later"]:
        raise ValueError("No later cruise sample")
    if baseline is not None:
        points, ratios, digests = baseline
        report["matched"] = matched(program, blocks["hold"], points, ratios)
        report["source_sha256"] = digests
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, action="append", required=True)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--cruise", type=Path, nargs="+")
    parser.add_argument("--native-hold", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report file")
    if bool(args.cruise) != bool(args.native_hold):
        parser.error("Supply complete cruise matrix and native hold together")
    baseline = simulation(args.cruise, args.native_hold) if args.cruise else None
    result = analyze(args.program, windows.collect(args.recordings), baseline)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    print(result["coverage"], {k: result[k]["later"] for k in ("hold", "drop", "add")})


if __name__ == "__main__":
    main()
