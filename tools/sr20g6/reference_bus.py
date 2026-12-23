"""Check SR20 bus behavior against anonymous current and voltage records.

The two recorder channels are called V1 and V2 here. Treat the battery
current and voltage channels as indications with finite resolution and
unknown delay. No attempt to identify a particular switched load, bus
wiring, state of charge or actual battery capacity from the samples.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_garmin as g

FIELDS = ("rpm", "v1", "v2", "amps", "gs_kt", "oil_f", "oat_c", "kias")
CHANNELS = ("v1", "v2", "amps")
# BAT 1 at full charge, Rbat + two links to the first distribution bus.
# Useful small-signal benchmarks from elec/model.rs. A load on another
# bus need not pass through the tie. These are not cell specifications.
OPEN_V, PATH_OHM, DIODE_V, TIE_OHM = 25.7, .035+.002+.001, .7, .004


def engine_off(a):
    return ((a.rpm >= 0) & (a.rpm < 20) & (a.amps < -1) & (a.amps > -30)
            & (a.v1 >= 21) & (a.v1 < 26.9) & (a.v2 > 17) & (a.v2 < 27)
            & (np.isnan(a.gs_kt) | ((a.gs_kt >= 0) & (a.gs_kt < 3))))


def medians(rows):
    return np.array([np.median(rows[key]) for key in CHANNELS])


def load_changes(a):
    """One-second runs. Use five stable samples on each side of a change."""
    if len(a) < 15:
        return
    ok = engine_off(a)
    if not ok.any():
        return
    changes = np.flatnonzero(ok[1:] & ok[:-1] & (np.abs(np.diff(a.amps)) >= 1.6)) + 1
    start = 7
    for i in changes:
        if i < start or i+8 > len(a) or not ok[i-7:i+8].all():
            continue
        before, after = a[i-7:i-2], a[i+3:i+8]
        if any(np.ptp(r.amps) > 1 or np.ptp(r.v1) > .25 or np.ptp(r.v2) > .25
               for r in (before, after)):
            continue
        # Signs of both terms reverse when load is removed. Retain zero
        # and wrong-sign voltage responses. Only the current is the trigger.
        left, right = medians(before), medians(after)
        u, v, di = right-left
        # Reject an unrelated pulse or load reversal in the settling gap.
        gap = a.amps[i-2:i+3]
        if (abs(di) < 2. or min(gap) < min(left[2], right[2])-1.
                or max(gap) > max(left[2], right[2])+1.):
            continue
        start = i+15  # no samples reused by consecutive comparisons
        yield "load" if di < 0 else "unload", {
            "amp_change": di, "v1_change": u, "v2_change": v,
            "v1_mv_per_a": 1000.*u/di, "v2_mv_per_a": 1000.*v/di,
            "v1_abs_error_v": abs(u-di*PATH_OHM),
            "v2_tie_abs_error_v": abs(v-di*(PATH_OHM+TIE_OHM)),
        }


def continuous(ok, seconds):
    """Slices meeting a minimum uninterrupted duration."""
    if len(ok) >= seconds and ok.any():
        edges = np.flatnonzero(np.diff(np.r_[False, ok, False]))
        for i, j in edges.reshape(-1, 2):
            if j-i >= seconds:
                yield slice(i, j)


def plateaus(a):
    """Return eligible consecutive windows, independent of the step filter."""
    parked = engine_off(a) & (a.oil_f >= 0.) & (a.oil_f <= 250.)
    cruise = ((a.rpm > 2300.) & (a.rpm < 2600.) & (a.kias > 105.) & (a.kias < 200.)
              & (a.oil_f > 150.) & (a.oil_f < 250.) & (np.abs(a.amps) < 50.)
              & (a.v1 > 16.) & (a.v1 < 35.) & (a.v2 > 16.) & (a.v2 < 35.))
    for key, valid, seconds in (("cool", parked & (a.oil_f <= 90.), 15),
                                ("warm", parked & (a.oil_f >= 140.), 15),
                                ("cruise", cruise, 60)):
        for part in continuous(valid, seconds):
            yield key, a[part]


def airborne_order(a):
    """Use the order of the indications, without prescribing a diode drop."""
    air = ((a.kias > 80.) & (a.kias < 210.) & (a.gs_kt > 55.) & (a.gs_kt < 300.)
           & (a.rpm > 1800.) & (a.rpm < 2750.) & (np.abs(a.amps) < 70.)
           & (a.v1 > 16.) & (a.v1 < 35.) & (a.v2 > 16.) & (a.v2 < 35.))
    first = (a.v1 >= 27.35) & (a.v1 <= 28.25)
    second = (a.v2 >= 28.30) & (a.v2 <= 29.15)
    for key, valid in (("both_high", first & second), ("v2_lower", first & (a.v2 < a.v1)),
                       ("v1_low", second & (a.v1 < 26.8) & (a.amps < 0.))):
        for part in continuous(valid & air, 30):
            samples = a[part]
            u, v, di = medians(samples)
            yield key, dict(v1=u, v2=v, amps=di, separation=np.median(samples.v1-samples.v2),
                            seconds=len(samples))


def summarize(rows):
    """One value per signal per file in each cohort, equal file weighting."""
    if not rows:
        return {"files": 0}
    by_file = defaultdict(lambda: defaultdict(list))
    for system, number, row in rows:
        for key, x in row.items():
            if not np.isfinite(x):
                raise ValueError("Nonfinite measurement")
            by_file[system, number][key].append(x)
    samples = defaultdict(list)
    for entries in by_file.values():
        for key, values in entries.items():
            samples[key].append(np.median(values))
    return dict(files=len(by_file), events=len(rows), p10_median_p90={
        key: np.percentile(x, [10, 50, 90]).round(4).tolist() for key, x in samples.items()})


def measure(stream):
    result = defaultdict(list)
    systems, files = set(), set()
    segments = samples = 0
    for system, number, a in stream:
        systems.add(system)
        files.add((system, number))
        samples += len(a)
        segments += 1
        for name, row in load_changes(a):
            result[name].append((system, number, row))
        for name, row in airborne_order(a):
            result[name].append((system, number, row))
        for name, rows in plateaus(a):
            u, v, di = medians(rows)
            row = dict(v1=u, v2=v, amps=di, separation=np.median(rows.v1-rows.v2))
            if name != "cruise":
                row.update(full_charge_error_v=OPEN_V+di*PATH_OHM-u,
                           drop_error_v=row["separation"]-DIODE_V)
            result[name].append((system, number, row))
    if not result:
        raise ValueError("No eligible segments")
    groups = []
    for system in sorted(systems):
        groups.append({name: summarize([r for r in rows if r[0] == system])
                       for name, rows in sorted(result.items())})
    return dict(coverage=dict(files=len(files), systems=len(systems), runs=segments, seconds=samples),
                all_files={key: summarize(values) for key, values in result.items()},
                by_system=groups)


def records(roots, counts):
    for i, (key, samples) in enumerate(g.recordings(roots, counts, defaultdict(Counter), defaultdict(Counter))):
        for run in g.continuous(samples):
            yield key, i, np.rec.fromarrays([[r[k] for r in run] for k in FIELDS], names=FIELDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report path")
    counts = Counter()
    result = measure(records(args.recordings, counts))
    result["input"] = dict(counts)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    print(result["coverage"], {k: v["files"] for k, v in result["all_files"].items()})


if __name__ == "__main__":
    main()
