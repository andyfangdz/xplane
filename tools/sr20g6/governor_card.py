"""Isolated power-lever reversals in clean flight at 100 KIAS.

Uses the handling pilot and normal governor throughout. Never writes failures,
RPM, propeller pitch, flight state or engine internals. Simulator tests only.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import flight_clock
import maneuvers as m
from maneuver_checks import check_setup, offset_m
from release import VERSION
import trial as t

REFS = m.REFS | m.GO_REFS | {k: t.REFS[k] for k in ("map_inhg", "fuel_kg_s", "mixture", "oat_c")}
STEPS = (("cruise", .72, 2.), ("advance", 1., None), ("reduce", .72, None),
         ("detent", .875, 2.), ("full", 1., None), ("return", .875, None))


def check(r, args):
    if (r["version"] != args["version"] or not all(r[k] == 1 for k in
            ("active", "coupled", "running", "prop_override", "throttle_override", "lock"))
            or any(r[k] for k in ("paused", "servos", "conflict", "path_override", "warning"))
            or not (r["flaps"] < .005 and r["wind_mps"] < .5 and abs(r["kg"]/t.KG-args["weight"]) < 10
                    and abs(r["cg_offset_m"] - offset_m(args["weight"], args["cg"])) < .005
                    and abs(r["trim"]-.16) < .002 and r["stalled"] < .12)):
        raise RuntimeError("Governor ownership, configuration or loading changed")
    if not (85 < r["kias"] < 120 and abs(r["bank"]) < 10 and abs(r["fpm"]) < 2300
            and 2100 < r["pa_ft"] < 5200 and 1200 < r["rpm"] < 2800
            and .55 < r["g"] < 1.45 and abs(r["beta"]) < 6):
        raise RuntimeError("Governor exercise outside flight limits")


def fly(api, log, args):
    pilot, loop = m.Pilot(), m.Loop(api, log, 160)
    api.set_dataref(t.MIXTURE, 1.)
    s = m.stabilize(api, log, loop, pilot, 100., timeout=60.)
    check(s, log["args"])
    for phase, end, duration in STEPS:
        ramp = duration or args.ramp
        start, initial = s["time"], s["throttle"]
        while True:
            s, dt = loop.next(phase)
            check(s, log["args"])
            elapsed = s["time"]-start
            lever = initial+(end-initial)*min(1., elapsed/ramp)
            s["lever_request"] = lever
            m.send(api, pitch=pilot.climb_speed(s, 100., dt), roll=pilot.bank(s, 0., dt),
                   yaw=m.clamp(-.03*s["beta"], -.3, .3), throttle=lever)
            if elapsed >= ramp + 7:
                break


def score(log):
    """Reconstruct each transition. Settled means all remaining samples in band."""
    check_setup(log)
    args = log["args"]
    entry = log["entries"][-1]
    samples = iter(log["trace"][log["trace"].index(entry)+1:])
    previous = entry
    result, errors = [], []
    if (log["status"] != "observation_pending_log_review" or args["version"] != log["version"]
            or args["acf"] != log["acf"] or args["ramp"] not in (1., 3.) or args["set"]):
        raise ValueError("Unexpected governor setup")
    for phase, target, duration in STEPS:
        ramp = duration or args["ramp"]
        start = previous["time"]
        initial = previous["throttle"]
        rows = []
        while True:
            r = next(samples, None)
            if not r or r["phase"] != phase or not 0 < r["time"]-previous["time"] <= .18:
                raise ValueError("Incomplete governor phase or sample gap")
            check(r, args)
            elapsed = r["time"]-start
            expected = initial+(target-initial)*min(1., elapsed/ramp)
            if (not abs(r["lever_request"]-expected) < .001 or
                    (rows and not abs(r["throttle"]-previous["lever_request"]) < .002)
                    or not abs(r["mixture"]-1) < .01 or not all(math.isfinite(r[k]) for k in
                    ("governor_rpm", "rpm", "map_inhg", "actual_blade", "fuel_kg_s", "shaft_w"))):
                raise ValueError("Unverified lever, mixture or engine trace")
            rows.append(r)
            previous = r
            if elapsed >= ramp + 7:
                break
        steady = [r for r in rows if r["time"] >= previous["time"]-3]
        nominal = 2700 if target == 1 else 2500
        if any(abs(s["governor_rpm"]-nominal) > 1. or abs(s["throttle"]-target) > .002 for s in steady):
            raise ValueError("Unexpected commanded detent")
        rpm = [s["rpm"] for s in rows]
        last = max((i for i, v in enumerate(rpm) if abs(v-nominal) > 10), default=-1)
        settled = None
        if last+1 < len(rows) and previous["time"]-rows[last+1]["time"] >= 1:
            settled = rows[last+1]["time"]-start
        def middle(key):
            return median(s[key] for s in steady)
        result.append(dict(phase=phase, target=nominal, ramp_s=ramp, settled_s=settled,
                           minimum=min(rpm), peak=max(rpm), rpm=middle("rpm"), kias=middle("kias"),
                           map_inhg=middle("map_inhg"), gph=middle("fuel_kg_s")*600/t.KG,
                           pa_ft=middle("pa_ft"), blade_deg=middle("actual_blade")))
        if settled is None or settled > ramp+3 or max(rpm) > 2730:
            errors.append(phase)
    if next(samples, None):
        raise ValueError("Extraneous governor phase")
    timing = None
    if "running_s" in log.get("sample_refs", {}):
        timing = flight_clock.compare([s for s in log["trace"] if s["phase"] != "entry"])
        if not timing["verified"]:
            errors.append("simulator clock")
    return dict(phases=result, errors=errors, clock=timing)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--weight", type=int, choices=sorted(m.LOADS), default=3150)
    parser.add_argument("--ramp", type=float, choices=(1., 3.), default=3.)
    args = parser.parse_args()
    if (args.version < 137 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or ".." in args.acf or not args.acf.endswith("/SR20_G6.acf")):
        parser.error("Use a separate 1.37+ trial")
    args.alt, args.lead, args.offset, args.climbing = 3000, 0., 790., False
    args.cg, args.flaps, args.trim, args.mode = "mid", 0, .16, "governor"
    args.baseline, args.set = False, None
    request = t.request(args, {"ktas": 105.})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(version=args.version, args=vars(args) | {"out": str(args.out)}, trace=[],
               request=request, sample_refs=REFS | flight_clock.REFS, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    args.out.mkdir(parents=True)
    with (args.out/"governor.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=45, workers=24) as api:
                m.run(api, args, log, exercise=fly)
            log["summary"] = score(log)
            print(json.dumps(log["summary"]), flush=True)
            return 2 if log["summary"]["errors"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
