"""Paired pitch-trim steps in a disposable Field session, with centered pilot axes.

Two fresh 2,600 lb clean starts keep each baseline independent of the other
pulse. This measures simulated response, not trim motor speed or stick forces.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import controls as c
import trial as t
from release import VERSION


TRIM = t.REFS["trim"]
BASE = c.POWER[TRIM]


def sample(api, card, phase):
    s = c.read(api, card, phase)
    if max(abs(s["input_"+k]) for k in c.YOKE) > .005:
        raise RuntimeError("Pilot input moved")
    if abs(s["Q"]) > 10 or abs(s["bank"]) > 10 or abs(s["pitch"]) > 8 or abs(s["fpm"]) > 1500:
        raise RuntimeError("Trim attitude or rate guard")
    if phase != "entry" and (abs(s["kias"]-130) > 6 or abs(s["pa_ft"]-6000) > 120 or
            any(abs(s[k]-c.POWER[t.REFS[k]]) > .005 for k in ("throttle","mixture"))):
        raise RuntimeError("Power or flight condition changed")
    return s


def hold(api, card, phase, setting, duration):
    start_time = card["trace"][-1]["time"]
    api.set_dataref(TRIM, setting)
    first = None
    deadline = time.monotonic()+3
    while time.monotonic() < deadline:
        time.sleep(.025)
        s = sample(api, card, phase)
        if abs(s["trim"] - setting) > .003:
            if first is not None or s["time"] - start_time > .3:
                raise RuntimeError("Trim readback changed")
            continue
        if first is None:
            first = s
        if s["time"]-first["time"] >= duration:
            return s
    raise TimeoutError("Trim readback or flight clock timeout")


def measure(api, card):
    deadline = time.monotonic()+30
    gate = None
    while time.monotonic() < deadline:
        time.sleep(.05)
        start = sample(api, card, "entry")
        if start["time"] > 7:
            raise RuntimeError("No stable entry")
        if (start["time"] >= 2 and c.ready(start,card["version"]) and abs(start["Q"]) < 1 and
                abs(start["trim"]-BASE) < .003 and abs(start["bank"]) < 5 and abs(start["fpm"]) < 300
                and abs(start["kias"]-130) < 4 and abs(start["pa_ft"]-6000) < 100 and
                all(abs(start[k]-c.POWER[t.REFS[k]]) < .005 for k in ("throttle","mixture"))):
            if gate is None:
                gate = start["time"]
            if start["time"]-gate >= .3:
                break
        else:
            gate = None
    else:
        raise TimeoutError("Air start timed out")
    pulse = hold(api, card, "pulse", BASE+card["step"], .30)
    released = hold(api, card, "released", BASE, .25)
    if pulse["time"]-start["time"] > .65 or any(
            abs(released[k]-start[k]) > .10 for k in c.SURFACES["pitch"]):
        raise RuntimeError("Late pulse or elevator did not return to baseline")
    card.update(baseline=start, pulse=pulse, released=released)
    obs = dict(command_step=card["step"], trim_delta=pulse["trim"]-start["trim"],
               duration_s=pulse["time"]-start["time"], start_kias=start["kias"],
               drift_kias=pulse["kias"]-start["kias"], release_kias=released["kias"],
               start_q=start["Q"], end_q=pulse["Q"], delta_q=pulse["Q"]-start["Q"],
               release_q=released["Q"], pitch_change_deg=pulse["pitch"]-start["pitch"],
               elevator_delta_deg={k:pulse[k]-start[k] for k in c.SURFACES["pitch"]})
    card["observation"] = obs
    print(obs, flush=True)


def run(api, args, card):
    t.load(api, args, card)
    names = [c.LOCK, *c.FOREIGN, *c.YOKE.values(), *c.POWER]
    weights = {t.WT+"stations":[200.,0.,0.], t.WT+"fuel":[108.,108.]}
    api.require_datarefs([*names,*weights,*c.REFS.values()])
    original = card["before"] = api.get_batch(names)
    if any(original[k] for k in [c.LOCK,*c.FOREIGN]) or api.get_scalar(c.REFS["path_override"]):
        raise RuntimeError("Existing control override")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    for ref, pounds in weights.items():
        values = [w*t.KG for w in pounds]+[0.]*(len(api.get_raw(ref))-len(pounds))
        api.set_dataref(ref, values)
        time.sleep(.35)
        card[ref] = api.get_raw(ref)
        if any(abs(x-y)>.12 for x,y in zip(values,card[ref],strict=True)):
            raise RuntimeError("Loading mismatch")
    if not api.get_scalar(t.PAUSED) or api.get_scalar(c.REFS["servos"]):
        raise RuntimeError("Pause or servo check failed")
    try:
        api.set_dataref(c.LOCK,1)
        if api.get_scalar(c.LOCK) != 1:
            raise RuntimeError("Joystick control unavailable")
        for ref, value in {**dict.fromkeys(c.YOKE.values(),0.), **c.POWER}.items():
            api.set_dataref(ref,value)
        t.pause(api,False,10)
        measure(api,card)
    finally:
        errors = card["restore_errors"] = []
        try:
            t.pause(api,True,8)
        except Exception as exc:
            errors.append(repr(exc))
        for ref in (*c.YOKE.values(),*c.POWER,c.LOCK):
            try:
                api.set_dataref(ref,original[ref])
            except Exception as exc:
                errors.append(f"{ref} {exc}")
        after = card["after"] = api.get_batch([t.PAUSED,*names])
        if errors or not after[t.PAUSED] or any(abs(after[k]-v)>.005 for k,v in original.items()):
            raise RuntimeError("Pause or pilot input restoration failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Expected relative aircraft path")
    parser.add_argument("--offset", type=float, default=790.)
    args = parser.parse_args()
    args.baseline, args.climbing, args.alt, args.lead = False, False, 6000, 0.
    args.map, args.rpm = 22.3, 2500
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", cards=[], refs=c.REFS, power=c.POWER,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"trim.json").open("x",encoding="utf8") as stream:
        try:
            for delta in (.10,-.10):
                card = dict(step=delta, request=t.request(args,t.targets(args)), trace=[], version=args.version)
                log["cards"].append(card)
                with t.XPlaneApi(args.port,timeout=20,workers=12) as api:
                    run(api,args,card)
            log["status"] = "observations_only"
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log,stream,indent=2)


if __name__ == "__main__":
    main()
