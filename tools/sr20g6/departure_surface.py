"""Decompose elevated runway grade without altering the original flight verdict.

Two independent descriptions are available. The airplane reports both
elevation and height above ground. A parked probe sampled the loaded
mesh every 25 ft in three lanes. Compare changes only. The airplane
reference point does not describe a particular tire or strut.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from arrival_surface import height
import rotation_review
import runway_survey as survey


def decompose(start, last, reported):
    """Use precisely the same last ground-side sample as the ordinary gate."""
    feet = last["ft"]
    if not math.isfinite(feet) or feet <= 0:
        raise ValueError("Invalid roll length")
    rise = (last["elevation_m"]-start["elevation_m"])/.3048
    above = (last["y_agl"]-start["y_agl"])/.3048
    if (not all(math.isfinite(v) for v in (rise, above, reported))
            or abs(100*rise/feet-reported) > 1e-5):
        raise ValueError("Departure grade mismatch")
    return dict(distance_ft=feet, reported_pct=reported, height_change_ft=above,
                surface_change_ft=rise-above, surface_pct=100*(rise-above)/feet,
                height_contribution_pp=100*above/feet)


def pavement(profile, origin, distance):
    """Bound the alignment sensitivity across lanes and one station either side."""
    lanes = {int(k): v for k, v in profile["lanes_ft"].items()}
    if (set(lanes) != set(survey.OFFSETS) or not math.isfinite(origin) or not math.isfinite(distance)
            or distance < 100 or any(len(z) != len(survey.DISTANCES)
                                    or not all(map(math.isfinite, z)) for z in lanes.values())):
        raise ValueError("Invalid departure profile")
    samples = []
    for shift in (0, -survey.SPACING, survey.SPACING):
        a = origin+shift
        b = a+distance
        for offset in survey.OFFSETS:
            lane = lanes[offset]
            h = height(lane, b)
            samples.append(dict(offset_ft=offset, shift_ft=shift,
                                mean_pct=100*(h-height(lane, a))/distance,
                                before_pct=h-height(lane, b-100),
                                after_pct=height(lane, b+100)-h))
    center = next(q for q in samples if q["offset_ft"] == q["shift_ft"] == 0)
    ranges = {k: [op(q[k] for q in samples) for op in (min, max)]
              for k in ("mean_pct", "before_pct", "after_pct")}
    return dict(center=center, ranges=ranges)


def observe(card, profiles, origin):
    location = card["request"]["data"]["runway_start"]
    key = location["runway"]
    if (location["airport_id"] != "KSLC" or card["field"] != "KSLC" or key not in profiles
            or abs(card["release"]["true_psi"]-survey.SALT_LAKE[key].heading_true_deg) > 1):
        raise ValueError("Wrong runway or alignment")
    measured = card["measured"]
    rows = card["trace"]
    counter = next(i for i, row in enumerate(rows) if row["wheels_off"] > rows[0]["wheels_off"])
    first = min(counter, next(i for i, row in enumerate(rows) if row["wheels"] == 0))
    if first == 0 or [rows[i]["ft"] for i in (first-1, first)] != measured["roll_bracket_ft"]:
        raise ValueError("Inconsistent first departure")
    last = rows[first-1]
    # Convert from the release heading to the runway axes. A run-up is
    # stationary within the ordinary pilot's checks. Its exact point is
    # unavailable, hence the alignment range above.
    angle = math.radians(card["release"]["true_psi"]-survey.SALT_LAKE[key].heading_true_deg)
    along = last["ft"]*math.cos(angle)-last["lateral_m"]/.3048*math.sin(angle)
    across = last["ft"]*math.sin(angle)+last["lateral_m"]/.3048*math.cos(angle)
    grade = decompose(card["release"], last, measured["slope_pct"])
    mesh = pavement(profiles[key], origin, along)
    return dict(runway=key, along_ft=along, cross_ft=across, inside_lanes=abs(across) <= 10,
                flight=grade, survey=mesh, difference_pp=grade["surface_pct"]-mesh["center"]["mean_pct"])


def review(root, path):
    raw = path.read_bytes()
    s = json.loads(raw)
    profiles = survey.review(s)["profiles"]
    if s["field"] != "KSLC":
        raise ValueError("Use the elevated survey")
    positions = [survey.SALT_LAKE["16L"].position(row[survey.trial.POS+"latitude"],
                                                  row[survey.trial.POS+"longitude"]) for row in s["checks"]]
    origin = positions[0][0]
    if (not 25 < origin < 200 or any(abs(x-origin) > 1 or abs(y) > 1 for x, y in positions)):
        raise ValueError("Unexpected parked origin")
    flights = {}
    for name, record in rotation_review.review(root)["results"].items():
        if record["field"] == "KSLC":
            data = (root/name/"takeoff.json").read_bytes()
            card = json.loads(data)
            row = observe(card, profiles, origin)
            flights[name] = dict(row, sha256=hashlib.sha256(data).hexdigest(), pilot=record["pilot"],
                                 aircraft=record["aircraft"], rejections=record["rejections"],
                                 returns=record["count_returns"], frame_review=record["frame_review"])
    if not flights:
        raise ValueError("No elevated departures")
    return dict(diagnostic_only=True, origin_ft=origin, session=root.name,
                survey_sha256=hashlib.sha256(raw).hexdigest(), flights=flights)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=Path)
    parser.add_argument("--survey", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.session, args.survey), indent=2, allow_nan=False))
