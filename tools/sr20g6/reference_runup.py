"""Compare the stationary run-up and return to idle in a closed circuit test.

The first reading below 1,800 RPM anchors each comparison. A recording
contains neither ignition key position nor throttle position. Match the
high-power interval using engine speed and weather, then repeat with fuel
flow and manifold pressure. Never use the probe error for selection.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_cycle
import reference_warmup
import reference_garmin as reader
import reference_ground_mixture as ground
import reference_start_thermal as thermal


SECONDS = np.arange(-20, 14)
PRIOR = slice(0, 18)      # -20 to -3
AFTER = slice(-7, None)   # +7 to +13
CUT = slice(18, None)     # -2 through +13
PHASES = (0., .25, .5, .75)
BANDS = {0: 85., 3: 25., 4: 10., 5: 900.}  # RPM, oil, outside temperature, pressure altitude


def reductions(x):
    """Input is one valid, continuous stationary segment at 1 Hz."""
    rpm = x[:, 0]
    if len(x) < len(SECONDS) or rpm.max() < 1950.:
        return
    for i in np.flatnonzero((rpm[1:] < 1800.) & (rpm[:-1] >= 1800.))+1:
        if i < 20 or i+14 > len(rpm):
            continue
        w = x[i-20:i+14, :14]
        a, b = w[PRIOR], w[AFTER]
        if (np.isfinite(w).all() and a[:, 0].min() > 1860. and 2020. < np.median(a[:, 0]) < 2300.
                and np.ptp(a[:, 0]) < 265. and np.ptp(a[:, 2]) < 1.65 and a[:, 3].min() > 80.
                and b[:, 0].max() < 1350. and b[:, 0].min() > 490.):
            yield w


def collect(roots, *, context=False):
    events, windows, warm = [], {}, []
    count = 0
    for count, (device, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        blocks = []
        for part in reader.continuous(rows):
            warm.extend((count, device, y) for y in reference_warmup.events(part))
            for x in ground.segments(part):
                events.extend((count, device, y) for y in reductions(x))
                a = steady(x, context=context)
                if len(a):
                    blocks.append(a)
        if blocks:
            windows[count] = (device, np.concatenate(blocks))
    return count, events, windows, warm


def sensors(r):
    return [r["eis_map_inhg"] if k == "map_inhg" else r[k] for k in thermal.KEYS]


def neighbour(rows, center):
    """Highest stable three-second speed at similar flow, within one segment."""
    if len(rows) < 3:
        return np.nan, np.nan
    windows = np.lib.stride_tricks.sliding_window_view(rows[:, :10], 3, axis=0)
    medians = np.median(windows, axis=2)
    stable = ((np.ptp(windows[:, 0], axis=1) < 45.) & (np.ptp(windows[:, 1], axis=1) < .45)
              & (abs(medians[:, 1]-center[1]) <= .45))
    if not stable.any():
        return np.nan, np.nan
    options = medians[stable]
    high = options[options[:, 0].argmax()]
    return high[0]-center[0], np.mean(center[6:10]-high[6:10])


def steady(x, *, context=False):
    """Disjoint ten-second stationary windows, stable in RPM, MAP and fuel flow."""
    n = len(x)//10
    a = x[:10*n, :14].reshape(n, 10, 14)
    possible = np.flatnonzero((a[:, 5, 0] > 1450.) & (a[:, 5, 3] >= 80.))
    stable = (np.ptp(a[possible, :, :3], 1) < [75., .45, .75]).all(1)
    indices = possible[stable]
    if not len(indices):
        return np.empty((0, 18 if context else 14))
    blocks = np.median(a[indices], axis=1)
    if not context:
        return blocks
    # Never reach across a gap or beyond the current stationary segment.
    extra = [(*neighbour(x[max(0, i-15):i], y), *neighbour(x[i+10:i+25], y))
             for i, y in zip(indices*10, blocks)]
    return np.column_stack((blocks, extra))


def speed_context(selected, sample):
    """Sensitivity to speed changes around the hold. Key position is unknown."""
    groups = {"dip": [], "level": [], "level_15": []}
    for device, rows in selected:
        left, right = rows[:, 14], rows[:, 16]
        dip = ((left >= 45.) & (left < 205.) & (right >= 45.) & (right < 205.)
               & (abs(left-right) <= 40.))
        level = (abs(left) < 35.) & (abs(right) < 35.)
        near = abs(rows[:, 0]-sample[0]) <= 15.
        for name, mask in (("dip", dip), ("level", level), ("level_15", level & near)):
            if mask.any():
                groups[name].append((device, np.median(rows[mask], axis=0)))
    results = {}
    for name, entries in groups.items():
        result = results[name] = dict(files=len(entries))
        if entries:
            devices, data = zip(*entries)
            mid = np.median(np.stack(data), axis=0)
            result.update(groups=dict(Counter(devices)), reference=values(mid[:3]),
                          delta=values(sample[:3]-mid[:3]), adjacent_rpm_and_egt=values(mid[14:]))
    return results


def stable_reference(windows, sample):
    """Compare flow and pressure as outcomes. Give each matching file one vote."""
    selected = []
    devices = []
    contextual = []
    for device, x in windows.values():
        keep = np.all(abs(x[:, [0, 3, 4, 5]] - sample[[0, 3, 4, 5]]) <= [50., 25., 10., 900.], 1)
        if keep.any():
            devices.append(device)
            selected.append(np.median(x[keep, :14], 0))
            if x.shape[1] == 18:
                contextual.append((device, x[keep]))
    result = dict(files=len(selected), indicated=values(thermal.curves(sample)))
    if contextual:
        result["context"] = speed_context(contextual, sample)
    if selected:
        p = np.percentile(thermal.curves(np.stack(selected)), [10, 50, 90], axis=0)
        result.update(groups=dict(Counter(devices)), percentiles=[10, 50, 90],
                      reference=values(p), delta=values(thermal.curves(sample)-p[1]))
    return result


def range_samples(log):
    """Read all seven last-ten-second plateaus. Reject unstable holds or lever movement."""
    if log["exercise"] != "runup_range" or not log["checks"] or not all(log["checks"].values()):
        raise ValueError("Incomplete stationary test")
    prior = -np.inf
    for rpm in range(2200, 1599, -100):
        group = [r for r in log["trace"] if r["phase"] == f"range_{rpm}"]
        if (len(group) < 2 or any(not r["running"] or not r["active"] or not r["aircraft_match"]
                                 or r["paused"] or r["replay"] or r["gear"] != [1, 1, 1]
                                 or r["state_ok"] != 1 or r["speed"] != 1 or r["rate"] != 1
                                 or not 0 <= r["groundspeed"] < .5 or r["starter"] or r["key"] != 3
                                 or not .98 <= r["mixture"] <= 1. for r in group)):
            raise ValueError("Invalid power hold")
        t = np.array([r["time"] for r in group])
        if (t[0] <= prior or t[-1]-t[0] < 15. or not ((np.diff(t) > 0.) & (np.diff(t) < .65)).all()
                or not np.ptp([r["throttle"] for r in group]) < .002):
            raise ValueError("Irregular sample or throttle movement")
        y = np.array([sensors(r) for r in group])
        x = thermal.at_seconds(t, y, t[-1]+np.arange(-9, 1))
        a = steady(x)
        if len(a) != 1 or not np.isfinite(y).all() or abs(a[0, 0]-rpm) > 40.:
            raise ValueError("Unstable power hold")
        prior = t[-1]
        yield rpm, a[0]


def values(x):
    return np.round(x, 3).tolist()


def metrics(x):
    """Input shape is events by time by channels. Retain individual cylinder medians."""
    traces = thermal.curves(x)
    prior = np.median(x[:, PRIOR, :], axis=1)
    return dict(before=np.column_stack([thermal.curves(prior), prior[:, 6:14]]),
                after=np.median(traces[:, AFTER], axis=1),
                peak_step_f=abs(np.diff(traces[:, CUT, 6:8], axis=1)).max(axis=1),
                change_f=traces[:, -1, 6:8]-traces[:, 17, 6:8])


def reference(events, target=None, *, fuel=False, idle=None):
    """Select the first qualifying event per file, separately for each comparison."""
    bands = dict(BANDS)
    if fuel:
        bands.update({1: .75, 2: 1.})
    selected = {}
    for file, group, x in events:
        if target is not None:
            a = np.median(x[PRIOR, :6], 0)
            if any(abs(a[k]-target[k]) > limit for k, limit in bands.items()):
                continue
        if idle is not None and abs(np.median(x[AFTER, 0])-idle) > 120.:
            continue
        selected.setdefault(file, (group, x))
    result = dict(files=len(selected))
    if selected:
        groups, traces = zip(*selected.values())
        y = np.stack(traces)
        result.update(groups=dict(Counter(groups)), percentiles=[10, 50, 90, 100],
                      median=values(np.median(thermal.curves(y), 0)))
        for name, x in metrics(y).items():
            result[name] = values(np.percentile(x, result["percentiles"], axis=0))
    return result


def simulated(log):
    trace = log["trace"]
    index = next((i for i, r in enumerate(trace) if i and r["phase"] == "idle"
                  and r["rpm"] < 1800. <= trace[i-1]["rpm"]), None)
    if index is None:
        raise ValueError("Missing run-up reduction")
    zero = trace[index]["time"]
    rows = [r for r in trace if zero-21. <= r["time"] <= zero+15.]
    if (not rows or any(r["paused"] or r["replay"] or r["rate"] != 1 or r["speed"] != 1
                        or not r["running"] or r["starter"] or not r["active"] or not r["aircraft_match"]
                        or not r["state_ok"] or r["gear"] != [1, 1, 1] or not 0 <= r["groundspeed"] < .5
                        or not .98 <= r["mixture"] <= 1. for r in rows)):
        raise ValueError("Invalid stationary run-up")
    t = np.array([r["time"]-zero for r in rows])
    data = np.array([sensors(r)+[*r["raw_egt_f"], *r["raw_cht_f"]] for r in rows])
    if (len(t) < 2 or data.shape != (len(t), 22) or not np.isfinite(data).all()
            or not ((np.diff(t) > 0.) & (np.diff(t) < .7)).all()):
        raise ValueError("Time or sensor gap during run-up")
    result = dict(phases=PHASES, max_gap_s=round(float(np.diff(t).max()), 3))
    for kind, start in (("shown", 6), ("native", 14)):
        z = np.column_stack([data[:, :6], data[:, start:start+8]])
        samples = np.stack([thermal.at_seconds(t, z, SECONDS+offset) for offset in PHASES])
        if kind == "shown" and not list(reductions(samples[0])):
            raise ValueError("Control history outside the recorded comparison")
        e = thermal.curves(z[(t >= -2.) & (t <= 13.)])[:, 6:8]
        result[kind] = dict(trace=values(thermal.curves(samples[0])),
                            fast_step_f=values(abs(np.diff(e, axis=0)).max(0)),
                            **{k: values(v) for k, v in metrics(samples).items()})
    return result


def compare(events, log):
    result = simulated(log)
    target = np.array(result["shown"]["before"][0][:6])
    idle = result["shown"]["after"][0][0]
    for label in ("similar", "controls", "idle"):
        match = result[label] = reference(events, target, fuel=label == "controls",
                                           idle=idle if label == "idle" else None)
        if match["files"]:
            center = np.array(match["median"])
            for key in ("shown", "native"):
                delta = np.array(result[key]["trace"]) - center
                match[key+"_mae_f"] = values(abs(delta[:, 6:8]).mean(0))
    return result


def verify_range(log):
    import engine_ground
    import start_card
    stop = log["restored"]
    if (log["exercise"] != "runup_range" or log["status"] != "checks_passed_pending_log_review"
            or log["restore_errors"] or not log["checks"] or not all(log["checks"].values())
            or log["version"] != 139 or not thermal.trial.field_trial(log["acf"], 139)
            or not log["idle"]["stable"] or not log["range_mags"]["passes"] or not log["starter_seen"]
            or not stop["parked"] or abs(stop["field_rpm"]) >= 1. or any(stop["battery"]+stop["generators"])
            or any(stop[k] for k in ("key", "pump", "running", "selector", "starter"))
            or any(log["scripts"][p.name] != thermal.digest(p) for p in (
                Path(engine_ground.__file__), Path(start_card.__file__)))):
        raise ValueError("Use a complete run-up range test with the current observers")


def run(roots, sessions, ranges=()):
    trials = {}
    for folder in sessions:
        reference_cycle.review(folder)
        path = next(folder.glob("*/cycle.json"))
        trials[thermal.digest(path)] = json.loads(path.read_bytes())
    cycles = dict(trials)
    steps = {}
    for path in ranges:
        log = json.loads(path.read_bytes())
        verify_range(log)
        key = thermal.digest(path)
        steps[key] = dict(range_samples(log))
        trials[key] = log
    files, events, windows, warm = collect(roots, context=bool(steps))
    return dict(files=files, events=len(events), seconds=SECONDS.tolist(),
                fields=[*thermal.SENSORS, "mean_egt_f", "mean_cht_f"],
                extra_before_fields=thermal.CYLINDERS, all=reference(events),
                trials={k: compare(events, log) for k, log in trials.items()},
                warmup={k: reference_warmup.compare(warm, log) for k, log in cycles.items()},
                steady_files=len(windows),
                ranges={k: {rpm: stable_reference(windows, sample) for rpm, sample in holds.items()}
                        for k, holds in steps.items()})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", action="append", type=Path, required=True)
    p.add_argument("--session", action="append", type=Path, default=[])
    p.add_argument("--range-test", action="append", type=Path, default=[], help="engine_ground.json")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Use a new output file")
    result = run(args.recordings, args.session, args.range_test)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
