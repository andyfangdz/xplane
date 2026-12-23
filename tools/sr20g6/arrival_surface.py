"""Offline runway-relative vertical speed at the airplane reference point.

An estimate for comparing approaches. Leave flight-loop loads, wheel flags,
landing distances and the handling limits on their original definitions.
"""
import argparse
import json
import math
from pathlib import Path

from landing_conditions import RUNWAYS
from runway_survey import DISTANCES, OFFSETS, SPACING, review as survey_review
from touchdown_frames import compare, records


def height(z, x):
    if not DISTANCES[0] <= x <= DISTANCES[-1]:
        raise ValueError("Station outside survey")
    i = min(int(x / SPACING), len(DISTANCES)-2)
    return z[i] + (z[i+1] - z[i]) * ((x-DISTANCES[i])/SPACING)


def speeds(rw, sample):
    """Project east and south in m/s into forward and right in ft/s."""
    vx, vz = sample["local_vx"], sample["local_vz"]
    return ((vx * rw.unit_east - vz * rw.unit_north) / .3048,
            (vx * rw.unit_north + vz * rw.unit_east) / .3048)


def estimate(profile, along, cross, forward, right, sink):
    """Positive sink closes the vertical separation. Rising pavement adds to it."""
    if not all(map(math.isfinite, (along, cross, forward, right, sink))) or forward <= 0:
        raise ValueError("Invalid motion")
    z = {int(k): v for k, v in profile["lanes_ft"].items()}
    if (len(profile["lanes_ft"]) != len(OFFSETS) or set(z) != set(OFFSETS)
            or any(len(v) != len(DISTANCES) or not all(map(math.isfinite, v)) for v in z.values())):
        raise ValueError("Invalid survey lanes")
    if abs(cross) > 10 or not 50 <= along <= DISTANCES[-1]-50:
        return dict(covered=False, reason="Outside three lanes or centered 100 ft window")
    cross_slope = (height(z[10], along) - height(z[-10], along)) / 20
    windows = []
    for width in (50, 100):
        grades = {k: (height(v, along+width/2) - height(v, along-width/2))/width
                  for k, v in z.items()}
        grade = grades[0] + (grades[10 if cross >= 0 else -10] - grades[0]) * abs(cross)/10
        correction = 60 * (forward * grade + right * cross_slope)
        windows.append(dict(width_ft=width, grade_pct=100*grade,
                            lane_grade_pct={str(k): v*100 for k, v in grades.items()},
                            correction_fpm=correction, closing_fpm=sink+correction))
    sensitivity = [sink + 60 * (forward * v / 100 + right * cross_slope)
                   for w in windows for v in w["lane_grade_pct"].values()]
    return dict(covered=True, cross_grade_pct=cross_slope*100, windows=windows,
                closing_fpm=windows[0]["closing_fpm"], correction_fpm=windows[0]["correction_fpm"],
                lane_window_range_fpm=[min(sensitivity), max(sensitivity)])


def arrival(card, impact, profiles):
    field = card.get("field", "KCDW")
    rw, profile = RUNWAYS[field], profiles[field]
    trace = card["trace"]
    info = compare(trace, impact)
    td = next(r for r in trace if any(r["gear"][1:3]))
    along, cross = rw.position(td["latitude"], td["longitude"])
    if (td != card["touchdown"] or profile["runway"] != rw.runway
            or not abs(td["along"]-along) < .01 or not abs(td["cross"]-cross) < .01):
        raise ValueError("Touchdown or runway mismatch")
    forward, right = speeds(rw, td)
    # Use the same curvature correction as the existing envelope check.
    radial = (td["local_x"]*td["local_vx"] + td["local_z"]*td["local_vz"]) / 6371000
    sink = -(info["vy"] + radial)*60/.3048
    # The first web sample is not necessarily the first loaded frame.
    elapsed = info["first_sample_ms"]*.001
    x, y = along-elapsed*forward, cross-elapsed*right
    result = estimate(profile, x, y, forward, right, sink)
    sampled = estimate(profile, along, cross, forward, right, sink)
    if sampled["covered"] and result["covered"]:
        result["station_sensitivity_fpm"] = sampled["closing_fpm"]-result["closing_fpm"]
    return dict(field=card.get("field", "KCDW"), flaps_pct=card["flaps_pct"],
                peak_g=info["peak_g"], local_sink_fpm=info["sink_fpm"], corrected_sink_fpm=sink,
                first_sample_ms=info["first_sample_ms"], along_ft=x, cross_ft=y,
                forward_fps=forward, right_fps=right, **result)


def review(roots, survey, *, historical=False):
    profiles = survey_review(survey)["profiles"]
    identities, starts, rows, returns = set(), set(), [], {}
    for root in roots:
        takeoffs = {}
        landings = records(root, required=True, takeoff_impacts=takeoffs)
        returns.update({root.name+"/"+k: v for k, v in takeoffs.items()})
        for name, impact in landings.items():
            card = json.loads((root/name/"landing.json").read_bytes())
            if card["acf"] != card["request"]["data"]["aircraft"]["path"] or card["restore_errors"]:
                raise ValueError("Invalid landing installation or restoration")
            if (card["version"], survey["version"]) != ((137, 138) if historical else (138, 138)):
                raise ValueError("Survey and landing versions differ or missing historical selection")
            identities.add((card["version"], card["acf"], card["script_sha256"]))
            if not card["started"] < card["finished"] or card["started"] in starts:
                raise ValueError("Duplicate or incomplete approach")
            starts.add(card["started"])
            rows.append(dict(run=root.name+"/"+name, status=card["status"],
                             **arrival(card, impact, profiles)))
    if not rows or len(identities) != 1:
        raise ValueError("Missing or mixed landing test captures")
    return dict(identity=next(iter(identities)), historical=historical, takeoff_impacts=returns,
                surveyed_with=survey["acf"], rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    parser.add_argument("--survey", type=Path, required=True)
    parser.add_argument("--historical", action="store_true",
                        help="Explicitly estimate 1.37 motion using a later survey of the same scenery")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = review(args.sessions, json.loads(args.survey.read_bytes()), historical=args.historical)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(report, f, allow_nan=False, indent=2)
    print(sum(r["covered"] for r in report["rows"]), "of", len(report["rows"]), "in survey")
