"""Isolated rolling power increase, stopped before rotation in a hidden simulator.

Run outside the distance matrix. Control only the pilot's lever, brakes
and direction. Read manifold pressure, blade pitch and RPM independently.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time

import controls as c
import reference_circuits as rc
from release import VERSION
import takeoff as to
import trial as t

PART = .28
DETENT = .875
RATES = (6, 10, 14)
STARTS = (0, 9)
REFS = to.REFS | to.SCREEN_REFS
KNOTS = 3600/1852


def initialize(api, args, log):
    origin, deadline, _ = to.settle(api, args, log)
    api.set_dataref(t.THROTTLE, PART)
    while time.monotonic() < deadline:
        time.sleep(.15)
        s = to.read(api, log, "runup")
        if (s["groundspeed"] > .4 or s["wheels"] != 3 or s["applied"] < .96
                or abs(s["kg"]-log["weight_lb"]*t.KG) > 1.):
            raise RuntimeError("Aircraft moved or wrong mass during partial power hold")
        if s["time"]-origin["time"] >= 5.:
            if not 1350 <= s["rpm"] <= 1900 or not 11 <= s["map_inhg"] <= 17:
                raise RuntimeError("Wrong power before brake release")
            return s
    raise TimeoutError("Partial power hold")


def lever(elapsed, duration, hold=0):
    """Keep the rate of lever travel fixed either side of a diagnostic hold."""
    if hold not in (0, 2):
        raise ValueError("Unsupported hold at the detent")
    if hold:
        arrival = duration*(DETENT-PART)/(1.-PART)
        if arrival <= elapsed <= arrival+hold:
            return DETENT
        if elapsed > arrival+hold:
            elapsed -= hold
    return PART + (1.-PART)*max(0., min(1., elapsed/duration))


def check_aircraft(s, log):
    if (not all(s[k] == 1 for k in ("sim_rate", "ground_rate", "running", "throttle_override",
                                     "prop_override", "lock", "active", "aircraft_match", "pump"))
            or s["paused"] or s["servos"] or s["path_override"] or s["power_loss"]
            or s["version"] != log["version"] or abs(s["kg"] - log["weight_lb"]*t.KG) > 1.
            or s["wind_mps"] >= .5 or abs(s["oat_c"]-22.) > 1.5 or abs(s["pa_ft"]-171.) > 60
            or s["mixture"] < .995 or abs(s["flaps"]-.5) > .01 or s["wheels"] != 3):
        raise ValueError("Rolling power aircraft configuration lost")


def check(s, log, origin):
    check_aircraft(s, log)
    if (abs(s["stick_pitch"]) > .005 or abs(s["lateral_m"]) > 12 or abs(s["error_deg"]) > 15
            or not -1. < s["ft"] < 2000. or not 0 < s["time"]-origin["time"] < 42
            or s["kias"] >= 58 or not 1200. <= s["rpm"] <= 2800.
            or (s["time"]-origin["time"] > .7 and (s["applied"] > .01 or s["valve"]))):
        raise ValueError("Rolling power condition or control state lost")


def advance(api, log, origin):
    log["release"] = origin
    api.command("sim/flight_controls/park_brake_release", .2)
    api.set_dataref(to.BRAKE, 0.)
    api.set_dataref(to.VALVE, 0)
    start, last = None, origin["time"]
    deadline = time.monotonic()+65
    while time.monotonic() < deadline:
        time.sleep(.006)
        row = to.read(api, log, "trace")
        to.relative(row, origin)
        check(row, log, origin)
        if start is None and row["groundspeed"]*KNOTS >= log["start_kt"]:
            start = row["time"]
        cmd = PART if start is None else lever(row["time"]-start, log["ramp_s"], log.get("detent_hold_s", 0))
        row["lever_cmd"] = cmd
        if row["kias"] >= 52.:
            return
        if abs(row["throttle"]-cmd) > .0001:
            api.set_dataref(t.THROTTLE, cmd)
        inputs = to.pilot(row, None, 0., row["time"]-last, 0., 0., 0.)
        for axis, value in inputs.items():
            if abs(value-row["stick_"+axis]) > .004:
                api.set_dataref(c.YOKE[axis], value)
        last = row["time"]
    raise TimeoutError("No speed crossing")


def grid(rows, offset=0.):
    """Linear interpolation on a uniform time grid. Don't bridge lost data."""
    if (len(rows) < 75 or not 0. <= offset < .2
            or any(not 0. < b["time"]-a["time"] <= .18 for a, b in zip(rows, rows[1:]))):
        raise ValueError("Missing time coverage")
    result, n = [], 0
    while (stamp := rows[0]["time"]+offset+len(result)/rc.HZ) <= rows[-1]["time"]:
        while rows[n+1]["time"] < stamp:
            n += 1
        a, b = rows[n:n+2]
        f = (stamp-a["time"])/(b["time"]-a["time"])
        r = {k: a[k]+(b[k]-a[k])*f for k in ("rpm", "map_inhg", "groundspeed", "throttle",
                                              "blade_deg", "governor_rpm")}
        result.append(dict(r, t=stamp, gs_kt=r["groundspeed"]*KNOTS))
    return result


def review_hold(log):
    """Verify the whole five-second run-up, including the brake and lever."""
    rows = log.get("runup")
    if not rows or not log.get("settling") or rows[-1] != log["release"]:
        raise ValueError("Missing partial power hold")
    previous = start = log["settling"][-1]["time"]
    for s in rows:
        if (not 0 < s["time"]-previous <= .5
                or not all(math.isfinite(v) for v in s.values())
                or s["groundspeed"] > .4 or s["applied"] < .96
                or abs(s["throttle"]-PART) > .002):
            raise ValueError("Discontinuous or invalid partial power hold")
        check_aircraft(s, log)
        previous = s["time"]
    if previous-start < 5.:
        raise ValueError("Partial power hold too short")


def score(log):
    acf = log["request"]["data"]["aircraft"]["path"]
    if (not valid_path(acf) or acf != log["acf"] or log["version"] < 137
            or log["request"] != to.request(acf, oat=22.) or log["trace_refs"] != REFS
            or log["set"] or log["perturbations"] or log.get("screen")
            or log["weight_lb"] not in to.LOADINGS or log["start_kt"] not in STARTS
            or log["ramp_s"] not in RATES or log["restore_errors"] or log["before"][c.LOCK]
            or log["after"][t.PAUSED] != 1 or log["after"][REFS["pump"]] != log["initial_pump"]
            or set(log["before"]) != {*c.YOKE.values(), *c.POWER, to.BRAKE, to.VALVE, c.LOCK}
            or any(not abs(log["after"][k]-v) <= .01 for k, v in log["before"].items())):
        raise ValueError("Unverified configuration or restoration")
    review_hold(log)
    origin, rows = log["release"], log["trace"]
    if (not 1350 <= origin["rpm"] <= 1900 or not 11 <= origin["map_inhg"] <= 17
            or not rows or rows[-1]["kias"] < 52
            or any(r["kias"] >= 52 for r in rows[:-1])):
        raise ValueError("No partial power entry or incorrect end speed")
    command, start = PART, None
    for r in rows:
        if not all(math.isfinite(v) for v in r.values()):
            raise ValueError("Nonfinite sample")
        s = r.copy()
        to.relative(s, origin)
        if any(abs(s[k]-r[k]) > .0001 for k in ("ft", "lateral_m", "error_deg")):
            raise ValueError("Travel disagrees with measured position")
        check(s, log, origin)
        if abs(command-s["throttle"]) > .002:
            raise ValueError("Lever readback differs from command")
        if start is None and s["groundspeed"]*KNOTS >= log["start_kt"]:
            start = s["time"]
        command = PART if start is None else lever(s["time"]-start, log["ramp_s"], log.get("detent_hold_s", 0))
        if abs(command-s["lever_cmd"]) > .0001:
            raise ValueError("Unexpected lever schedule")
    if start is None or rows[-1]["throttle"] < .998:
        raise ValueError("No full power command before the speed crossing")
    # Show sensitivity to the unknown alignment between recorder and simulator.
    changes = [rc.roll_change(grid(rows, i*.04)) for i in range(5)]
    return dict(primary=changes[0], dip_range=[min(p["dip"] for p in changes), max(p["dip"] for p in changes)],
                peak_rpm=max(r["rpm"] for r in rows), max_track_m=max(abs(r["lateral_m"]) for r in rows),
                start_s=start, duration_s=rows[-1]["time"]-origin["time"], samples=len(rows))


def valid_path(acf):
    return re.fullmatch(r"Aircraft/SR20 G6 Field Trials/[\w-]+/SR20_G6\.acf", acf)


def main():
    if sys.argv[1:2] == ["review"]:
        p = argparse.ArgumentParser(description="Replay a rolling power increase")
        p.add_argument("recording", type=Path)
        log = json.loads(p.parse_args(sys.argv[2:]).recording.read_bytes())
        result = score(log)
        if log["status"] != "diagnostic_only" or result != log["result"]:
            raise ValueError("Recording and replay disagree")
        print(json.dumps(result, indent=1))
        return 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--weight", type=int, choices=tuple(to.LOADINGS), default=2600)
    p.add_argument("--ramp", type=int, choices=RATES, required=True)
    p.add_argument("--start-kt", type=int, choices=STARTS, required=True)
    p.add_argument("--detent-hold", type=int, choices=(0, 2), default=0,
                   help="Additional seconds at the 87.5 percent detent, simulator sensitivity only")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.version < 137 or not valid_path(args.acf):
        p.error("Use a separate joystick-disabled 1.37 or 1.38 trial")
    args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, field="KCDW", weight_lb=args.weight,
               request=to.request(args.acf, oat=22.), trace=[], settling=[], runup=[], trace_refs=REFS,
               ramp_s=args.ramp, start_kt=args.start_kt, requested_oat_c=22., detent_hold_s=args.detent_hold,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               takeoff_sha256=hashlib.sha256(Path(to.__file__).read_bytes()).hexdigest())
    with (args.out/"rolling.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=30, workers=16) as api:
                log["result"] = to.controlled(api, args, log, initialize, advance, score)
            log["status"] = "diagnostic_only"
            print(log["result"], flush=True)
            return 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
