"""Stationary warm-engine fuel steps and 1,600 RPM references.

Use one --recordings directory per collection. Optionally add 1,600 RPM
start.json files using --sim. No lever position is present in the recordings.
Changes in indicated flow at similar power are associations, not a mixture
calibration standard. Output contains only counts and aggregate indications.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_garmin as reader
import reference_start_thermal as thermal


KEYS = (*thermal.KEYS, "gs_kt", "kias", "fpm")
CONDITIONS = (50., .25, .5, 25., 10.)  # RPM, GPH, inHg, oil F, OAT C


def segments(section):
    """Complete 1 Hz samples within an already continuous recording."""
    if len(section) < 12 or not any(r["gs_kt"] <= 5 and r["rpm"] > 1200 for r in section):
        return
    a = np.asarray([[r[k] for k in KEYS] for r in section], dtype=float)
    good = ((a[:, 14] >= 0) & (a[:, 14] < 4) & (a[:, 15] < 36) & (abs(a[:, 16]) < 290)
            & (a[:, 0] > 470) & (a[:, 0] < 2350) & (a[:, 1] > .7) & (a[:, 1] < 14)
            & (a[:, 5] >= -500) & (a[:, 5] < 1800) & np.isfinite(a).all(1)
            & (np.min(a[:, 6:14], 1) > 0) & (np.max(a[:, 6:10], 1) < 1690)
            & (np.max(a[:, 10:14], 1) < 480))
    changes = np.flatnonzero(np.diff(np.r_[0, good.astype(int), 0]))
    for first, last in changes.reshape(-1, 2):
        if last - first >= 12:
            yield a[first:last]


def warm_step(x):
    """First eligible switch in a segment, selected without the EGT response.
    Endpoints are 10..2 seconds before and 14..23 seconds after the step.
    """
    if len(x) < 34 or x[:, 0].max() <= 1400 or x[:, 0].min() > 1800:
        return None
    for t in np.flatnonzero(abs(np.diff(x[:, 1])) > .12) + 1:
        if t < 10 or len(x) - t < 24:
            continue
        w = x[t-10:t+24]
        if (w[:, 0].min() < 1250 or w[:, 0].max() > 1900 or np.ptp(w[:, 0]) > 145
                or np.ptp(w[:, 2]) > 1.1 or max(np.ptp(w[:9, 1]), np.ptp(w[-10:, 1])) > .3):
            continue
        y = thermal.curves(w)
        a, b = np.median(y[:9], 0), np.median(y[-10:], 0)
        if (1400 < a[0] <= 1800 and a[3] >= 145 and a[7] >= 250
                and abs(b[1] - a[1]) >= .3 and abs(b[0] - a[0]) <= 55 and abs(b[2] - a[2]) <= .45):
            return a, b
    return None


def steady(x):
    """Non-overlapping 15 s intervals. No selection on probe error."""
    n = len(x) // 15
    a = x[:n*15].reshape(n, 15, x.shape[-1])
    a = a[(abs(a[:, 7, 0]-1600) <= 200) & (abs(a[:, 7, 4]-20) <= 12)]
    if not len(a):
        return np.empty((0, 14))
    v = np.median(a[:, :, :14], 1)
    return v[(np.ptp(a[:, :, 0], 1) < 80) & (np.ptp(a[:, :, 2], 1) < .75)
             & (np.ptp(a[:, :, 1], 1) < .45) & (abs(v[:, 0]-1600) <= 120)]


def collect(roots):
    steps, windows = {}, {}
    files = 0
    for files, (device, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        group = []
        for section in reader.continuous(rows):
            for block in segments(section):
                if files not in steps:
                    step = warm_step(block)
                    if step is not None:
                        steps[files] = (device, *step)
                values = steady(block)
                if len(values):
                    group.append(values)
        if group:
            windows[files] = (device, np.concatenate(group))
    return files, steps, windows


def response(steps):
    result = dict(files=len(steps))
    if steps:
        devices, prior, later = zip(*steps.values())
        delta = np.array(later) - np.array(prior)
        slope = delta[:, 6] / delta[:, 1]
        result.update(recorders=len(set(devices)), decreasing_flow=int((delta[:, 1] < 0).sum()),
                      opposite=int((slope < 0).sum()),
                      f_per_gph=np.percentile(slope, [0, 25, 50, 75, 100]).round(2).tolist(),
                      median_abs_delta=np.median(abs(delta), 0).round(3).tolist())
    return result


def matched(windows, target, heads=False):
    """One vote per recording, even during prolonged run-ups."""
    if target.shape != (14,) or not np.isfinite(target).all():
        raise ValueError("Invalid target")
    selected = []
    devices = set()
    for device, x in windows.values():
        keep = np.all(abs(x[:, :5]-target[:5]) <= CONDITIONS, 1)
        if heads:
            keep &= abs(x[:, 10:14].mean(1) - target[10:14].mean()) <= 30.
        if np.any(keep):
            selected.append(np.median(x[keep], 0))
            devices.add(device)
    result = dict(files=len(selected), recorders=len(devices))
    if selected:
        z = np.stack(selected)
        y = thermal.curves(z)
        result.update(median=np.median(y, 0).round(2).tolist(),
                      bank_f=np.percentile(y[:, 6], [10, 50, 90]).round(2).tolist(),
                      sensor_error_f=(target[6:10]-np.median(z[:, 6:10], 0)).round(2).tolist(),
                      all_mae_f=round(float(np.mean(abs(z[:, 6:10]-target[6:10]))), 2))
    return result


def comparison(windows, log):
    if log["warmup_rpm"] != 1600:
        raise ValueError("Use 1,600 RPM holds")
    _, y, _ = thermal.simulated(log)
    target = np.median(y[61:121], 0)
    return dict(warm_restart=log["warm_restart"], mixture=.92 if log.get("lean_hold") else 1.,
                indicated=thermal.curves(target).round(2).tolist(), conditions=matched(windows, target),
                with_cht=matched(windows, target, heads=True))


def transitions(rows):
    """Subsample only the simulator. Apply the recorder's flow-step and
    stability filters separately to each commanded warm transition.
    """
    t = np.array([r["time"] for r in rows])
    x = np.array([[r[k] for k in thermal.KEYS] for r in rows])
    if (len(t) < 50 or np.diff(t).min() <= 0 or np.diff(t).max() >= 1. or
            not np.isfinite(x).all() or not np.isfinite(t).all()):
        raise ValueError("Incomplete mixture trace")
    result = []
    for i in range(6):
        start = next((r["time"] for r in rows if r["phase"] == f"pair_{i}"), None)
        if start is None or t[0] > start-12 or t[-1] < start+29:
            raise ValueError("Missing warm step")
        times = start + np.arange(-12, 30)
        z = np.column_stack([np.interp(times, t, v) for v in x.T])
        pair = warm_step(z)
        if pair is None:
            result.append(None)
        else:
            a, b = pair
            result.append(dict(delta=(b-a).round(3).tolist(),
                               f_per_gph=round(float((b[6]-a[6])/(b[1]-a[1])), 2)))
    return result


def sweep_rows(log):
    """Require the full trial in order, including the six warm comparisons."""
    from itertools import groupby

    if not log["starter_seen"] or not log["idle"]["stable"] or not log["checks"].get("warm"):
        raise ValueError("Missing start, warm mixture or idle checks")
    stop = log["restored"]
    if (not stop["parked"] or abs(stop["field_rpm"]) >= 1.
            or any(stop[k] for k in ("key", "pump", "running", "selector", "starter"))
            or any(stop["battery"]+stop["generators"])):
        raise ValueError("Incomplete restoration")
    expected = [(f"mix_{i}", mix, 43. if i else 108.)
                for i, mix in enumerate((1., .96, .92, .88, .84, .80, .76, .72, .80, .88, .96, 1.))]
    expected += [(f"pair_{i}", mix, 38.) for i, mix in enumerate((.90, .78, .90, 1., .86, 1.))]
    rows = [r for r in log["trace"] if r["phase"].startswith(("mix_", "pair_"))]
    if any(r["speed"] != 1 or r["rate"] != 1 or r["paused"] or r["replay"] or not r["active"]
           or not r["aircraft_match"] or not r["running"] or r["key"] != 3
           or not 0. <= r["groundspeed"] < .25 or r["gear"] != [1, 1, 1]
           or abs(r["power_loss"]) > .001 or r["egt_cruise_weight"] != 0. for r in rows):
        raise ValueError("Ground, engine or clock guard")
    if any(not a["time"] < b["time"] for a, b in zip(rows, rows[1:])):
        raise ValueError("Non-increasing mixture time")
    groups = [(name, list(part)) for name, part in groupby(rows, key=lambda p: p["phase"])]
    if [g[0] for g in groups] != [e[0] for e in expected]:
        raise ValueError("Missing or repeated mixture phase")
    for (_, group), (_, mix, seconds) in zip(groups, expected):
        if (group[-1]["time"]-group[0]["time"] < seconds
                or any(not abs(r["mixture"]-mix) < .01 for r in group)):
            raise ValueError("Incomplete lever hold")
    # Use the same displayed pressure as the separate two-minute holds.
    return [dict(r, map_inhg=r["eis_map_inhg"]) for r in rows]


def mixture(windows, log):
    import engine_ground
    import start_card
    if (log["exercise"] != "mixture" or log["status"] != "checks_passed_pending_log_review"
            or log["restore_errors"] or not log["checks"] or not all(log["checks"].values())
            or log["version"] != 139 or not thermal.trial.field_trial(log["acf"], 139)
            or any(log["scripts"][p.name] != thermal.digest(p) for p in (
                Path(engine_ground.__file__), Path(start_card.__file__)))):
        raise ValueError("Use a complete mixture sweep with the matching observers")
    rows = sweep_rows(log)
    # Primary sweep and the subsequent warm pairs have different purposes.
    measures = []
    for i, mix in enumerate((1., .96, .92, .88, .84, .80, .76, .72, .80, .88, .96, 1.)):
        phase = [r for r in rows if r["phase"] == f"mix_{i}"]
        v = np.median([[r[k] for k in thermal.KEYS] for r in phase
                       if r["time"] >= phase[-1]["time"]-8.], 0)
        measures.append(dict(mixture=mix, indicated=thermal.curves(v).round(2).tolist(),
                             conditions=matched(windows, v), with_cht=matched(windows, v, True)))
    pairs = transitions(rows)
    slope = [v["f_per_gph"] for v in pairs if v]
    return dict(holds=measures, warm_pairs=pairs, eligible=len(slope),
                median_f_per_gph=round(float(np.median(slope)), 2) if slope else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", action="append", type=Path, required=True)
    p.add_argument("--sim", action="append", type=Path, default=[])
    p.add_argument("--sweep", action="append", type=Path, default=[],
                   help="Optional engine_ground.py mixture sweeps")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output file")
    files, steps, windows = collect(args.recordings)
    result = dict(files=files, fields=[*thermal.SENSORS, "mean_egt_f", "mean_cht_f"],
                  warm_steps=response(steps), steady_files=len(windows),
                  sweeps={thermal.digest(path): mixture(windows, json.loads(path.read_bytes()))
                          for path in args.sweep},
                  matches={thermal.digest(path): comparison(windows, json.loads(path.read_bytes()))
                           for path in args.sim})
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
