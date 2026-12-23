"""Compare short, stationary crank-and-stop events in the SR20 recordings.

No record of the starter switch, prime, mixture or reason for stopping
is assumed. Report distributions of changes at the same cadence as the
recordings. Use one --recordings directory per collection and optionally
one --sim path per restart.json. The output contains aggregates only.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_garmin as reader
import reference_start_thermal as thermal


def brief_attempts(x):
    """Run from the first 60 RPM observation until below 50 again.

    Require three stopped observations before and after the event and
    no missing time. Each input is already a single continuous stream.
    """
    rpm = x[:, 0]
    for i in np.flatnonzero((rpm[1:] >= 60.) & (rpm[:-1] < 50.))+1:
        if i < 3 or not np.all((0. <= rpm[i-3:i]) & (rpm[i-3:i] < 50.)):
            continue
        low = np.flatnonzero(rpm[i:i+6] < 50.)
        if not len(low) or low[0] < 2:
            continue
        end = i + int(low[0])
        if end+3 > len(rpm) or not np.all((0. <= rpm[end:end+3]) & (rpm[end:end+3] < 50.)):
            continue
        z = x[i-3:end+3]
        if (not np.isfinite(z[:, [0, 3, 4, *range(6, 14)]]).all()
                or not 120. <= np.max(z[:, 0]) < 300.
                or not (z[:, 6:14] > 0.).all()
                or not (z[:, 6:10] < 1690.).all() or not (z[:, 10:14] < 480.).all()):
            continue
        if z.shape[1] > 14 and not ((z[:, 14] < 4.).all() and (z[:, 15] < 36.).all()
                                    and (abs(z[:, 16]) < 290.).all()):
            continue
        a = thermal.curves(z[:, :14])
        yield dict(seconds=end-i, peak_rpm=float(z[:, 0].max()),
                   before=a[2, [3, 4, 6, 7]], peak_f=float(a[3:, 6].max()-a[2, 6]),
                   after_f=float(a[-1, 6]-a[2, 6]))


def collect(roots):
    names = (*thermal.KEYS, "gs_kt", "kias", "fpm")
    events = []
    count = 0
    for count, (device, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        for part in reader.continuous(rows):
            if len(part) < 8 or not any(r["rpm"] < 50. for r in part):
                continue
            x = np.array([[r[k] for k in names] for r in part], dtype=float)
            events.extend((count, device, e) for e in brief_attempts(x))
    return count, events


def summary(events, *, warm, before=None):
    # One vote per file in each comparison, independent of the EGT rise.
    selected = {}
    for file, group, e in events:
        if (e["before"][0] >= 110.) != warm:
            continue
        if before is not None and not np.all(abs(before-e["before"]) <= [25., 10., 60., 20.]):
            continue
        selected.setdefault(file, (group, e))
    result = dict(files=len(selected))
    if selected:
        groups, values = zip(*selected.values())
        result.update(groups=dict(Counter(groups)), percentiles=[0, 10, 50, 90, 100])
        for key in ("peak_rpm", "peak_f", "after_f"):
            result[key] = np.percentile([r[key] for r in values], result["percentiles"]).round(2).tolist()
    return result


class Recoil(ValueError):
    def __init__(self, rpm):
        super().__init__("Excess reverse motion")
        self.rpm = rpm


def sampled(trace, name):
    """Align on RPM alone. Preserve all four sampling phases."""
    i = next((i for i, row in enumerate(trace) if row["phase"] == name and row["rpm"] >= 60.), None)
    if i is None:
        raise ValueError("Missing crank")
    # Cold preflight can poll the same frame while a new flight
    # initializes. Reject time reversal anywhere and require strictly
    # advancing time throughout the entire measured crank below.
    if any(not b["time"] >= a["time"] for a, b in zip(trace, trace[1:])):
        raise ValueError("Crank clock discontinuity")
    origin = trace[i]["time"]
    rows = [r for r in trace if -4.5 <= r["time"]-origin <= 9.]
    if any(r["paused"] or r["rate"] != 1 or r["speed"] != 1 or r["replay"] or not r["active"]
           or not r["aircraft_match"] or r["path_override"] or r["gear"] != [1, 1, 1]
           or not 0. <= r["groundspeed"] < .25 or r["applied"] < .97 for r in rows):
        raise ValueError("Ground, clock or observer guard")
    t = np.array([r["time"]-origin for r in rows])
    if (len(rows) < 15 or not np.isfinite(t).all() or t[0] > -3 or t[-1] < 7.75
            or not np.all((np.diff(t) > 0.) & (np.diff(t) < 1.5))):
        raise ValueError("Crank timing gap")
    x = np.array([[r[k] for k in thermal.KEYS] for r in rows], dtype=float)
    # The propeller can recoil through zero. Compare tachometer speed
    # (magnitude) and require any recoil to be below the stopped limit.
    if not np.isfinite(x).all() or abs(x[:, 0]).max() >= 300.:
        raise ValueError("Invalid crank or sustained firing")
    if x[:, 0].min() <= -50.:
        raise Recoil(float(x[:, 0].min()))
    x[:, 0] = abs(x[:, 0])
    values = []
    for offset in (0., .25, .5, .75):
        z = thermal.at_seconds(t, x, offset+np.arange(-3, 8))
        seen = list(brief_attempts(z))
        if len(seen) != 1:
            raise ValueError("Ineligible simulated crank")
        values.append(seen[0])
    return values


def score_attempt(events, trace, name):
    """A real recoil can make just one attempt ineligible for comparison."""
    try:
        samples = sampled(trace, name)
    except Recoil as e:
        return dict(excluded=str(e), min_rpm=round(e.rpm, 2))
    before = np.median([x["before"] for x in samples], 0)
    return dict(before=before.round(2).tolist(), phases=[0., .25, .5, .75],
                peak_f=[round(x["peak_f"], 2) for x in samples],
                after_f=[round(x["after_f"], 2) for x in samples],
                similar=summary(events, warm=before[0] >= 110., before=before))


def analyze(events, log):
    import engine_ground
    import restart_sequence
    import start_card

    stop = log["restored"]
    if (log["status"] != "checks_passed_pending_log_review" or log["version"] != 139
            or not thermal.trial.field_trial(log["acf"], 139) or log["restore_errors"]
            or not all(log["checks"].get(k) for k in ("no_start", "recovery", "clear", "stable", "cooldown"))
            or not stop["parked"] or stop["running"] or stop["starter"] or any(stop["battery"])
            or any(log["scripts"][p.name] != thermal.digest(p) for p in (
                Path(engine_ground.__file__), Path(start_card.__file__), Path(restart_sequence.__file__)))):
        raise ValueError("Use a completed retry exercise and matching pilots")
    out = {}
    for name, attempt in log["attempts"].items():
        if name == "recovery":
            continue
        if not attempt["stopped"] or attempt["sustained"] or not 1. <= attempt["starter_s"] <= 5.:
            raise ValueError("Incomplete attempt")
        out[name] = score_attempt(events, log["trace"], name)
    if not out:
        raise ValueError("No observed attempts")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", action="append", type=Path, required=True)
    p.add_argument("--sim", action="append", type=Path, default=[])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output file")
    count, events = collect(args.recordings)
    result = dict(files=count, events=len(events), cold=summary(events, warm=False),
                  warm=summary(events, warm=True), trials={})
    for path in args.sim:
        result["trials"][thermal.digest(path)] = analyze(events, json.loads(path.read_bytes()))
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False, indent=2, sort_keys=True)
        out.write("\n")


if __name__ == "__main__":
    main()
