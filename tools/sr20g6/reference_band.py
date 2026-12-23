"""Match two speeds within a flight, preserving the recorder's original windows.

The stations define a finite collection of simulator examples. The smallest
and largest readings do not bound arbitrary aircraft or flight conditions.
No individual recording, location, time or aircraft identifier is exported.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import median

import attitude_card as ac
import matrix
import reference_attitude as a
import reference_garmin as g
from trim_review import interpolate


EXTRA = dict(a.EXTRA, AltGPS=("gps_ft", "ft wgs"))
BANDS = {"fast": ("slow_clean", "fast", "quick_clean"),
         "final": ("slow_final", "final", "quick_final")}
ENGINE_LIMITS = {"kias": 2., "ktas": 3., "map_inhg": .5, "oat_c": 5., "pa_ft": 1000.}


def held_out(points, field, reciprocal):
    """Check the interpolation using the middle observation as a withheld point."""
    low, middle, high = points
    x, want, y = (point[field] for point in points)
    if not 0 < x < want < y:
        raise ValueError("Unordered speed comparison")
    t = (want-x)/(y-x)
    if reciprocal:
        t *= y/want
    return low["relative_deg"]+t*(high["relative_deg"]-low["relative_deg"])-middle["relative_deg"]


def check_descent(rows):
    """Check the full 90 s descent, including the sample bracketing its start."""
    start = len(rows)-1
    while start > 0 and rows[-1]["time"]-rows[start]["time"] < 90.:
        start -= 1
    if not rows or not 90. <= rows[-1]["time"]-rows[start]["time"] <= 90.21:
        raise ValueError("Missing full 90-second warm descent")
    portion = rows[start:]
    for r in portion:
        goal = -math.sin(math.radians(3))*r["tas_mps"]/.00508
        if not (abs(r["fpm"]-goal) < 26 and abs(r["kias"]-82.) < .8 and abs(r["g"]-1.) < .04
                and abs(r["Q"]) < .6 and abs(r["bank"]) < 2. and abs(r["flaps"]-1.) < .005
                and abs(r["mixture"]-1.) < .005):
            raise ValueError("Warm descent left the stable band")
    return dict(seconds=portion[-1]["time"]-portion[0]["time"], samples=len(portion),
                max_speed_error_kt=max(abs(r["kias"]-82.) for r in portion),
                max_path_error_deg=max(abs(ac.m.path_angle(r)+3.) for r in portion))


def replay(cards):
    cards = list(cards)
    review = ac.review(cards)
    review["long_descents"] = [check_descent([r for r in card["trace"] if r["phase"] == "quick_final"])
                               for card in cards]
    return review


def grid(review):
    if review["missing"] or len(review["flights"]) != len(ac.CASES):
        raise ValueError("Use all warm speed trials from one aircraft")
    groups = []
    errors = []
    density_errors = []
    for flight in review["flights"]:
        if set(flight["holds"]) != set(ac.SPEEDS):
            raise ValueError("Expected a warm flight with both speed ranges")
        bands = {k: [flight["holds"][name] for name in names] for k, names in BANDS.items()}
        for key, points in bands.items():
            for row in points:
                predicted = .5*matrix.density(row["pa_ft"], row["oat_c"])*row["tas_mps"]**2
                density_errors.append(100*(predicted/row["q_pa"]-1))
            errors.append(dict(case=flight["case"], phase=key,
                               kias=held_out(points, "kias", False),
                               q_pa=held_out(points, "q_pa", False),
                               inverse=held_out(points, "q_pa", True)))
        groups.append(bands)
    if (not all(math.isfinite(v) for v in density_errors)
            or max(map(abs, density_errors)) > 2.):
        raise ValueError("Atmosphere calculation differs from simulator")
    return groups, dict(identity=review["identity"], withheld=errors,
                        largest_pressure_error_pct=max(density_errors, key=abs))


def height_rate(rows, field):
    """Least squares change in feet per minute over consecutive seconds."""
    if len(rows) < 2:
        raise ValueError("Altitude slope needs consecutive observations")
    center = (len(rows)-1) / 2
    return 60*sum((i-center)*r[field] for i, r in enumerate(rows)) / sum(
        (i-center)**2 for i in range(len(rows)))


def measure(rows):
    point = a.summarize(rows)
    if "map_inhg" in point:
        pressures = [r["map_inhg"] for r in rows]
        point["map_span_inhg"] = max(pressures)-min(pressures)
    for key in ("pa_ft", "oat_c"):
        if all(math.isfinite(r[key]) for r in rows):
            point[key] = median(r[key] for r in rows)
    if all(-1500 <= r["pa_ft"] <= 8000 and -45 <= r["oat_c"] <= 55 for r in rows):
        point["q_pa"] = median(.5*matrix.density(r["pa_ft"], r["oat_c"])*(r["ktas"]*1852/3600)**2
                               for r in rows)
    for label, key in (("gps", "gps_ft"), ("pressure", "pa_ft")):
        if all(-1500 <= r[key] <= 8000 for r in rows):
            rate = height_rate(rows, key)
            if abs(rate-point["fpm_g"]) <= 500:
                point[label+"_rate"] = rate
                point[label+"_deg"] = a.relative(point["pitch"], point["ktas"], rate)
    return point


def compare(earlier, final, groups, field, *, reciprocal=False):
    """Inside every observed interval, return one prediction for each station load."""
    if not groups or field not in earlier or field not in final:
        return []
    changes = []
    for band in groups:
        angles = []
        for label, hold in (("fast", earlier), ("final", final)):
            points = band[label]
            if not points[0][field] <= hold[field] <= points[-1][field]:
                return []
            angles.append(interpolate(points, field, hold[field], reciprocal=reciprocal))
        changes.append(angles[1]-angles[0])
    return changes


def match(earlier, final, groups):
    """A positive residual means a larger change in the simulated angle."""
    out = a.paired(final, earlier)
    for label, hold in (("fast", earlier), ("final", final)):
        for key in ("q_pa", "pa_ft", "oat_c", "rpm", "map_inhg", "gph", "indicated_gal", "readings"):
            if key in hold:
                out[label+"_"+key] = hold[key]
    for name in ("gps", "pressure"):
        key = name+"_deg"
        if key in earlier and key in final:
            out["delta_"+key] = final[key]-earlier[key]
    for name, field in (("ias", "kias"), ("q", "q_pa"), ("inverse", "q_pa")):
        changes = compare(earlier, final, groups, field, reciprocal=name == "inverse")
        if not changes:
            continue
        out[name+"_min_deg"] = min(changes)
        out[name+"_max_deg"] = max(changes)
        for ref in ("indicated", "second", "gps", "pressure"):
            target = "delta_"+ref+"_deg"
            if target in out:
                out[name+"_low_minus_"+ref] = min(changes)-out[target]
                out[name+"_high_minus_"+ref] = max(changes)-out[target]
        low = out[name+"_low_minus_second"]
        high = out[name+"_high_minus_second"]
        out[name+"_distance_deg"] = low if low > 0 else high if high < 0 else 0.
    return out


def engine(measured, groups, *, require_flow=False):
    """Nearest 78-kt run by atmosphere, speed and MAP. RPM plays no part."""
    limits = dict(ENGINE_LIMITS, gph=.5) if require_flow else ENGINE_LIMITS
    if any(not math.isfinite(measured.get(k, math.nan)) for k in (*limits, "rpm")):
        return
    choices = []
    for band in groups:
        source = band["final"][1]
        target = dict(source, ktas=source["tas_mps"]*3600/1852,
                      gph=source["fuel_kg_s"]*600/.45359237)
        delta = {k: target[k]-measured[k] for k in limits}
        if all(abs(v) <= limits[k] for k, v in delta.items()):
            choices.append((sum((v/limits[k])**2 for k, v in delta.items()), target))
    if not choices:
        return
    _, selected = min(choices, key=lambda item: item[0])
    out = dict(choices=len(choices), recorded_rpm=measured["rpm"], simulated_rpm=selected["rpm"],
               delta_rpm=selected["rpm"]-measured["rpm"],
               low_rpm=min(p["rpm"] for _, p in choices)-measured["rpm"],
               high_rpm=max(p["rpm"] for _, p in choices)-measured["rpm"])
    for name in (*ENGINE_LIMITS, "gph"):
        if math.isfinite(measured.get(name, math.nan)):
            out["delta_"+name] = selected[name]-measured[name]
    return out


def windows(rows, counts, groups):
    for run in g.continuous(rows):
        for i in range(45, len(run)-60):
            if (not g.arrival(run, i) or run[i]["pa_ft"] > 500
                    or not 17 <= run[i]["oat_c"] <= 27):
                continue
            hold = g.approach_hold(run[i-45:i-6])
            if not hold or not all(a.usable(r) for r in hold):
                continue
            measured = measure(hold)
            yield "final", measured
            if groups:
                for flow in (False, True):
                    entry = engine(measured, groups, require_flow=flow)
                    if entry:
                        label = "engine_flow" if flow else "engine"
                        yield label, entry
                        if abs(measured["speed_trend_kt_s"]) <= .5 and measured["map_span_inhg"] <= 1.:
                            yield label+"_stable", entry
            prev = a.previous(run, i)
            if not prev:
                continue
            point = match(measure(prev), measured, groups)
            yield "paired", point
            if "q_min_deg" in point:
                counts["within_pressure"] += 1
            if "ias_min_deg" in point:
                counts["within_speed"] += 1
            if (abs(measured["speed_trend_kt_s"]) <= .5 and
                    all(abs(r["fpm"]-r["fpm_g"]) <= 80 and abs(r["normal"]) <= .08 for r in hold)):
                yield "paired_quiet", point


def analyze(roots, review):
    groups, summary = grid(review)
    summary["long_descents"] = review["long_descents"]
    results = g.aggregate(roots, lambda rows, n: windows(rows, n, groups), extra=EXTRA)
    return dict(results, simulator=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="Private GIFD folders")
    parser.add_argument("--flight", type=Path, required=True, action="append",
                        help="Pass one attitude.json from each warm speed trial")
    args = parser.parse_args()
    checked = replay(json.loads(p.read_bytes()) for p in args.flight)
    print(json.dumps(analyze(args.folders, checked), indent=2, allow_nan=False))
