"""Measure the simulated runways in a dedicated stationary trial.

A stand-alone test aircraft carries the optional surface_probe.cpp sensor.
This script never writes a flight-control value or changes the scenery.
The heights belong to the loaded simulator scenery only.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import fmean
import time

import electrical_card as electrical
import landing_conditions as conditions
from release import VERSION
import trial

SENSOR = "sr20g6/test/survey_msl_m"
COMMAND = "sr20g6/test/survey"
OFFSETS = (0, -10, 10)
SPACING = 25
DISTANCES = range(0, 4001, SPACING)


# X-Plane Global Airports, runway ends with no displaced start in this direction.
# Survey the same number of points with a different grid identifier.
SALT_LAKE = {
    "16L": conditions.RunwayGeometry("KSLC", "16L", 40.8074581, -111.9769565, 40.7746487, -111.9731431, 4227.),
    "16R": conditions.RunwayGeometry("KSLC", "16R", 40.8077866, -111.9992974, 40.7749789, -111.9954816, 4227.),
    "17": conditions.RunwayGeometry("KSLC", "17", 40.7989268, -111.9620876, 40.7725867, -111.9620853, 4227.),
}
GRIDS = {"KCDW": conditions.RUNWAYS, "KSLC": SALT_LAKE}


def scene(acf, field):
    request = electrical.ground.request(acf, field=field)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    return request


def points(field="KCDW"):
    lines = []
    for rw in GRIDS[field].values():
        for side in OFFSETS:
            for along in DISTANCES:
                lat, lon = rw.point(along, side)
                lines.append(f"    {{{lat:.11f}, {lon:.11f}, {rw.elevation_ft*.3048:.7f}}},")
    body = "\n".join(lines)
    code = int(hashlib.sha256(body.encode()).hexdigest()[:6], 16)
    return code, f"constexpr int grid = {code};\nconstexpr Point points[] = {{\n{body}\n}};\n"


def stats(z):
    """Separate mean grade from variations over the measured distance."""
    if len(z) < 5 or not all(math.isfinite(v) for v in z):
        raise ValueError("Incomplete pavement profile")
    x = [SPACING*i for i in range(len(z))]
    mid = x[-1]/2
    mean = fmean(z)
    grade = sum((i-mid)*(v-mean) for i, v in zip(x, z))/sum((i-mid)**2 for i in x)
    residual = [v-mean-grade*(i-mid) for i, v in zip(x, z)]
    grades = [(b-a)*100/(4*SPACING) for a, b in zip(z, z[4:])]
    return dict(length_ft=x[-1], range_ft=max(z)-min(z), grade_pct=grade*100,
                residual_range_ft=max(residual)-min(residual),
                lowest_100ft_pct=min(grades), highest_100ft_pct=max(grades))


def compare(first, second, *, field="KCDW"):
    count = len(DISTANCES)*len(GRIDS[field])*len(OFFSETS)
    code = points(field)[0]
    if (len(first) != count+2 or len(second) != count+2 or not 0 < first[0] == second[0]-1
            or first[1] != code or second[1] != code or
            not all(math.isfinite(z) and z > -9000 for z in first+second)):
        raise ValueError("Incomplete or mismatched runway sensor")
    disagreement = max(abs(a-b) for a,b in zip(first[2:], second[2:]))
    if disagreement > .01:
        raise ValueError("Surface changed by more than one centimetre between sweeps")
    values = iter(first[2:])
    profiles = {}
    for key, rw in GRIDS[field].items():
        lanes = {side: [next(values)/.3048 for d in DISTANCES] for side in OFFSETS}
        if (abs(lanes[0][0]-rw.elevation_ft) > 50 or max(map(abs, lanes[0])) < .1
                or any(abs(v-rw.elevation_ft) > 100 for line in lanes.values() for v in line)):
            raise ValueError("Unexpected or unloaded scenery at "+key)
        diff = max(abs(a-b) for a,b in zip(lanes[-10], lanes[10]))
        profiles[key] = dict(runway=rw.runway, lanes_ft=lanes, summary=stats(lanes[0]),
                               cross_difference_ft=diff)
    return dict(points=count, spacing_ft=SPACING, max_disagreement_m=disagreement, profiles=profiles)


def departure_grades(profile):
    """Screen alternate pavement without using a flight distance or a passing score."""
    values = profile["lanes_ft"]
    mean, local, curvature = [], [], []
    for offset in OFFSETS:
        lane = values[offset] if offset in values else values[str(offset)]
        if len(lane) != len(DISTANCES) or not all(map(math.isfinite, lane)):
            raise ValueError("Invalid departure profile")
        # Include uncertainty in the parked location and use both main-wheel lanes.
        for start in range(0, 201, 50):
            for distance in range(1200, 3301, SPACING):
                i = (start+distance)//SPACING
                mean.append(100*(lane[i]-lane[start//SPACING])/distance)
                before = 100*(lane[i]-lane[i-2])/(2*SPACING)
                after = 100*(lane[i+2]-lane[i])/(2*SPACING)
                local.append((before+after)/2)
                curvature.append(after-before)
    return dict(roll_pct=[min(mean), max(mean)], local_pct=[min(local), max(local)],
                worst_roll_pct=max(map(abs, mean)), worst_local_pct=max(map(abs, local)),
                largest_change_pp=max(map(abs, curvature)), samples=len(mean))


def rollout(profile, touchdown_ft, stop_ft):
    z = profile["lanes_ft"]
    center = z["0"] if "0" in z else z[0]
    if not 0 <= touchdown_ft < stop_ft <= DISTANCES[-1]:
        raise ValueError("Roll outside the surveyed area")
    subset = [v for x,v in zip(DISTANCES, center, strict=True) if touchdown_ft <= x <= stop_ft]
    return stats(subset)


def check(s, version, field="KCDW"):
    rw = next(iter(GRIDS[field].values()))
    if (s[trial.PAUSED] != 1 or not 0 <= s[trial.POS+"groundspeed"] < .5
            or s[trial.MOD+"version"] != version or s[trial.REFS["running"]][0]
            or not abs(s[trial.POS+"latitude"]-rw.threshold_latitude) < .02
            or not abs(s[trial.POS+"longitude"]-rw.threshold_longitude) < .02):
        raise RuntimeError("Requires cold, stationary, paused trial")


def review(log):
    field = log.get("field", "KCDW")
    if (field not in GRIDS or log["request"]["data"].get("runway_start")
            != scene(log["acf"], field)["data"]["runway_start"]):
        raise ValueError("Unexpected survey location")
    if (log["status"] != "pass_pending_log_review" or log["version"] < 138
            or log["acf"] != log["request"]["data"]["aircraft"]["path"]
            or log["request"]["data"]["engine_status"]["all_engines"]["running"]
            or not re.fullmatch(rf"Aircraft/SR20 G6 Field Trials/s{log['version']}[a-z]/SR20_G6\.acf", log["acf"])
            or len(log["checks"]) != 4 or len(log["scans"]) != 2):
        raise ValueError("Invalid survey run")
    for s in log["checks"]:
        check(s, log["version"], field)
    return compare(*log["scans"], field=field)


def run(api, args, log):
    trial.load(api, args, log)
    api.require_datarefs([SENSOR])
    card = electrical.Card(api, args, log)
    scans = log["scans"] = []
    log["checks"] = []

    def stationary():
        names = [trial.PAUSED, trial.POS+"groundspeed", trial.MOD+"version",
                 trial.REFS["running"], trial.POS+"latitude", trial.POS+"longitude"]
        s = api.get_batch(names)
        log["checks"].append(s)
        check(s, args.version, args.field)

    for _ in range(2):
        card.verify()
        stationary()
        initial = api.get_raw(SENSOR)[0]
        api.command(COMMAND, .15)
        end = time.monotonic() + 8.
        while True:
            time.sleep(.25)
            values = api.get_raw(SENSOR)
            if values[0] == initial+1:
                break
            if time.monotonic() >= end:
                raise TimeoutError("No fresh probe sweep")
        scans.append(values)
        stationary()
        time.sleep(1.)
    card.verify()
    return compare(*scans, field=args.field)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--header", type=Path, help="Generate a new C++ include in a scratch build directory")
    p.add_argument("--port", type=int)
    p.add_argument("--field", choices=tuple(GRIDS), default="KCDW",
                   help="Grid and paused runway start. Generate the probe header for this field.")
    p.add_argument("--acf")
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.header:
        with args.header.open("x", encoding="ascii", newline="\n") as f:
            f.write(points(args.field)[1])
        return
    if (not args.out or not args.port or not args.acf or args.version < 138 or
            not re.fullmatch(rf"Aircraft/SR20 G6 Field Trials/s{args.version}[a-z]/SR20_G6\.acf", args.acf)):
        p.error("Use a separate survey trial, --port, --version, --acf and a fresh --out")
    args.baseline = args.engine = False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, field=args.field,
               request=scene(args.acf, args.field),
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with trial.XPlaneApi(args.port, timeout=60, workers=8) as api:
            report = run(api, args, log)
        log.update(status="pass_pending_log_review", report=report)
        print("sweeps", report["points"], "points per sweep", report["max_disagreement_m"], "m")
    except Exception as exc:
        log.update(status="rejected", error=repr(exc))
        raise
    finally:
        (args.out/"survey.json").write_text(json.dumps(log, indent=1), encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
