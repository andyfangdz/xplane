"""Compare private GIFD engine traces with replayed Field trials.

The recorded percent-power field is interpreted as a fraction. A comparison
of indicated power with shaft power is not an independent torque measurement.
A fall in flow at steady MAP and rpm does not identify a mixture command.
No paths, times, tail numbers, device IDs or individual traces are exported.
"""
import argparse
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
from statistics import median

import matrix_review
import reference_garmin as g


EXTRA = {"E1 %Pwr": ("power_fraction", "%")}
LIMITS = {"pa_ft": 500., "map_inhg": .5, "rpm": 50., "oat_c": 5., "gph": .5}
SWEEPS = (15, 30, 60)


def cruise_points(paths):
    """Require a complete, unmixed set. Retain any genuine POH misses."""
    cards = [r for r in matrix_review.matrix.BY_NAME.values() if r["name"].startswith("cr")]
    samples = []
    attempts = []
    for p in paths:
        card = json.loads(p.read_bytes())
        name = p.parent.name.split("__")[0]
        attempts.append(("", name, card))
        samples.append(card["samples"])
    result = matrix_review.review(attempts, cards)
    if (result["missing"] or len(result["attempts"]) != len(cards)
            or any(r["result"] == "rejected" or r["metric"] != "ktas" for r in result["attempts"])):
        raise ValueError("Use exactly one replayable flight for each cruise point")
    return [{k: median(s[k] for s in group) for k in (*LIMITS, "power_pct", "ktas")}
            for group in samples]


def cruise(r):
    return (105 <= r["kias"] <= 166 and 1200 <= r["pa_ft"] <= 15000
            and 16 <= r["map_inhg"] <= 28.5 and 2400 <= r["rpm"] <= 2750
            and abs(r["fpm"]) <= 150 and abs(r["bank"]) <= 5
            and 6 <= r["gph"] <= 21 and math.isfinite(r["oat_c"]))


def width(rows, key):
    values = [r[key] for r in rows]
    return max(values)-min(values)


def cruise_holds(run):
    """Disjoint 15-second windows from the beginning of each eligible run."""
    for use, group in groupby(run, cruise):
        if not use:
            continue
        streak = list(group)
        for i in range(0, len(streak)-14, 15):
            block = streak[i:i+15]
            if (width(block, "map_inhg") <= .6 and width(block, "rpm") <= 45
                    and width(block, "gph") <= .5):
                yield block


def closest(block, points, scale=1.):
    measured = {k: median(r[k] for r in block) for k in LIMITS}
    best = None
    for point in points:
        if abs(point["pa_ft"]-measured["pa_ft"]) > LIMITS["pa_ft"]*scale:
            continue
        offsets = {k: point[k]-measured[k] for k in LIMITS}
        if any(abs(v) > scale*LIMITS[k] for k, v in offsets.items()):
            continue
        score = sum((v/LIMITS[k])**2 for k, v in offsets.items())
        if best is None or score < best[0]:
            best = score, point, offsets
    return best


def power_pair(block, best):
    """Only read the outcome fields after selection, including within the file."""
    if not all(0 < r["power_fraction"] <= 1.2 for r in block):
        return None
    _, sim, offsets = best
    indicated = 100*median(r["power_fraction"] for r in block)
    delta = sim["power_pct"]-indicated
    point = dict(indicated_pct=indicated, shaft_pct=sim["power_pct"],
                 delta_pp=delta, absolute_pp=abs(delta), **{"difference_"+k: v for k, v in offsets.items()})
    if all(90 <= r["ktas"] <= 200 for r in block):
        point["delta_ktas"] = sim["ktas"]-median(r["ktas"] for r in block)
    return point


def airborne(r):
    return (100 <= r["kias"] <= 166 and abs(r["bank"]) <= 10 and 1500 <= r["pa_ft"] <= 12000
            and 2400 <= r["rpm"] <= 2750 and 18 <= r["map_inhg"] <= 27.5 and 6 <= r["gph"] <= 21)


def fall(flow):
    """At least 0.8 US gal/h, limited reversals and no single abrupt cutoff."""
    change = median(flow[:3])-median(flow[-3:])
    if change < .8:
        return None
    delta = [b-a for a, b in pairwise(flow)]
    if min(delta) < -1.5 or max(delta) > .2 or sum(max(0., d) for d in delta) > .4:
        return None
    return change


def strongest_sweeps(run, selected):
    for use, group in groupby(run, airborne):
        if not use:
            continue
        block = list(group)
        for seconds in SWEEPS:
            for i in range(len(block)-seconds):
                end = i+seconds
                if block[i]["gph"]-block[end]["gph"] < .6:
                    continue
                chunk = block[i:end+1]
                d = fall([r["gph"] for r in chunk])
                if (d and d > selected.get(seconds, (0.,))[0] and width(chunk, "rpm") <= 60
                        and width(chunk, "map_inhg") <= .5):
                    selected[seconds] = d, chunk


def peaks(flow, temperatures):
    """Require four resolved rises and falls. Measure ambiguity at the tops.

    A channel's peak time is the first exact maximum. The 5 F band spans
    the earliest and latest samples near that maximum, including any gaps.
    If those bands overlap, a distinct order may just reflect small changes.
    """
    if (len(flow) < 7 or len(flow) != len(temperatures)
            or any(len(row) != 4 or any(not 950 <= x <= 1690 for x in row) for row in temperatures)
            or not all(6 <= x <= 21 for x in flow)):
        return None
    series = list(zip(*temperatures, strict=True))
    high = [max(values) for values in series]
    times = [values.index(top) for values, top in zip(series, high)]
    rise = min(top-max(values[:3]) for values, top in zip(series, high))
    drop = min(top-max(values[-3:]) for values, top in zip(series, high))
    if rise < 5 or drop < 5:
        return None
    bands = [[i for i, x in enumerate(values) if top-x <= 5] for values, top in zip(series, high)]
    gap = max(0, max(b[0] for b in bands)-min(b[-1] for b in bands))
    return dict(min_rise_f=rise, min_drop_f=drop, span_s=max(times)-min(times),
                separated_s=gap, flow_span=max(flow[i] for i in times)-min(flow[i] for i in times),
                first_unique=int(times.count(min(times)) == 1))


def simulated_sweep(log):
    """Sample the last 15 seconds of an ASSIST card from 25 clock origins.

    The trace records EGT and flow through the sweep. It does not give
    continuous MAP and RPM. Only the timing calculation can be repeated.
    """
    import lean_check as lc

    rows = log["trace"]
    if (log["status"] != "captured" or log.get("error") or log["version"] < 138
            or any(not 0 < b["time"]-a["time"] <= 1.5 for a, b in pairwise(rows))
            or not log.get("post_sweep")
            or lc.confirmed_window([r for r in rows if r["assist"]]) != log["post_sweep"]
            or any(not abs(log["restored"][key]-log["initial"][key]) <= .001
                   for key in (*lc.e.RESTORE, lc.e.ASSIST_ON, lc.e.STAGE, lc.t.MIXTURE))):
        raise ValueError("Expected a completed, restored ASSIST sweep")
    offsets = []
    for n in range(25):
        ticks = [rows[-1]["time"]-n/25-15+i for i in range(16)]
        window = [next(r for r in rows if r["time"] >= tick) for tick in ticks]
        delay = max(r["time"]-tick for r, tick in zip(window, ticks))
        if ticks[0] < rows[0]["time"] or delay >= 1. or not all(
                a["time"] < b["time"] for a, b in pairwise(window)):
            raise ValueError("Missing simulator cadence")
        flow = [r["gph"] for r in window]
        offsets.append(dict(phase=n, fall=fall(flow), max_delay_s=delay,
                            peaks=peaks(flow, [r["egt_f"] for r in window])))
    return offsets


def windows(rows, counts, points):
    best = {}
    selected = {}
    for run in g.continuous(rows):
        strongest_sweeps(run, selected)
        if points:
            for block in cruise_holds(run):
                counts["steady_cruise"] += 1
                for label, scale in (("power", 1.), ("tight", .5)):
                    candidate = closest(block, points, scale)
                    if candidate and (label not in best or candidate[0] < best[label][0][0]):
                        best[label] = candidate, block
    for label, (candidate, block) in best.items():
        point = power_pair(block, candidate)
        if point:
            yield label, point
        else:
            counts[label+"_unusable"] += 1
    for seconds, (difference, chunk) in selected.items():
        label = f"fall_{seconds}"
        counts[label+"_eligible"] += 1
        flow = [r["gph"] for r in chunk]
        temps = [[r[f"egt{i}_f"] for i in range(1, 5)] for r in chunk]
        if any(not 950 <= x <= 1690 for row in temps for x in row):
            counts[label+"_temperature_unusable"] += 1
            continue
        result = peaks(flow, temps)
        if result:
            counts[label+"_separated"] += int(result["separated_s"] > 0)
            counts[label+"_simultaneous"] += int(result["span_s"] == 0)
            yield label, dict(result, drop_gph=difference)


def analyze(roots, points=()):
    def select(rows, counts):
        yield from windows(rows, counts, points)

    return g.aggregate(roots, select, extra=EXTRA)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("--cruise", type=Path, action="append",
                   help="One replayable trial.json per cruise point. Omit for EGT timing alone.")
    p.add_argument("--sweep", type=Path, help="Simulator lean.json with a confirmed post-sweep hold")
    args = p.parse_args()
    templates = cruise_points(args.cruise) if args.cruise else ()
    result = analyze(args.folders, templates)
    if args.sweep:
        result["simulator"] = simulated_sweep(json.loads(args.sweep.read_bytes()))
    print(json.dumps(result, indent=2, allow_nan=False))
