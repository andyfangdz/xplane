"""Simulator-only airborne transition from unpowered windmilling to flight idle.

Uses the glide pilot on a disposable flight. Checks the native combustion
flag, mixture and fuel, release and return of both linkage overrides and
the transfer of engine losses. There is no starter, failure, throttle
advance, propeller command or power override during the transition.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import time

import glide as g


IDLE = 390./552.
AFTER_S = 12.


def restored(s, version, target):
    return (g.configured(s,version,False,target) and not s["conflict"]
            and abs(s["mixture"]-.8) <= .002 and abs(s["mixture_engine"]-.8) <= .002
            and s["fuel_kg_s"] > 0 and abs(s["governor_rpm"]-2500.) <= 1.
            and abs(s["drag_ratio"]-IDLE) < .001 and abs(s["windmill_loss"]-IDLE) < .001)


def fly(api, log):
    pilot,window = g.Pilot(),[]
    previous = 0.
    deadline = time.monotonic()+125.
    while time.monotonic() < deadline:
        time.sleep(.035)
        s = g.sample(api,log)
        now = s["time"]
        if now > 105. or s["rpm"] > 2850. or s["conflict"]:
            raise RuntimeError("Flight duration, speed or ownership guard")
        if now < .6 or now <= previous:
            continue
        dt = min(.18,now-previous)
        previous = now
        if "restore_mixture_s" not in log:
            if g.power_ready(api,log,s) and now > 8. and g.stable(s):
                window.append(s)
                while len(window) > 1 and now-window[1]["time"] >= 10.:
                    window.pop(0)
                measurement = g.measure(window,True)
                if measurement:
                    log.update(measurement=measurement,restore_mixture_s=now)
                    api.set_dataref(g.t.MIXTURE,g.SETTINGS[g.t.MIXTURE])
            else:
                window.clear()
        elif now-log["restore_mixture_s"] >= AFTER_S:
            return
        for axis,command in pilot.step(s,dt).items():
            api.set_dataref(g.c.YOKE[axis],command)
    raise TimeoutError("No complete windmilling and recovery trace")


def transition(rows, version, target):
    """Use the last unpowered sample as the command's lower time bound."""
    start = rows[0]["time"]
    if (len(rows)<4 or not g.configured(rows[0],version,True,target)
            or rows[-1]["time"]-start < AFTER_S
            or any(not 0 < b["time"]-a["time"] <= .35 for a,b in zip(rows,rows[1:]))):
        raise ValueError("Missing transition samples")
    if any(not g.airframe_ok(s,version,target=target) or s["warning"] or s["conflict"]
           or s["starter"] or s["fuel_flow_override"] or s["mixture_override"] or s["servos"]
           or s["paused"] or s["path_override"] or s["lock"] != 1 or not 500 < s["rpm"] < 2850
           or any(v for k,v in s.items() if k.startswith("foreign_"))
           or not all(math.isfinite(v) for v in s.values()) for s in rows):
        raise ValueError("Invalid recovery or unexpected ownership")

    def first(predicate):
        return next((s["time"]-start for s in rows[1:] if predicate(s)),None)

    command = first(lambda s: s["mixture"] > .79)
    combustion = first(lambda s: s["running"] == 1 and s["fuel_kg_s"] > 0)
    override = first(lambda s: s["prop_override"] == s["throttle_override"] == s["coupled"] == 1)
    complete = first(lambda s: restored(s,version,target))
    last = [s for s in rows if s["time"]-start >= AFTER_S-3.]
    errors = []
    if command is None:
        raise ValueError("Mixture restoration not observed")
    if combustion is None:
        errors.append("No fuelled combustion")
    if override is None:
        errors.append("Governor and throttle did not recouple")
    if complete is None or any(not restored(s,version,target) for s in last):
        errors.append("Flight idle did not hold for the final three seconds")
    elif any(not restored(s,version,target) for s in rows if s["time"]-start >= complete):
        errors.append("Interruption after recovery")
    return dict(first_mixture_s=command,combustion_s=combustion,both_overrides_s=override,
                idle_s=complete,initial_rpm=rows[0]["rpm"],initial_loss=rows[0]["drag_ratio"],
                native_demand_rpm=rows[0]["gov_rad_s"]*30/math.pi,
                prop_handle_rpm=rows[0]["prop_handle"]*30/math.pi,
                initial_blade_deg=rows[0]["blade_deg"],
                final_blade_deg=fmean(s["blade_deg"] for s in last),
                final_rpm=fmean(s["rpm"] for s in last),final_loss=fmean(s["drag_ratio"] for s in last),
                final_fuel_kg_s=fmean(s["fuel_kg_s"] for s in last),peak_rpm=max(s["rpm"] for s in rows),
                max_speed_error=max(abs(s["kias"]-target["kias"]) for s in rows),failures=errors)


def score(j):
    if (j["status"] != "relight_pending_log_review" or not j["windmill"]
            or j["acf"] != j["request"]["data"]["aircraft"]["path"]
            or j.get("friction") is not None or j["restore_errors"] or not j["after"][g.t.PAUSED]
            or not j["before"] or any(not abs(j["after"][k]-v) <= .01 for k,v in j["before"].items())):
        raise ValueError("Invalid aircraft identity, settings or restoration")
    weight = j["weight_lb"]
    target = dict(weight=weight,kias=j["target_kias"],flaps=0.,window=10.)
    for key,weights in g.LOADINGS[weight][0].items():
        actual = j[key+"_kg"]
        if len(actual)<len(weights) or any(
                not abs(v-(weights[i]*g.t.KG if i<len(weights) else 0.)) <= .12 for i,v in enumerate(actual)):
            raise ValueError("Incorrect station or tank")
    a,b = j["measurement"]["start_s"],j["restore_mixture_s"]
    if not (0 < j["cutoff_s"] < j["windmill_s"] <= a < b == j["measurement"]["end_s"]
            and any(s["running"] and s["fuel_kg_s"] > 0 and s["time"] <= j["cutoff_s"] for s in j["trace"])):
        raise ValueError("Invalid power sequence")
    trace = j["trace"]
    if any(not x["time"] <= y["time"] for x,y in zip(trace,trace[1:])):
        raise ValueError("Nonmonotonic flight clock")
    rows = [s for s in trace if a <= s["time"] <= b]
    if (not rows or g.measure(rows,True,target) != j["measurement"] or any(
            not g.configured(s,j["version"],True,target) or s["conflict"]
            or not 0 < s["windmill_loss"] < 1 or not abs(s["drag_ratio"]-s["windmill_loss"]) <= .002
            for s in rows)):
        raise ValueError("Unverified engine-off interval")
    return transition([s for s in j["trace"] if s["time"] >= b],j["version"],target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--port",type=int,required=True)
    p.add_argument("--acf",required=True)
    p.add_argument("--version",type=int,required=True)
    p.add_argument("--weight",type=int,choices=sorted(g.BEST_KIAS),required=True)
    p.add_argument("--kias",type=int,choices=(92,95,100,110),required=True)
    args = p.parse_args()
    if args.version < 137:
        p.error("Requires coupling and loss telemetry from 1.37 or later")
    args.baseline,args.climbing,args.alt,args.offset,args.lead = False,False,6000,790.,0.
    g.TARGET.update(weight=args.weight,kias=args.kias,flaps=0.,window=10.)
    g.REFS.update({k:g.t.MOD+k for k in ("governor_rpm","windmill_loss","conflict")})
    g.REFS.update(gov_rad_s=g.t.REFS["gov_rad_s"],prop_handle=g.t.ACT+"prop_rotation_speed_rad_sec")
    request = g.t.request(args,{"ktas":args.kias*1.1})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(version=args.version,request=request,windmill=True,trace=[],sample_refs=g.REFS,
               weight_lb=args.weight,target_kias=args.kias,status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(g.__file__).read_bytes()).hexdigest())
    args.out.mkdir(parents=True,exist_ok=False)
    with (args.out/"relight.json").open("x",encoding="utf8") as stream:
        try:
            with g.t.XPlaneApi(args.port,timeout=15,workers=12) as api:
                g.run(api,args,log,profile_flight=fly)
            log["status"] = "relight_pending_log_review"
            log["result"] = score(log)
            print(log["result"])
            return 2 if log["result"]["failures"] else 0
        except Exception as exc:
            log.update(status="rejected",error=repr(exc))
            raise
        finally:
            json.dump(log,stream,indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
