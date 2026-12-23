"""Isolate the X-Plane director from real controls in the offshore test rig.

Measure whether an already-coupled native AP follows a small change to a
single FD command. No direct engagement, axis, trim, servo, mode or ESP
writes. Only the axis-specific flight-director flag and its writable
command are used, never the AP override. Requires the hidden harness and
a fresh, paused systems_entry.py flight. Reload after each probe.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_goaround as ga
import afcs_power as power
from backup_card import require
from lifecycle import verify_aircraft
import trial as t

REFS = {**ga.REFS,
        "override_esp": "sim/operation/override/override_esp",
        "yoke_pitch": "sim/joystick/yoke_pitch_ratio",
        "yoke_roll": "sim/joystick/yoke_roll_ratio",
        **{"command_"+k: "sim/cockpit/autopilot/flight_director_"+k for k in ("pitch", "roll")}}


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(REFS.values()))
    axis = args.axis
    key, ref = "override_fd_"+axis, "command_"+axis
    lock, dial = REFS[key], REFS[ref]
    target = 1.8 if axis == "pitch" else 4.
    log["refs"], log["target"] = REFS, target
    other = "override_fd_"+("pitch" if axis == "roll" else "roll")

    def read(phase, frozen, owned):
        s = a.sample(api, log, phase)
        a.guard(s, args.version)
        require(not any(s[k] for k in (*power.PRISTINE, "side", "override_fd", other,
                                      "override_nav", "override_esp", "afcs_faults", "external"))
                and not any(s["backup"]) and a.heading_alt(s) and s[key] == owned
                and s["paused"] == frozen and (s["active"] or frozen)
                and abs(s["latitude"]-32) < 1 and abs(s["longitude"]+121) < 1
                and abs(s["bank"]) < 10 and abs(s["pitch"]) < 6 and abs(s["fpm"]) < 950
                and abs(s["pa_ft"]-6000.) < 125 and abs(s["yoke_roll"]) < .01
                and abs(s["yoke_pitch"]) < .01, "Lost clean offshore conditions at "+phase)
        return s

    def watch(name, duration, owned):
        deadline = time.monotonic()+12
        first = s = read(name, False, owned)
        while s["time"]-first["time"] < duration:
            require(time.monotonic() < deadline, "No simulation time")
            time.sleep(.025)
            s = read(name, False, owned)
        print(name, *(round(s[k], 4) for k in (ref, "flight_director_"+axis+"_deg",
                                               axis+"_servo", "pitch", "bank", "fpm", "trim")), flush=True)
        return s

    start = log["initial"] = read("initial", True, False)
    ga.guard(start, True)
    power.verify_faults(start, None)
    require(abs(start["bank"]) < 3 and abs(start["fpm"]) < 180 and abs(start[ref]) < 2.,
            "Unsettled entry")
    owned = False
    try:
        t.pause(api, False, 10)
        watch("baseline", 1., False)
        t.pause(api, True, 10)
        before = log["before"] = read("isolated", True, False)
        require(not api.get_scalar(lock), "Busy director")
        api.set_dataref(lock, 1)
        owned = api.get_scalar(lock) == 1
        require(owned, "Director refused")
        api.set_dataref(dial, target)
        frozen = read("request", True, True)
        if abs(frozen[ref]-target) > .03:
            log["limited"] = "Director reference refused"
        else:
            t.pause(api, False, 10)
            log["result"] = watch("probe", 3., True)
    finally:
        try:
            t.pause(api, True, 10)
            verify_aircraft(api, args.acf)
            require(api.get_scalar(t.PAUSED) == 1, "Release requires pause")
            if owned and api.get_scalar(lock) == 1:
                try:
                    if abs(api.get_scalar(dial)-target) < .03:
                        api.set_dataref(dial, before[ref])
                finally:
                    api.set_dataref(lock, 0)
                require(not api.get_scalar(lock), "Unrestored director")
        finally:
            t.pause(api, True, 10)
    t.pause(api, False, 10)
    try:
        watch("native", 3.5, False)
    finally:
        t.pause(api, True, 10)
    log["after"] = read("restored", True, False)
    log["status"] = "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--axis", choices=("pitch", "roll"), required=True)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, axis=args.axis, status="incomplete", trace=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"bars.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
