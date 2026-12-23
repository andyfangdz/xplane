"""Read-only low-speed taxi comparison for a completed Field systems cycle.

Match the first movement after a sustained ground stop, one per file.
The recordings do not identify brake release, slope, surface or weight.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_cycle
import reference_garmin as reader
import reference_start_thermal as thermal
import trial


FIELDS = ("rpm", "gph", "map_inhg", "oil_f", "oat_c", "pa_ft", "gs_kt")
NAMES = (*FIELDS, "kias", "fpm")


def moves(x):
    """The first reading over 0.5 kt after 12 still seconds in a continuous segment."""
    v = x[:, 6]
    for i in np.flatnonzero((v[1:] > .5) & (v[:-1] <= .5))+1:
        if i < 12 or i+14 > len(x):
            continue
        z = x[i-12:i+14]
        speed = z[:, 6]
        if (np.isfinite(z).all() and (0 <= speed).all() and (speed < 19.).all()
                and (speed[:12] <= .5).all() and (speed[17:] >= 2.).all()
                and np.median(speed[19:]) >= 3. and (z[:, 7] < 37).all()
                and (abs(z[:, 8]) < 290.).all() and (z[:, 0] > 460.).all() and (z[:, 0] < 2450.).all()
                and (z[:, 1] > .6).all() and (z[:, 1] < 14.).all() and -500 < z[12, 5] < 1800):
            yield z


def collect(roots):
    found = []
    count = 0
    for count, (group, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        for section in reader.continuous(rows):
            if len(section) < 26 or not any(row["gs_kt"] <= .5 for row in section):
                continue
            a = np.array([[r[k] for k in NAMES] for r in section])
            found.extend((count, group, x) for x in moves(a))
    return count, found


def summarize(events, *, cold=False, temperatures=None):
    chosen = {}
    for file, device, x in events:
        if cold and (x[12, 3] >= 100 or abs(x[12, 4]-20.) >= 10):
            continue
        if temperatures is not None and not np.all(abs(x[12, 3:5]-temperatures) <= [25., 10.]):
            continue
        chosen.setdefault(file, (device, x))
    out = dict(files=len(chosen))
    if not chosen:
        return out
    groups, traces = zip(*chosen.values())
    z = np.stack(traces)

    def describe(x):
        return np.percentile(x, [10, 50, 90], axis=0).round(3).tolist()
    out.update(groups=dict(Counter(groups)), percentiles=[10, 50, 90],
               onset=describe(z[:, 12, :7]), peak_rpm=describe(z[:, 7:15, 0].max(1)),
               rolling=describe(np.median(z[:, 20:26, :7], axis=1)))
    return out


def simulated(log):
    taxi = [p for p in log["motion"] if p["phase"] == "taxi"]
    if (not taxi or not log["checks"]["taxi"] or any(any(p["chocks"]) or p["valve"]
            or p["gear"] != [1, 1, 1] or not p["active"] or not p["running"]
            or p["paused"] or p["speed"] != 1 or p["rate"] != 1 for p in taxi)):
        raise ValueError("Invalid taxi or wheel state")
    t = np.array([r["time"] for r in taxi])
    if not (np.isfinite(t).all() and np.all((np.diff(t) >= 0.) & (np.diff(t) < .6))):
        raise ValueError("Taxi time gap")
    v = np.array([[p[k] for k in FIELDS[:6]]+[p["groundspeed"]/trial.MPS] for p in taxi])
    if not np.isfinite(v).all() or v[0, 6] > .5 or v[:, 6].max() < 3.:
        raise ValueError("Missing first movement")
    first = t[np.flatnonzero(v[:, 6] > .5)[0]]
    samples = np.stack([thermal.at_seconds(t, v, first+np.arange(-5., 14.)+offset)
                        for offset in (0., .25, .5, .75)])
    return dict(phases=[0., .25, .5, .75], onset=samples[:, 5].round(3).tolist(),
                peak_rpm=samples[:, :8, 0].max(1).round(2).tolist(),
                rolling=np.median(samples[:, 13:19], axis=1).round(3).tolist(),
                mass_kg=round(taxi[0]["kg"], 2), distance_ft=round(log["taxi_ft"], 1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", action="append", type=Path, required=True)
    p.add_argument("--session", action="append", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output file")
    claims = {}
    for folder in args.session:
        reference_cycle.review(folder)
        path = next(folder.glob("*/cycle.json"))
        claims[thermal.digest(path)] = simulated(json.loads(path.read_bytes()))
    count, events = collect(args.recordings)
    for trial_result in claims.values():
        before = np.median(np.array(trial_result["onset"])[:, 3:5], axis=0)
        trial_result["similar"] = summarize(events, temperatures=before)
    result = dict(fields=FIELDS, files=count, events=len(events), all=summarize(events),
                  cold=summarize(events, cold=True), trials=claims)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False, indent=2, sort_keys=True)
        out.write("\n")


if __name__ == "__main__":
    main()
