"""Hand a running Field trial back to X-Plane, then re-enable it in flight.

This exercises the public enabled switch, never the Plugin Manager. No
writes to a foreign override or simulator flight state. Simulator only.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import maneuvers as m
from maneuver_checks import check_setup, offset_m
from release import VERSION
import trial as t

ENABLED = t.MOD+"enabled"
EXTRA = {k: t.MOD+k for k in ("enabled", "electrics_ready", "ias_active", "aircraft_match")}
OWNER = ("enabled", "active", "throttle_override", "prop_override", "coupled", "electrics_ready", "ias_active")
PHASES = (("before", 1, 6.), ("native", 0, 25.), ("back", 1, 15.))


def check(s, args):
    if (s["version"] != args["version"] or s["aircraft_match"] != 1 or not s["running"] or
            s["lock"] != 1 or any(s[k] for k in ("paused", "servos", "path_override", "warning", "conflict"))
            or abs(s["kg"]/t.KG-args["weight"]) >= 10 or abs(s["trim"]-.16) >= .002
            or not (abs(s["cg_offset_m"]-offset_m(args["weight"], args["cg"])) < .005
                    and s["wind_mps"] < .5 and abs(s["flaps"]-args["flaps"]/100) < .01
                    and 74 < s["kias"] < 145 and 1200 < s["rpm"] < 2850 and abs(s["bank"]) < 10
                    and .55 < s["g"] < 1.45 and abs(s["fpm"]) < 1500 and abs(s["beta"]) < 6
                    and 3000 < s["pa_ft"] < 5100 and s["stalled"] < .1)):
        raise RuntimeError("Lost trial, pilot or steady flight envelope")


def owns(s, target):
    return (all(s[k] == target for k in OWNER)
            and s.get("standby_device", target) == target)


def native_map(rows, schedule):
    """Read the native linkage separately from the measured shaft speed."""
    idle, opening = {"donor": (2000., 2500.), "field": (2500., 2675.)}[schedule]
    tail = [s for s in rows if rows[-1]["time"]-s["time"] <= 3.]
    if (len(tail) < 12 or tail[-1]["time"]-tail[0]["time"] < 2.7
            or any(not owns(s, 0) or not 0 <= s["throttle"] <= 1 or not 0 <= s["thro_use"] <= 1.001
                   or not math.isfinite(s["gov_rad_s"]) for s in tail)):
        raise ValueError("Missing native governor or effective throttle")
    lever = median(s["throttle"] for s in tail)
    rpm = median(s["gov_rad_s"] for s in tail)*30/math.pi
    used = median(s["thro_use"] for s in tail)
    expected = idle+(2700.-idle)*lever
    effective = min(1., lever*(2700.-idle)/(opening-idle))
    # The three fields arrive in separate requests. Use the same interval
    # for their medians, and preserve the largest individual discrepancy.
    return dict(schedule=schedule, lever=lever, effective=used, expected_effective=effective,
                demand_rpm=rpm, expected_rpm=expected,
                peak_sample_error=max(abs(s["gov_rad_s"]*30/math.pi-idle-
                                          (2700.-idle)*s["throttle"]) for s in tail),
                passed=abs(rpm-expected) <= 3. and abs(used-effective) <= .005)


def fly(api, log, args):
    pilot, loop = m.Pilot(), m.Loop(api, log, 145)
    s = m.stabilize(api, log, loop, pilot, args.kias, timeout=75)
    check(s, log["args"])
    if not owns(s, 1) or api.get_scalar(ENABLED) != 1:
        raise RuntimeError("Expected the active trial")
    try:
        for phase, target, seconds in PHASES:
            if phase != "before":
                api.set_dataref(ENABLED, target)
            start = s["time"]
            while s["time"]-start < seconds:
                s, dt = loop.next(phase)
                check(s, log["args"])
                if s["time"]-start > 1 and not owns(s, target):
                    raise RuntimeError("Handover incomplete at "+phase)
                m.send(api, pitch=pilot.level(s, dt), roll=pilot.bank(s, 0., dt),
                       yaw=m.clamp(-.03*s["beta"], -.3, .3), throttle=pilot.power(s, args.kias, dt))
    finally:
        # On an interrupted run change only the active test plugin's own
        # enable switch, after checking its version and aircraft identity.
        if api.get_scalar(t.MOD+"version") != args.version or not api.get_scalar(t.MOD+"aircraft_match"):
            raise RuntimeError("Trial identity lost")
        if api.get_scalar(ENABLED) == 0:
            api.set_dataref(ENABLED, 1.)
        log["enabled_after"] = api.get_scalar(ENABLED)


def score(log):
    check_setup(log)
    args = log["args"]
    if (log["enabled_after"] != 1 or log["status"] != "observation_pending_log_review"
            or args["set"] or log["version"] != args["version"] or log["acf"] != args["acf"]):
        raise ValueError("Incomplete or nonstandard handover")
    r = iter(log["trace"][log["trace"].index(log["entries"][-1])+1:])
    previous = log["entries"][-1]
    result = {}
    for phase, target, seconds in PHASES:
        rows = []
        start = previous["time"]
        while previous["time"]-start < seconds:
            s = next(r, None)
            if not s or s["phase"] != phase or not 0 < s["time"]-previous["time"] <= .25:
                raise ValueError("Short or sparse handover")
            check(s, args)
            rows.append(s)
            previous = s
        first = next((i for i, row in enumerate(rows) if owns(row, target)), None)
        if first is None or rows[first]["time"]-start > 1 or not all(owns(row, target) for row in rows[first:]):
            raise ValueError("Unstable control ownership")
        if (not target and any(abs(s["flap_cd"]-.0585) > .0001 or abs(s["flap_cm"]+.306) > .0001
                               for s in rows if s["time"]-start > 1)):
            raise ValueError("Aircraft flap coefficients not restored")
        result[phase] = dict(transition_s=rows[first]["time"]-start, peak_rpm=max(s["rpm"] for s in rows),
                             min_rpm=min(s["rpm"] for s in rows), peak_fpm=max(abs(s["fpm"]) for s in rows),
                             **{k: median(s[k] for s in rows if s["time"] >= previous["time"]-3)
                                for k in ("rpm", "kias", "throttle", "flap_cd", "flap_cm")})
        if phase == "native" and args.get("native_map"):
            result[phase]["map"] = native_map(rows, args["native_map"])
    if next(r, None) or any(abs(result["before"][k]-result["back"][k]) > .001 for k in ("flap_cd", "flap_cm")):
        raise ValueError("Unexpected final state")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--flaps", type=int, choices=(0, 50), default=0)
    p.add_argument("--native-map", choices=("donor", "field"), help="Check native commands with Field disabled")
    args = p.parse_args()
    if (args.version < 137 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or not args.acf.endswith("/SR20_G6.acf") or ".." in args.acf or "\\" in args.acf):
        p.error("Use an isolated 1.37+ trial")
    args.alt, args.lead, args.offset, args.climbing = 4000, 0., 790., False
    args.mode, args.weight, args.cg, args.trim = "handover", 3150, "mid", .16
    args.baseline, args.set, args.kias = False, None, 90. if args.flaps else 115.
    request = t.request(args, {"ktas": args.kias*1.06})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    refs = m.REFS | m.GO_REFS | EXTRA
    if args.native_map:
        refs.update({k: t.REFS[k] for k in ("thro_use", "gov_rad_s")})
    if args.version >= 138:
        refs["standby_device"] = t.MOD+"standby_device"
    log = dict(args=vars(args) | {"out": str(args.out)}, sample_refs=refs, version=args.version, trace=[],
               status="incomplete", request=request, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    args.out.mkdir(parents=True)
    with (args.out/"handover.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=45, workers=24) as api:
                m.run(api, args, log, exercise=fly)
            log["summary"] = score(log)
            print(json.dumps(log["summary"]), flush=True)
            if args.native_map and not log["summary"]["native"]["map"]["passed"]:
                return 2
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
