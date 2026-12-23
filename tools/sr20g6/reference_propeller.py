"""Compare warm approach RPM at matched manifold pressure without selecting by RPM.

All matched stops for a given loading share the same logged windows.
These comparisons do not fit a blade angle or change any aircraft files.
"""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path

import approach_power as power
import reference_band as band
import reference_garmin as gifd


BOUNDS = {"kias": 2., "ktas": 3., "pa_ft": 1200., "oat_c": 5.}
MEASURED = (*BOUNDS, "rpm", "gph", "fpm", "relative_deg")


def at_pressure(points, pressure):
    """Use adjacent measured settings in sweep order, never extrapolate."""
    if (len(points) != len(power.LEVELS)
            or not all(b["map_inhg"] > a["map_inhg"] for a, b in pairwise(points))):
        raise ValueError("Expected the complete ordered manifold-pressure sweep")
    for low, high in pairwise(points):
        if low["map_inhg"] <= pressure <= high["map_inhg"]:
            portion = (pressure-low["map_inhg"])/(high["map_inhg"]-low["map_inhg"])
            return {key: low[key]+portion*(high[key]-low[key]) for key in MEASURED}


def tables(checked):
    if checked["missing"]:
        raise ValueError("Use the full set before comparing with recordings")
    result = {}
    for weight, cg in power.CASES:
        rows = {s["stop"]: list(reversed(s["points"])) for s in checked["runs"]
                if tuple(s["case"]) == (weight, cg) and not s["reverse"]}
        if set(rows) != set(power.STOPS):
            raise ValueError("Missing comparison stop")
        for points in rows.values():
            if [r["target"] for r in points] != list(reversed(power.LEVELS)):
                raise ValueError("Expected the descending sweep")
        result[weight] = rows
    return result


def compare(point, series):
    """Match every stop before computing differences. Keep signs and magnitudes."""
    if (not all(math.isfinite(point.get(k, math.nan)) for k in (*BOUNDS, "map_inhg", "rpm",
                                                               "map_span_inhg", "speed_trend_kt_s"))
            or point["rpm"] <= 0. or point["map_span_inhg"] > 1. or abs(point["speed_trend_kt_s"]) > .5):
        return
    predictions = {k: at_pressure(points, point["map_inhg"]) for k, points in series.items()}
    if any(p is None or any(not abs(p[k]-point[k]) <= bound for k, bound in BOUNDS.items())
           for p in predictions.values()):
        return
    result = dict(recorded_rpm=point["rpm"], pressure=point["map_inhg"], speed=point["kias"])
    for stop in power.STOPS:
        name = f"s{round(stop*10)}_"
        row = predictions[stop]
        for k in ("rpm", "fpm", "gph", "ktas", "pa_ft", "oat_c"):
            if math.isfinite(point.get(k, math.nan)):
                result[name+k] = row[k]-point[k]
                result[name+"abs_"+k] = abs(row[k]-point[k])
        result[name+"change_rpm"] = row["rpm"]-predictions[6.5]["rpm"]
        result[name+"change_fpm"] = row["fpm"]-predictions[6.5]["fpm"]
    return result


def windows(rows, counts, series):
    for phase, point in band.windows(rows, counts, []):
        if phase != "final":
            continue
        yield phase, point
        for weight, sweeps in series.items():
            compared = compare(point, sweeps)
            if compared:
                yield str(weight), compared
                if all(compared[f"s{round(s*10)}_abs_fpm"] <= 100. for s in power.STOPS):
                    yield f"{weight}_sink", compared


def analyze(roots, checked):
    series = tables(checked)
    return gifd.aggregate(roots, lambda rows, counts: windows(rows, counts, series), extra=band.EXTRA)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="+", help="Local private GIFD collections")
    p.add_argument("--flight", type=Path, required=True, action="append",
                   help="approach-power.json from each trial")
    args = p.parse_args()
    result = power.review(json.loads(f.read_bytes()) for f in args.flight)
    print(json.dumps(analyze(args.folders, result), indent=2, allow_nan=False))
