"""Check approach fuel flow on the same recorded windows as the four pitch stops.

The primary comparison matches by pressure and reports flow and RPM.
Tighter flow subsets and alternative interpolations are diagnostics.
Never infer a lever position or extrapolate an unobserved power setting.
"""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path

import reference_propeller as p


def inverse(points, field, reading):
    """At the normal 6.5 degree stop, find the pressure at the given RPM or flow."""
    if (field not in ("rpm", "gph") or len(points) != len(p.power.LEVELS)
            or not all(math.isfinite(r[k]) for r in points for k in (field, "map_inhg"))
            or not all(a[field] < b[field] and a["map_inhg"] < b["map_inhg"] for a, b in pairwise(points))):
        raise ValueError("Cannot invert this series")
    for a, b in pairwise(points):
        if a[field] <= reading <= b[field]:
            f = (reading-a[field])/(b[field]-a[field])
            pressure = a["map_inhg"]+f*(b["map_inhg"]-a["map_inhg"])
            return dict(p.at_pressure(points, pressure), map_inhg=pressure)


def alternatives(point, series, matched):
    """Compare the same observation at measured pressure and each available inverse."""
    if not math.isfinite(point.get("gph", math.nan)) or point["gph"] <= 0:
        return
    if not math.isfinite(point.get("fpm", math.nan)):
        return
    recorded = point["rpm"]
    flow = point["gph"]
    fixed = series[6.5]
    row = dict(matched, recorded_gph=flow, recorded_fpm=point["fpm"])
    # Descriptive only. The denominator already contains the RPM being compared.
    rpm = recorded+row["s65_rpm"]
    row["flow_scaled_delta"] = flow*(rpm/recorded-1.)
    row["flow_remainder"] = row["s65_gph"]-row["flow_scaled_delta"]
    row["flow_per_revolution_pct"] = 100*((flow+row["s65_gph"])*recorded/(flow*rpm)-1.)
    yield "flow", row
    if all(row[f"s{round(s*10)}_abs_fpm"] <= 100. for s in p.power.STOPS):
        yield "sink", row
        if row["s65_abs_gph"] <= .5:
            yield "close", row
            if row["s65_abs_gph"] <= .25:
                yield "tight", row
        if all(row[f"s{round(s*10)}_abs_gph"] <= .5 for s in p.power.STOPS):
            yield "common", row
    for axis in ("rpm", "gph"):
        alt = inverse(fixed, axis, point[axis])
        if alt is None or any(not abs(point[k]-alt[k]) <= lim for k, lim in p.BOUNDS.items()):
            continue
        adjusted = dict(row)
        for field in ("map_inhg", "rpm", "fpm", "gph"):
            adjusted["new_"+field] = alt[field]-point[field]
            adjusted["new_abs_"+field] = abs(adjusted["new_"+field])
        yield "at_"+axis, adjusted


def analyze(roots, checked):
    tables = p.tables(checked)

    def windows(rows, counts):
        for phase, obs in p.band.windows(rows, counts, []):
            if phase != "final":
                continue
            yield phase, obs
            for weight, series in tables.items():
                base = p.compare(obs, series)
                if base:
                    yield str(weight), base
                    for label, fields in alternatives(obs, series, base):
                        yield f"{weight}_{label}", fields

    return p.gifd.aggregate(roots, windows, extra=p.band.EXTRA)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--flight", type=Path, required=True, action="append")
    args = parser.parse_args()
    comparison = p.power.review(json.loads(f.read_bytes()) for f in args.flight)
    print(json.dumps(analyze(args.folders, comparison), indent=2, allow_nan=False))
