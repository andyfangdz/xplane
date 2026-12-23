"""Compare the indicated and native probes on a sustained low-altitude departure.

Recordings contain no throttle or mixture position. Match weather, elevation,
fuel, speed and sustained power. Report the entire sample and a second,
cooler-head subset. Neither sample uses exhaust temperature for matching.
Only aggregated temperatures and counts leave the recording reader.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_cycle
import reference_garmin as reader
import reference_ground_mixture as ground
import reference_start_thermal as thermal


SECONDS = np.arange(166)
SCORE = slice(25, 146)
INSTALLED = np.array([1336.28, -68.75, -33.46, 1.45, 23.12, 4.94])


def climbs(section):
    """First sample at 1,800 RPM, with a low-speed lead-in and sustained departure."""
    if len(section) < 188:
        return
    rpm = np.array([r["rpm"] for r in section])
    for i in np.flatnonzero((rpm[1:] >= 1800.) & (rpm[:-1] < 1800.))+1:
        if (i < 7 or i+181 > len(section) or rpm[i:i+8].max() < 2540.
                or section[i-2]["gs_kt"] > 15.):
            continue
        x = np.array([[r[k] for k in ground.KEYS] for r in section[i-7:i+181]], dtype=float)
        if (np.isfinite(x).all() and x[:5, 0].max() < 1500. and x[0, 3] > 85.
                and -500. < x[0, 5] < 3500. and x[:6, 14].max() < 14. and x[:6, 15].max() < 40.
                and x[7, 14] < 22. and x[:, 0].min() > 450. and x[14:25, 0].min() > 2500.
                and x[14:25, 2].min() > 24. and x[14:25, 1].min() > 15.
                and x[35:55, 15].min() > 60. and x[25:95, 0].min() > 2400.
                and x[30:90, 15].max() > 80. and x[95, 5]-x[0, 5] > 250.
                and x[:, 6:14].min() > 0. and x[:, 6:10].max() < 1690. and x[:, 10:14].max() < 480.):
            yield x


def collect(roots):
    files = 0
    ids, traces = [], []
    for files, (device, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        for section in reader.continuous(rows):
            for x in climbs(section):
                ids.append((files, device))
                traces.append(x)
    if not traces:
        raise ValueError("No continuous departures in these recordings")
    return files, np.array(ids), np.stack(traces)


def choose(ids, mask):
    i = np.flatnonzero(mask)
    return i[np.unique(ids[i, 0], return_index=True)[1]]


def powered(x):
    return ((x[:, :, 0].min(1) > 2500.) & (x[:, :, 2].min(1) > 24.) & (x[:, :, 1].min(1) > 14.))


def features(x):
    rpm, flow, mp, _, oat, alt = x[:, :6].T
    charge = flow*2500./rpm*22.5/mp*((oat+273.15)/288.15)-14.
    pressure = mp - 29.92*(1.-6.87535e-6*alt)**5.2561
    return np.column_stack([np.ones(len(rpm)), charge, pressure, oat-20., (rpm-2660.)/100., charge**2])


def calibration(ids, x):
    # One sustained departure per file. Fit five disjoint intervals.
    pick = choose(ids, powered(x[:, 29:148]))
    v = np.median(x[pick, 62:127], axis=1)
    b = features(v)[:, 1]
    pick = pick[((b >= -1.5) & (b <= 2.) & (v[:, 2] > 25.) & (v[:, 2] < 31.)
                 & (v[:, 0] > 2550.) & (v[:, 0] < 2750.) & (abs(v[:, 4]-16.) < 21.)
                 & (v[:, 15] > 72.) & (v[:, 15] < 140.))]
    train = ids[pick, 0] % 2 == 0
    if min(train.sum(), (~train).sum()) < 10:
        raise ValueError("Not enough calibration and check flights")
    blocks = np.stack([np.median(x[pick, i:i+20], axis=1) for i in range(47, 128, 20)], axis=1)
    design = features(blocks.reshape(-1, x.shape[-1]))
    actual = blocks[:, :, 6:10].mean(2)
    a, y = design[np.repeat(train, 5)], actual[train].flatten()
    weights = np.ones(len(y))
    for _ in range(10):
        coefficients = np.linalg.lstsq(a*weights[:, None], y*weights, rcond=None)[0]
        weights = np.sqrt(20./np.maximum(20., abs(a@coefficients-y)))
    # The installed formula rounds and bounds the inputs.
    bounded = design.copy()
    bounded[:, 1:5] = np.clip(bounded[:, 1:5], [-1.5, -1.5, -20., -1.1], [1.8, .24, 12., .4])
    bounded[:, 5] = bounded[:, 1]**2
    err = (bounded@INSTALLED).reshape(-1, 5)-actual
    original = (design@coefficients).reshape(-1, 5)-actual

    def report(mask):
        return dict(files=int(mask.sum()), mean_f=round(float(err[mask].mean()), 2),
                    mae_f=round(float(abs(err[mask]).mean()), 2),
                    fit_mae_f=round(float(abs(original[mask]).mean()), 2))

    groups = ids[pick, 1]
    return dict(coefficients=coefficients.round(4).tolist(), fit=report(train), holdout=report(~train),
                holdout_groups={int(d): report(~train & (groups == d)) for d in np.unique(groups[~train])},
                offsets_f=np.median(blocks[train, :, 6:10]-actual[train, :, None], (0, 1)).round(3).tolist())


def cohorts(ids, x):
    """Use the same populations for every repeat of the Caldwell test."""
    run = x[:, 30:150]
    use = (powered(run) & (abs(x[:, 4, 4]-20.) <= 10.) & (abs(x[:, 4, 5]-180.) < 900.)
           & (abs(np.median(run[:, :, 1], 1)-20.) < 1.4)
           & (abs(np.median(run[:, :, 15], 1)-100.) < 12.))
    diff = abs(x[:, 3, 10:14].mean(1)-270.)
    return dict(similar=choose(ids, use), heads=choose(ids, use & (diff < 25.)),
                close_heads=choose(ids, use & (diff < 10.)))


def values(x):
    return np.asarray(x).round(3).tolist()


def reference(ids, x, selection):
    z = x[selection, 7:173]
    if not len(z):
        return dict(files=0)
    curves = thermal.curves(z)
    groups = Counter(int(k) for k in ids[selection, 1])
    return dict(files=len(z), groups=dict(groups),
                median=values(np.median(curves, 0)),
                limits_f=values(np.percentile(curves[:, :, 6:], [10, 90], axis=0)),
                speed_kt=values(np.median(z[:, :, 15], 0)),
                growth_f=values(np.median(curves[:, :, 7]-curves[:, :1, 7], 0)),
                rise_f=values(np.percentile(curves[:, 145, 7]-curves[:, 0, 7], [10, 50, 90])))


def simulated(log):
    rows = [r for r in log["motion"] if r["phase"] in ("brakes", "static", "takeoff", "circuit")]
    if any(b["time"] < a["time"] for a, b in zip(rows, rows[1:])):
        raise ValueError("Backward simulator clock")
    # The observer can read a simulator frame twice.
    rows = list({r["time"]: r for r in rows}.values())
    crossing = [b for a, b in zip(rows, rows[1:]) if a["rpm"] < 1800. <= b["rpm"] and b["phase"] == "static"]
    if len(crossing) != 1 or crossing[0]["gear"] != [1, 1, 1]:
        raise ValueError("Missing unambiguous static acceleration")
    zero = crossing[0]["time"]
    rows = [r for r in rows if zero <= r["time"] <= zero+166.]
    t = np.array([r["time"]-zero for r in rows])
    if (len(t) < 2 or not np.isfinite(t).all() or t[-1] < 165. or np.diff(t).max() >= .5
            or not any(r["phase"] == "takeoff" and all(r["gear"]) for r in rows)
            or any(r["paused"] or r["replay"] or r["speed"] != 1 or r["rate"] != 1
                   or r["starter"] or not r["running"] or not r["active"] or not r["aircraft_match"]
                   or not r["state_ok"] or not .98 <= r["mixture"] <= 1. for r in rows)
            or any(any(r["gear"]) for r in rows if r["time"] > zero+40.)):
        raise ValueError("Simulator departure state or clock error")
    data = np.array([[*[r[k] for k in thermal.KEYS], *r["raw_egt_f"], *r["raw_cht_f"], r["kias"]]
                     for r in rows])
    if (data.shape != (len(t), 23) or not np.isfinite(data).all() or data[:, 6:22].min() <= 0.
            or data[:, 10:14].max() >= 480. or data[:, 18:22].max() >= 480.):
        raise ValueError("Incomplete or invalid departure channels")
    samples = thermal.at_seconds(t, data, SECONDS)
    window = samples[23:143]
    # A short power interruption between whole seconds must also disqualify a flight.
    full = data[(t >= 23.) & (t <= 145.)]
    if (not powered(full[None])[0] or not powered(window[None])[0]
            or abs(samples[0, 4]-20.) > 10. or abs(samples[0, 5]-180.) >= 900.
            or abs(np.median(window[:, 1])-20.) >= 1.4 or abs(np.median(window[:, -1])-100.) >= 12.):
        raise ValueError("Simulator controls outside comparison")
    result = dict(max_gap_s=round(float(np.diff(t).max()), 3), speed_kt=values(samples[:, -1]))
    for key, i in (("shown", 6), ("native", 14)):
        z = np.column_stack([data[:, :6], data[:, i:i+8]])
        fast = thermal.curves(z)[:, 6:8]
        curves = thermal.at_seconds(t, thermal.curves(z), SECONDS)
        result[key] = dict(trace=values(curves), peak_head_f=round(float(z[:, 10:14].max()), 3),
                           rise_f=round(float(curves[145, 7]-curves[0, 7]), 3),
                           fast_step_f=values(abs(np.diff(fast, axis=0)).max(0)))
    return result


def compare(references, log):
    result = simulated(log)
    for name, group in references.items():
        if group["files"]:
            center = np.array(group["median"])[SCORE]
            lower, upper = np.array(group["limits_f"])[:, SCORE]
            score = result[name] = {}
            for kind in ("shown", "native"):
                trace = np.array(result[kind]["trace"])[SCORE]
                probes = trace[:, 6:8]
                delta = trace-center
                rise = probes[:, 1]-result[kind]["trace"][0][7]
                change = rise-np.array(group["growth_f"])[SCORE]
                score[kind] = dict(growth_mae_f=round(float(abs(change).mean()), 3),
                                   mae_f=values(abs(delta[:, 6:8]).mean(0)),
                                   bias_f=values(delta[:, 6:8].mean(0)),
                                   outside_s=values(((probes < lower) | (probes > upper)).sum(0)))
            score["control_delta"] = values(delta[:, :6].mean(0))
    return result


def run(roots, sessions):
    trials = {}
    for folder in sessions:
        reference_cycle.review(folder)
        path = next(folder.glob("*/cycle.json"))
        trials[thermal.digest(path)] = json.loads(path.read_bytes())
    files, ids, x = collect(roots)
    groups = {k: reference(ids, x, i) for k, i in cohorts(ids, x).items()}
    return dict(files=files, events=len(x), seconds=SECONDS.tolist(), score=[25, 145],
                fields=[*thermal.SENSORS, "mean_egt_f", "mean_cht_f"],
                calibration=calibration(ids, x), references=groups,
                trials={k: compare(groups, log) for k, log in trials.items()})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", action="append", type=Path, required=True)
    p.add_argument("--session", action="append", type=Path, default=[])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Use a new output file")
    result = run(args.recordings, args.session)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
