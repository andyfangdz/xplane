"""Compare horizontal path and straight-line range on a continuous glide.

A wings-level pilot can change direction without large bank angles. Keep
the flown path, endpoint displacement and angular changes separate.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import fmean

import glide_profile as profile


def arc_m(a,b):
    """Great-circle distance between the two subpoints on a spherical Earth."""
    lat_a,lat_b = (math.radians(r["latitude"]) for r in (a,b))
    dlon = math.radians(b["longitude"]-a["longitude"])
    q = math.sin((lat_b-lat_a)/2)**2 + math.cos(lat_a)*math.cos(lat_b)*math.sin(dlon/2)**2
    return 2*6371000*math.asin(math.sqrt(min(1.,max(0.,q))))


def track(s):
    return math.degrees(math.atan2(s["local_vx"],-s["local_vz"])) % 360


def change(a,b):
    return (b-a+180)%360-180


def assess(j):
    measured = profile.score(j)
    if measured != j["measurement"]:
        raise ValueError("Profile and replay disagree")
    a,b = profile.LEVELS[0],profile.LEVELS[-1]
    start,end = (next(profile.crossing(x,y,h) for x,y in zip(j["trace"],j["trace"][1:])
                     if x["elevation_m"] >= h*profile.FT > y["elevation_m"]) for h in (a,b))
    rows = [s for s in j["trace"] if start["time"] <= s["time"] <= end["time"]]
    if any(not math.isfinite(s[k]) for s in rows for k in ("roll_in","yaw_in","bank","beta")):
        raise ValueError("Missing controls or lateral motion")
    yaw = max(abs(s["yaw_in"]) for s in rows)
    coordinated = j.get("coordinate",False)
    if not isinstance(coordinated,bool) or yaw > (.401 if coordinated else .002):
        raise ValueError("Unexpected rudder input")
    path = measured["total"]["horizontal_m"]
    chord = arc_m(start,end)
    return dict(weight_lb=j["weight_lb"],mode="windmill" if j["windmill"] else "idle",
                coordinate=coordinated,initial_track=track(start),final_track=track(end),
                drift_deg=change(track(start),track(end)),
                mean_beta_deg=fmean(s["beta"] for s in rows),
                max_abs_beta_deg=max(abs(s["beta"]) for s in rows),
                max_abs_bank_deg=max(abs(s["bank"]) for s in rows),
                mean_roll=fmean(s["roll_in"] for s in rows),
                mean_rudder=fmean(s["yaw_in"] for s in rows),
                path_nm=path/1852.,displacement_nm=chord/1852.,
                geometric=measured["total"]["geometric"],displacement_ratio=chord/((a-b)*profile.FT),
                path_difference_pct=100*(chord/path-1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cards",nargs="+",type=Path)
    print(json.dumps([dict(file=str(p),**assess(json.loads(p.read_bytes()))) for p in parser.parse_args().cards],
                     indent=2,allow_nan=False))
