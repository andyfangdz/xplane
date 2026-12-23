"""Sensitivity of the recorded power comparison to the pre-event window.

Retain every original observation. For a separate comparison require five
additional seconds of descent immediately before its original 19 seconds.
The six physical matching limits and the 2,600 RPM crossing stay fixed.
"""
import argparse
from bisect import bisect_left
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import median

import reference_reversal as rr

g, wr = rr.g, rr.wr
EXTRA = 5


def energy(rows):
    """Pressure and true-airspeed height at the two five-second endpoints."""
    pairs = []
    for block in (rows[:EXTRA], rows[-5:]):
        if not all(30. < r.get("ktas", math.nan) < 180. and math.isfinite(r["pa_ft"]) for r in block):
            return {}
        pairs.append((median(r["pa_ft"] for r in block),
                      median((r["ktas"]*wr.t.MPS)**2/(2*9.80665*.3048) for r in block)))
    dz, dv = (after-before for before, after in zip(*pairs))
    return dict(pressure_ft=dz, speed_ft=dv, energy_ft=dz+dv)


def entry(rows, original):
    """One contiguous 24 s window with the original crossing at index 11."""
    prior = rows[:EXTRA]
    if (len(rows) != EXTRA+19
            or not all(1000 < r["rpm"] < 2600 and 68 <= r["kias"] <= 95 and abs(r["bank"]) < 18
                       and all(math.isfinite(r[k]) for k in ("fpm", "pitch", "pa_ft")) for r in prior)
            or not -900 <= median(r["fpm"] for r in prior) <= -160):
        return
    data = {k: v for k, v in original.items()
            if not k.startswith("earlier_") and k not in ("rise_s", "rpm_minus_high_s")}
    data.update(energy(rows))
    for field in ("kias", "rpm", "fpm", "pitch", "map_inhg", "gph", "oat_c"):
        values = [r.get(field, math.nan) for r in prior]
        if all(math.isfinite(v) for v in values):
            data["earlier_"+field] = median(values)
            data["range_"+field] = max(values)-min(values)
    if "earlier_map_inhg" in data and "later_map_inhg" in data:
        measured = rr.pressure(rows, data["earlier_map_inhg"], data["later_map_inhg"])
        if measured:
            # pressure() indexes the shorter window at second 6.
            measured["rpm_minus_high_s"] += EXTRA
            data.update(measured)
    return data


def cases(rows):
    """Use the original selector for each possible crossing, including early ones."""
    for i in range(6, len(rows)-12):
        if not rows[i-1]["rpm"] < 2600 <= rows[i]["rpm"]:
            continue
        for label, original in rr.changes(rows[i-6:i+13]):
            if label == "low":
                preceding = entry(rows[i-6-EXTRA:i+13], original) if i >= 6+EXTRA else None
                yield original, preceding


def sample(card):
    """Preserve the exact original 32 ticks and add earlier ticks on the same grid."""
    final, climb = wr.segments(card)
    rows = final+climb
    times = [r["time"] for r in rows]
    values = defaultdict(list)
    for offset in range(rr.OFFSETS):
        start = final[-1]["time"]-8.+offset/rr.OFFSETS
        selected = [rows[bisect_left(times, start+sec)] for sec in range(-EXTRA, 32)]
        if any(not 0 <= row["time"]-(start+sec) <= .21
               for sec, row in enumerate(selected, -EXTRA)):
            raise ValueError("Missing recorder tick")
        points = list(cases([dict(r, gph=r["fuel_kg_s"]*600/wr.t.KG, ktas=r["tas_mps"]/wr.t.MPS)
                             for r in selected]))
        if len(points) != 1 or points[0][1] is None:
            raise ValueError("Need one low-altitude extended event at every offset")
        for key, value in points[0][1].items():
            values[key].append(value)
    return {k: median(v) for k, v in values.items() if len(v) == rr.OFFSETS}


def intersection(series):
    """Closed intervals for a single recorder event to fit every lever speed."""
    if set(series) != set(wr.RAMPS):
        raise ValueError("Incomplete ramp family")
    bounds = {}
    for key, limit in rr.LIMITS.items():
        fields = [r.get(key, math.nan) for r in series.values()]
        if not all(math.isfinite(v) for v in fields):
            raise ValueError("Missing simulator value for "+key)
        lo, hi = max(fields)-limit, min(fields)+limit
        bounds[key] = [lo, hi] if lo <= hi else None
    return bounds


def families(cards):
    report = wr.review(cards)
    if report["missing"]:
        raise ValueError("Use all twelve flights")
    old, new = defaultdict(dict), defaultdict(dict)
    for card in cards:
        recording = rr.sample(card)
        if recording["eligible"] != rr.OFFSETS:
            raise ValueError("Incomplete original offset coverage")
        group = f"w{recording['case'][0]}_p{recording['path']}"
        ramp = recording["ramp"]
        old[group][ramp] = {k: v["median"] for k, v in recording["data"].items() if v["n"] == rr.OFFSETS}
        new[group][ramp] = sample(card)
    return dict(new), {k: intersection(v) for k, v in old.items()}


def windows(rows, stats, groups):
    for continuous in g.continuous(rows):
        for original, data in cases(continuous):
            yield "low", original
            if data is None:
                continue
            yield "extended", data
            matches = 0
            for label, series in groups.items():
                misses = [key for key, limit in rr.LIMITS.items()
                          if any(not abs(r[key]-data.get(key, math.nan)) <= limit for r in series.values())]
                stats[label+"_misses_"+str(len(misses))] += 1
                for key in misses:
                    stats[label+"_out_"+key] += 1
                if misses:
                    continue
                comparison = rr.compare(data, series)
                if comparison is None:
                    raise ValueError("Inconsistent event match")
                for field in ("pressure_ft", "speed_ft", "energy_ft"):
                    if field in data and all(field in s for s in series.values()):
                        for ramp, s in series.items():
                            comparison[f"r{ramp}_{field}"] = s[field]-data[field]
                matches += 1
                combined = {**data, **comparison}
                yield label, combined
                if all(abs(s["later_kias"]-data["later_kias"]) <= rr.LIMITS["earlier_kias"]
                       for s in series.values()):
                    yield label+"_speed", combined
            if matches:
                yield "matched", dict(data, families=matches)


def analyze(roots, cards):
    groups, original = families(cards)
    updated = {k: intersection(v) for k, v in groups.items()}
    result = g.aggregate(roots, lambda rows, stats: windows(rows, stats, groups))
    return dict(result, flights=groups, limits=rr.LIMITS, original_bounds=original, extended_bounds=updated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--flight", action="append", required=True, type=Path,
                        help="One warm_reversal JSON per option")
    args = parser.parse_args()
    cards = [json.loads(p.read_bytes()) for p in args.flight]
    print(json.dumps(analyze(args.folders, cards), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
