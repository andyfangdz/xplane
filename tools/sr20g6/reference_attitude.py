"""Check approach pitch with two descent-rate channels and an airborne reference.

Private GIFD files only. A pitch minus path estimate assumes negligible
vertical wind. It is neither an angle-of-attack reading nor a flap sensor.
The paired comparison removes a fixed pitch offset within one recording.
"""
import argparse
import itertools
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as gifd


EXTRA = {
    "VSpdG": ("fpm_g", "fpm"),
    "NormAc": ("normal", "G"),
    "WndSpd": ("wind_kt", "kt"),
    "FQtyL": ("left_gal", "gals"),
    "FQtyR": ("right_gal", "gals"),
}


def relative(pitch, ktas, fpm):
    """Pitch less the path angle, with true speed as the magnitude."""
    if not all(math.isfinite(v) for v in (pitch, ktas, fpm)) or ktas <= 0:
        raise ValueError("Missing attitude or speed")
    sine = fpm * .3048 * 60 / (ktas * 1852)
    if abs(sine) >= 1:
        raise ValueError("Invalid vertical speed")
    return pitch - math.degrees(math.asin(sine))


def slope(rows):
    """Least squares slope of KIAS over contiguous one-second samples."""
    center = (len(rows)-1) * .5
    return (sum((i-center)*r["kias"] for i, r in enumerate(rows))
            / sum((i-center)**2 for i in range(len(rows))))


def usable(r):
    return (.90*r["kias"] <= r["ktas"] <= 1.27*r["kias"]
            and math.isfinite(r["pitch"]) and abs(r["fpm_g"]) < 2000)


def summarize(rows):
    """Take median differences, never the difference of marginal medians."""
    sensor = [relative(r["pitch"], r["ktas"], r["fpm"]) for r in rows]
    second = [relative(r["pitch"], r["ktas"], r["fpm_g"]) for r in rows]
    result = dict(readings=len(rows), indicated_deg=median(sensor), second_deg=median(second),
                  shift_deg=median(b-a for a, b in zip(sensor, second)),
                  speed_trend_kt_s=slope(rows))
    for field in ("pitch", "fpm", "fpm_g", "ktas", "kias", "wind_kt", "rpm", "map_inhg", "gph"):
        if all(math.isfinite(r[field]) for r in rows):
            result[field] = median(r[field] for r in rows)
    if all(0 <= r[side] <= 30 for r in rows for side in ("left_gal", "right_gal")):
        result["indicated_gal"] = median(r["left_gal"]+r["right_gal"] for r in rows)
    return result


def fast(r):
    return (125 <= r["kias"] <= 135 and 1800 <= r["pa_ft"] <= 6500
            and abs(r["fpm"]) <= 120 and abs(r["bank"]) <= 5
            and 20 <= r["map_inhg"] <= 26 and 2400 <= r["rpm"] <= 2600
            and abs(r["fpm_g"]-r["fpm"]) <= 80 and usable(r))


def previous(rows, crossing):
    """Last qualifying group in the same run, after any earlier low speed."""
    start = max(0, crossing-1800)
    end = crossing-45
    for i in range(crossing-1, start-1, -1):
        if not rows[i]["kias"] >= 52:
            start = i+1
            break
    groups = (list(g) for good, g in itertools.groupby(reversed(rows[start:end]), fast) if good)
    return next((g[::-1] for g in groups if len(g) >= 10), [])


def paired(hold, reference):
    result = {}
    for source in ("indicated", "second"):
        key = source+"_deg"
        result["final_"+key] = hold[key]
        result["fast_"+key] = reference[key]
        result["delta_"+key] = hold[key]-reference[key]
    return dict(result, fast_kias=reference["kias"], approach_kias=hold["kias"])


def windows(rows, counts):
    for run in gifd.continuous(rows):
        for i in range(45, len(run)-60):
            if not gifd.arrival(run, i):
                continue
            counts["arrivals"] += 1
            if run[i]["pa_ft"] > 500 or not 17 <= run[i]["oat_c"] <= 27:
                continue
            selected = gifd.approach_hold(run[i-45:i-6])
            if not selected:
                continue
            counts["stable"] += 1
            if not all(usable(r) for r in selected):
                counts["missing_second"] += 1
                continue
            result = summarize(selected)
            yield "approach", result
            quiet = (abs(result["speed_trend_kt_s"]) <= .5 and
                     all(abs(r["fpm"]-r["fpm_g"]) <= 80 and abs(r["normal"]) <= .08
                         for r in selected))
            if quiet:
                yield "quiet", result
                if all(0 <= r["wind_kt"] <= 8 for r in selected):
                    yield "quiet_wind", result
            prev = previous(run, i)
            if prev:
                pair = paired(result, summarize(prev))
                yield "paired", pair
                if quiet:
                    yield "paired_quiet", pair


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="Local CSV or ZIP collections")
    args = parser.parse_args()
    print(json.dumps(gifd.aggregate(args.folders, windows, extra=EXTRA), indent=2, allow_nan=False))
