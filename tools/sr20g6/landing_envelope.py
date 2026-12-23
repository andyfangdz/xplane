"""Review full-flap sensitivity flights with frame observations. No POH distances."""
from contextlib import redirect_stdout
import argparse
import io
import json
import math
from pathlib import Path

import landing as l
import landing_conditions as lc
import runway_survey
import runway_gate as gate
import touchdown_frames as frames
from release import VERSION


def check_setup(card):
    rw = lc.RUNWAYS[card["field"]]
    load = lc.loading(card["weight_lb"], card["cg"])
    request = card["request"]["data"]
    start = request["lle_air_start"]
    wind = card["crosswind_kt"]
    if (not card.get("envelope") or not 135 <= card["version"] <= VERSION or card.get("error")
            or request["aircraft"]["path"] != card["acf"] or card["load"] != load
            or card["pilot_profile"] != "later" or card["technique"] != "maximum"
            or card["brake_profile"] != "gradual" or card["flaps_pct"] != 100
            or not 35 <= card["roundout_ft"] <= 50 or card["brake_limit"] != 1.
            or card["pedal_rate"] != l.pressure_rate(100, "gradual")
            or card["set"] or card["perturbations"] or card["trial_settings"]
            or request["weather"]["definition"]["wind"] != lc.wind_layers(rw, wind)
            or not (wind == 0 or 4 <= abs(wind) <= 20)
            or math.dist((start["latitude"], start["longitude"]), rw.point(l.START)) > 1e-6):
        raise ValueError("Unexpected landing test, aircraft, pilot, loading or weather request")
    if (card["restore_errors"] or card["pump_before"] != card["pump_after"]
            or card["after"][l.c.LOCK] or card["after"][l.TOES]
            or any(not abs(card["after"][k]-v) <= .01 for k, v in card["before"].items())):
        raise ValueError("Controls or pump not restored")
    for k in ("stations", "fuel"):
        if len(card[k]) < len(load[k]) or any(not abs(v-(load[k][i]*l.t.KG if i < len(load[k]) else 0.)) < .12
                                              for i, v in enumerate(card[k])):
            raise ValueError("Station or fuel mismatch")
    trace = card["trace"]
    for s in trace:
        if (not (s["match"] and s["active"] and s["version"] == card["version"] and s["lock"] == 1
                 and s["toes"] == 1 and not s["path_override"] and not s["paused"] and not s["servos"]
                 and s["running"] and s["prop_override"] and s["throttle_override"]
                 and abs(lc.EMPTY_FS+s["cg"]/.0254-load["fs_in"]) <= .2
                 and abs(s["kg"]-card["weight_lb"]*l.t.KG) <= 1.4)
                or any(not math.isfinite(x) for val in s.values()
                       for x in (val if isinstance(val, (tuple, list)) else [val]))):
            raise ValueError("Invalid capture, aircraft, loading or control ownership")
        along, cross = rw.position(s["latitude"], s["longitude"])
        if abs(along-s["along"]) > .01 or abs(cross-s["cross"]) > .01:
            raise ValueError("Wrong runway coordinates")
        lc.measure(rw, s)
    window = [s for s in trace if s["time"] > 7 and s["along"] < 0]
    issues = []
    if not window or any(abs(s["flap_cd"]-.062) > .0002 or abs(s["flaps"]-1) > .005 for s in window):
        issues.append("Full flap setup")
    if any(abs(s["rolling_co"] - gate.SCHEDULES[None][0]) > .00001 for s in trace):
        issues.append("Rolling resistance")
    return issues + gate.check_schedule("landing", card, window) + gate.check_skid(card, "gradual")


def arrival(trace, impact):
    info = frames.compare(trace, impact)
    rows = info["trace"]
    td = next(r for r in trace if any(r["gear"][1:]))
    deflection = (td["local_x"]*td["local_vx"] + td["local_z"]*td["local_vz"])/6371000
    corrected = -(info["vy"]+deflection)*l.FT*60
    faults = []
    if info["peak_g"] > frames.LIMIT_G:
        faults.append("Flight-loop load")
    if corrected > 300:
        faults.append("Flight-loop sink rate")
    if any(not r["mains"] for r in rows):
        faults.append("Flight-loop bounce")
    # A one-wheel arrival in a crosswind isn't a bounce. Preserve the
    # individual contact transitions even when the other tire stays down.
    returns = {}
    for name, bit in (("left", 1), ("right", 2)):
        made = [bool(r["mains"] & bit) for r in rows]
        returns[name] = sum(b and not a for a, b in zip([False] + made, made)) - int(any(made))
    return (dict(frame_g=info["peak_g"], frame_load_n=info["peak_gear_N"],
                 local_sink_fpm=info["sink_fpm"], corrected_sink_fpm=corrected,
                 impact_ms=info["offset"]*1000., frames=info["frames"],
                 first_mains=rows[0]["mains"], wheel_returns=returns,
                 split_batch=info["split_batch"]), faults)


def skid_history(trace, contact, recorder_peak):
    """Describe every main-wheel flag without changing any acceptance result.

    The all-contact test starts with the first main. The independent onboard
    recorder requires 0.25 s since contact and more than 1% toe input.
    Network readings can straddle a frame, so also report the actual flag,
    brake, time and circumferential speed for each affected wheel.
    """
    first = next(i for i, row in enumerate(trace) if any(row["gear"][1:3]))
    events = []
    recorded = 0.
    for row in trace[first:]:
        elapsed = row["time"]-contact
        demand = max(row["left"], row["right"])
        skids = row["skid"][1:3]
        if (len(skids) != 2 or not all(map(math.isfinite, [row["left"], row["right"], elapsed,
                                                          row["groundspeed"], *skids]))):
            raise ValueError("Invalid wheel measurement")
        if elapsed >= .25 and demand > .01:
            recorded = max(recorded, *skids)
        for j, flag in enumerate(skids, 1):
            if flag <= .18:
                continue
            speed = None
            if "omega" in row and "radius" in row:
                speed = abs(row["omega"][j])*row["radius"][j]
                if not math.isfinite(speed) or row["radius"][j] <= 0:
                    raise ValueError("Invalid wheel speed")
            events.append(dict(wheel="left" if j == 1 else "right", elapsed_s=elapsed,
                               contact=bool(row["gear"][j]), skid=flag, max_toe=demand,
                               within_first_quarter=elapsed < .25, applied=demand > .01,
                               groundspeed_mps=row["groundspeed"], tread_mps=speed))
    return dict(events=events, sampled_braking_peak=recorded, onboard_braking_peak=recorder_peak)


def evaluate(name, card, impact):
    faults = check_setup(card)
    with redirect_stdout(io.StringIO()):
        l.score(card)
    faults.extend(card["measurement_rejections"])
    faults.extend(l.landing_contact(card)["failures"])
    comparison, issues = arrival(card["trace"], impact)
    faults.extend(issues)
    return dict(card=name, field=card["field"], weight_lb=card["weight_lb"], cg=card["cg"],
                oat_c=card["touchdown"]["oat_c"], roundout_ft=card["roundout_ft"],
                slope_pct=card["comparison"]["slope_pct"], failures=faults,
                skid_history=skid_history(card["trace"], impact["t"], card["recorder"]["brake_skid"]),
                **card["handling"], **comparison)


def approach_reference(card, profile):
    """Compare the approach seed to the pavement, independent of the verdict."""
    rw = lc.RUNWAYS[card["field"]]
    seed = card["runway_ft"]
    start = card["request"]["data"]["lle_air_start"]["elevation_in_meters"]
    expected = (seed + 54 - l.START*l.SLOPE) / l.FT
    if profile["runway"] != rw.runway or not abs(start - expected) < .001:
        raise ValueError("Mismatched runway or approach start elevation")
    lanes = profile["lanes_ft"]
    surveyed = (lanes[0] if 0 in lanes else lanes["0"])[0]
    th, gate = card["threshold"], card["gate"]
    if not math.isfinite(surveyed) or not abs(th["along"]) < .01 or not abs(gate["agl"] - 50.) < .01:
        raise ValueError("Invalid runway or crossing")
    for row in (th, gate):
        if (not abs(row["height"] - (row["elevation_m"]*l.FT - seed - 4)) < .001
                or not abs(row["agl"] - row["y_agl"]*l.FT) < .001
                or not all(map(math.isfinite, (row["gamma"], row["along"])))):
            raise ValueError("Inconsistent approach heights or motion")
    return dict(seed_ft=seed, surveyed_ft=surveyed, seed_error_ft=seed-surveyed,
                threshold_agl_ft=th["agl"], threshold_seed_height_ft=th["height"],
                threshold_gamma_deg=th["gamma"], gate_along_ft=gate["along"],
                gate_gamma_deg=gate["gamma"])


def review(roots, survey=None):
    rows, identities, starts = [], set(), set()
    profiles = runway_survey.review(survey)["profiles"] if survey is not None else None
    for root in roots:
        impacts = frames.records(root, required=True)
        for name, impact in impacts.items():
            card = json.loads((root / name / "landing.json").read_bytes())
            identities.add(tuple(card[k] for k in ("version", "acf", "script_sha256", "conditions_sha256")))
            if not card["started"] < card["finished"] or card["started"] in starts:
                raise ValueError("Missing or duplicate flight")
            starts.add(card["started"])
            row = evaluate(root.name+"/"+name, card, impact)
            if profiles is not None:
                if survey["version"] != card["version"]:
                    raise ValueError("Survey and landing versions differ")
                row["approach_reference"] = approach_reference(card, profiles[card["field"]])
                row["survey"] = runway_survey.rollout(profiles[card["field"]], card["touchdown"]["along"],
                                                       card["stop"]["along"])
            rows.append(row)
    if len(identities) != 1 or not rows:
        raise ValueError("Missing or mixed landing test captures")
    return dict(identity=next(iter(identities)), runs=rows, passed=sum(not r["failures"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--survey", type=Path, help="Verified survey.json from the same scenery")
    args = parser.parse_args()
    result = review(args.sessions, json.loads(args.survey.read_bytes()) if args.survey else None)
    with args.out.open("x", encoding="utf8") as output:
        json.dump(result, output, indent=2, allow_nan=False)
    print(result["passed"], "of", len(result["runs"]), "within handling limits")
    raise SystemExit(0 if result["passed"] == len(result["runs"]) else 2)
