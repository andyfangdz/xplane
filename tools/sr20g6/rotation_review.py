"""Verify the flown pilot and separate vertical motion, terrain and pitch at liftoff.

The two vertical estimates concern the airplane reference point. Neither is
a tire speed. No distance, rejection, counter, contact or stick is changed.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import rebound_replay
import runway_limits as distance
import takeoff
import touchdown_frames
import wheel_log


def check_pilot(card):
    if (card["version"] != 138 or card.get("screen") or card.get("interpolate_cue") or card.get("set")
            or card.get("perturbations") or card["restore_errors"] or card.get("error")
            or distance.pilot_id("takeoff", card["script_sha256"]) != distance.pilot_id(
                "takeoff", hashlib.sha256(Path(takeoff.__file__).read_bytes()).hexdigest())):
        raise ValueError("Expected a restored normal-speed takeoff with the original script")
    weight = card["weight_lb"]
    pilot = card["pilot"]
    original = takeoff.pilot_settings(weight, "later", "whole")
    if (card["pilot_profile"] != "later" or card["light_rotation"] != "whole"
            or type(card["pilot_variant"]) is not bool
            or pilot.keys() != original.keys() or card["pilot_variant"] != (pilot != original)
            or pilot["feed"] != original["feed"] or pilot["lift"] != original["lift"]
            or not original["rotate_kias"] <= pilot["rotate_kias"] <= original["rotate_kias"]+2
            or not 4 <= pilot["climb_pitch"] <= 10):
        raise ValueError("Unexpected pilot settings or missing variant flag")
    trace = card["trace"]
    cue = None
    previous = card["release"]["time"]
    for i, row in enumerate(trace):
        dt = row["time"]-previous
        previous = row["time"]
        if (row["sim_rate"] != 1 or row["ground_rate"] != 1 or row["paused"]
                or not dt > 0 or row["kias"] >= 60 and dt > .18):
            raise ValueError("Invalid rotation clock")
        if cue is None and row["kias"] >= pilot["rotate_kias"]:
            if card["rotation_kias"] != row["kias"]:
                raise ValueError("Rotation cue mismatch")
            cue = row["time"]
        if i == len(trace)-1:
            break
        expected = takeoff.pilot(row, cue, pilot["climb_pitch"], dt, takeoff.SPEEDS[weight]["crossing"],
                                 pilot["feed"], pilot["lift"])
        if row["commands"] != expected:
            raise ValueError("Recorded command does not match pilot")
        for axis, command in expected.items():
            key = "stick_"+axis
            target = command if abs(command-row[key]) > .004 else row[key]
            if not abs(trace[i+1][key]-target) <= .000001:
                raise ValueError(f"{axis} response does not match applied command")
    if cue is None or trace[-1]["height_ft"] < 50:
        raise ValueError("Incomplete takeoff")
    return cue


def velocity(a, b):
    """Average over an interval using the change in squared tangent-plane radius."""
    dt = b["time"]-a["time"]
    if not 0 < dt <= .5 or not b["ft"] > a["ft"]:
        raise ValueError("Invalid vertical motion interval")
    radial = sum((b[k]-a[k])*(b[k]+a[k]) for k in ("local_x", "local_z"))/(2*6371000*dt)
    local = (a["vertical_mps"]+b["vertical_mps"])*.5
    climb = (b["elevation_m"]-a["elevation_m"])/dt
    separation = (b["y_agl"]-a["y_agl"])/dt
    grade = 100*(climb-separation)*dt/((b["ft"]-a["ft"])*.3048)
    result = dict(local_mps=local, radial_mps=radial, corrected_mps=local+radial,
                  elevation_mps=climb, separation_mps=separation, surface_grade_pct=grade)
    if not all(map(math.isfinite, result.values())):
        raise ValueError("Nonfinite motion")
    return result


def snapshot(rows, index, cue):
    row = rows[index]
    left = next((j for j in range(index-1, -1, -1) if rows[j]["time"] <= row["time"]-.10), None)
    right = next((j for j in range(index+1, len(rows)) if rows[j]["time"] >= row["time"]+.10), None)
    if left is None or right is None:
        raise ValueError("Unbracketed vertical motion")
    return dict(t=row["time"], after_cue_s=row["time"]-cue,
                **{k: row[k] for k in ("ft", "kias", "pitch", "stick_pitch", "height_ft", "Q")},
                interval_s=rows[right]["time"]-rows[left]["time"],
                **velocity(rows[left], rows[right]))


def examine(card):
    cue = check_pilot(card)
    rows = card["trace"]
    replay = card.copy()
    takeoff.score(replay)
    prior = distance.recorded("takeoff", card)
    distance.verify_status(card["status"], replay["status"], replay["error_pct"], prior)
    if (any(replay[k] != card[k] for k in ("measured", "error_pct", "rejections"))
            or wheel_log.check(card, "takeoff") != card["frame_review"]):
        raise ValueError("Takeoff result does not reproduce")
    windows = wheel_log.departure_windows(rows)
    if not windows:
        raise ValueError("Missing departure")
    i = windows[0]["sample"]
    if any(not math.isfinite(r[key]) for r in rows[i-1:] for key in
           ("ft", "kias", "pitch", "height_ft", "Q", "elevation_m", "y_agl", "vertical_mps")):
        raise ValueError("Nonfinite departure")
    if not cue < rows[i]["time"]:
        raise ValueError("Departure before rotation")
    if rows[-1]["time"]-cue < 5.5:
        raise ValueError("Short rotation window")
    j = next(j for j in range(i, len(rows)) if rows[j]["time"]-cue >= 5.5)
    dip = max(range(i, j+1), key=lambda k: max(r["pitch"] for r in rows[i:k+1])-rows[k]["pitch"])
    peak = max(range(i, dip+1), key=lambda k: rows[k]["pitch"])
    sampled = []
    for k in range(i+1, j+1):
        if rows[k-1]["wheels"] or not rows[k]["wheels"]:
            continue
        last = max(m for m in range(i, k) if m == i or rows[m-1]["wheels"])
        sampled.append(dict(max_height_ft=max(r["height_ft"] for r in rows[last:k]),
                            first_loaded=snapshot(rows, k, cue)))
    return dict(diagnostic_only=True, pilot=card["pilot"], pilot_variant=card["pilot_variant"],
                weight_lb=card["weight_lb"], field=card["field"], oat=card["requested_oat_c"],
                status=card["status"], rejections=card["rejections"], frame_review=card["frame_review"],
                measured=card["measured"], error_pct=card["error_pct"],
                saved_limits_pct=prior, distance_limits_pct=distance.LIMITS, rescored_status=replay["status"],
                distances=distance.compare(card["error_pct"]),
                cue_time_s=cue, cue_kias=card["rotation_kias"], verified_commands=len(rows)-1,
                lift=snapshot(rows, i, cue), final_lift=snapshot(rows, windows[-1]["sample"], cue),
                pitch_drop_deg=rows[peak]["pitch"]-rows[dip]["pitch"],
                high=snapshot(rows, peak, cue), low=snapshot(rows, dip, cue),
                sampled_returns=sampled)


def review(folder):
    extra = {}
    touchdown_frames.records(folder, True, takeoff_impacts=extra)
    results = {}
    for path, init, events in rebound_replay.assignments(folder):
        if path.stem != "takeoff":
            continue
        card = json.loads(path.read_bytes())
        if card.get("screen"):
            continue
        run = path.parent.name
        result = examine(card)
        result["count_returns"] = rebound_replay.verify_departure(card, init, events)
        result["return_impacts"] = extra.pop(run, [])
        result["aircraft"] = card["acf"]
        results[run] = result
    if extra or not results:
        raise ValueError("No normal takeoffs or unassigned impacts")
    return dict(session=folder.name, diagnostic_only=True, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps([review(s) for s in args.sessions], indent=2, allow_nan=False))
