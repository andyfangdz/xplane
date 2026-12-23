"""Compare modeled fuel demand with steady, descending engine observations.

Sample selection never uses an assumed lever position or a desired flow.
The fixed lever fractions are separate estimates at each recorded engine
state. Each file contributes at most once per pressure band and device.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median
import subprocess

import reference_garmin as g


BOUNDS = (8.75, 9.75, 10.25, 10.75, 11.25, 12.25)
LEVERS = (1., .9, .8)
FIELDS = ("rpm", "map_inhg", "gph", "pa_ft", "oat_c", "kias", "ktas", "oil_f", "fpm", "bank")


def valid(r):
    return (BOUNDS[0] <= r["map_inhg"] <= BOUNDS[-1] and 1750 <= r["rpm"] <= 2400
            and .1 < r["gph"] < 25 and -500 <= r["pa_ft"] <= 3000 and -20 <= r["oat_c"] <= 45
            and 60 <= r["kias"] <= 125 and 60 <= r["ktas"] <= 135 and 120 <= r["oil_f"] <= 240
            and -1500 <= r["fpm"] <= -75 and abs(r["bank"]) <= 15)


def windows(rows):
    """First eligible eight seconds, then resume after that entire interval."""
    for run in g.continuous(rows):
        i = 0
        while i+8 <= len(run):
            if not valid(run[i]):
                i += 1
                continue
            q = run[i:i+8]
            if not all(map(valid, q)) or any(max(r[k] for r in q)-min(r[k] for r in q) > limit
                                            for k, limit in (("rpm", 60), ("map_inhg", .5), ("kias", 5))):
                i += 1
                continue
            yield {k: median(r[k] for r in q) for k in FIELDS}
            i += 8


def estimate(points, probe):
    """Send the five model inputs to the local metering example in a single batch."""
    rows = [" ".join(map(str, (lever, r["map_inhg"], r["rpm"], r["pa_ft"], r["oat_c"])))
            for r in points for lever in LEVERS]
    command = [str(probe.resolve())]
    response = subprocess.run(command, input="\n".join(rows)+"\n", capture_output=True,
                              timeout=90, text=True, check=True).stdout.splitlines()
    if len(response) != len(rows):
        raise ValueError("Wrong number of engine estimates")
    estimates = iter(response)
    for point in points:
        for lever in LEVERS:
            target, weight = map(float, next(estimates).split())
            if not 0 < target < 30 or not 0 <= weight <= 1.:
                raise ValueError("Invalid engine estimate")
            key = str(round(lever*100))
            point["target_"+key] = target
            point["error_"+key] = target-point["gph"]
            point["weight_"+key] = weight


def compare(files, probe):
    points = [p for group in files.values() for f in group for p in f]
    if not points:
        raise ValueError("No eligible windows")
    estimate(points, probe)
    result = {}
    for group, records in files.items():
        bands = {}
        for lo, hi in pairwise(BOUNDS):
            selected = [[r for r in f if lo <= r["map_inhg"] < hi
                         or hi == BOUNDS[-1] == r["map_inhg"]] for f in records]
            matches = [f for f in selected if f]
            if matches:
                table = {k: g.describe([median(r[k] for r in f) for f in matches])
                         for k in sorted(matches[0][0])}
                bands[str(lo)] = dict(files=len(matches), windows=sum(map(len, matches)), values=table)
        result[group] = dict(files=len(records), windows=sum(map(len, records)), bands=bands)
    return result


def analyze(roots, probe):
    counts, stats, tally = Counter(), defaultdict(Counter), defaultdict(Counter)
    data = defaultdict(list)
    for key, rows in g.recordings(roots, counts, stats, tally):
        if samples := list(windows(rows)):
            data[key].append(samples)
    devices = compare(data, probe)
    return dict(counts=counts, devices=devices, probe_sha256=hashlib.sha256(probe.read_bytes()).hexdigest(),
                seconds={k: v["seconds"] for k, v in stats.items()}, pressure_bounds=BOUNDS)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="+", help="Local private GIFD collections")
    p.add_argument("--probe", type=Path, required=True, help="Locally compiled sr20g6-core metering example")
    args = p.parse_args()
    print(json.dumps(analyze(args.folders, args.probe), indent=2, allow_nan=False))
