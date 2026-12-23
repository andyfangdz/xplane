"""Short, hands-off ESP observations on a disposable offshore entry.

Use only through the isolated hidden Field harness after systems_entry.py.
An initial condition is set once while paused, with both servo and director
off. No axes, rates, trim, power, stability gains or forces are written.
This tests simulated indications and response, not stick force or handling.
The flight ends paused. Load a fresh entry after every observation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

import afcs_card as a
import afcs_coast as coast
import afcs_goaround as ga
import afcs_power as power
import afcs_scale as scale
from backup_card import require
import capture
from lifecycle import verify_aircraft
import toga_card as toga
import trial as t


Q = t.POS+"q"
VELOCITY = [t.POS+"local_v"+k for k in "xyz"]
REFS = {
    **ga.REFS, **coast.REFS, "true_heading": t.POS+"psi",
    "P": t.POS+"P", "R": t.POS+"R", "beta": t.POS+"beta", "height_m": t.POS+"y_agl",
    "physical_roll": "sim/flightmodel2/controls/roll_ratio",
    "stability_roll": "sim/joystick/artstab_roll_ratio",
    "left": "sim/flightmodel/controls/wing1l_ail1def",
    "right": "sim/flightmodel/controls/wing1r_ail1def",
    "roll_trim": "sim/cockpit2/controls/aileron_trim",
    **{k: t.POS+k for k in ("local_vx", "local_vy", "local_vz")},
    **{k+str(i): "sim/cockpit2/gauges/indicators/"+k+"_AHARS_deg_"+side
       for k in ("pitch", "roll") for i, side in enumerate(("pilot", "copilot"), 1)},
}
CASES = {"left": (-49., None), "right": (49., None), "shallow": (39., None),
         "up": (None, 19.), "down": (None, -18.), "neutral": (None, None),
         "subup": (None, 14.), "subdown": (None, -12.),
         "edgeup": (None, 17.9), "edgedown": (None, -15.9),
         "below": (44., None), "above": (46., None)}
# The pitch comparison starts short of either published limit. At equal
# speed, a slightly larger initial flight path angle gives a small angle
# of attack change. It allows the simulated pitch attitude to move across
# the boundary after the pause. The control inputs stay fixed throughout.
ENTRY_ANGLES = {"nearup": (16.9, 0.), "neardown": (-14.9, 0.),
                "rising": (16.9, .95), "falling": (-14.9, -.95)}
CASES.update({name: (None, pitch) for name, (pitch, _) in ENTRY_ANGLES.items()})


def path_step(name, current_pitch):
    pitch = CASES[name][1]
    if pitch is None:
        return None
    return pitch-current_pitch+ENTRY_ANGLES.get(name, (0., 0.))[1]


ZERO = (set(ga.GUARDS) | set(coast.slow.GUARDS) | {"usp", "replay", "on_ground", "path_override",
                                                "gpu", "warning", "ap_disc_cause"}) - {"disc_held"}


def orientation(yaw, pitch, bank):
    """Laminar 'Moving the Plane', local coordinates and scalar-first quaternion."""
    y, t0, b = (math.radians(x)/2 for x in (yaw, pitch, bank))
    cy, ct, cb = map(math.cos, (y, t0, b))
    sy, st, sb = map(math.sin, (y, t0, b))
    return [cy*ct*cb+sy*st*sb, cy*ct*sb-sy*st*cb, cy*st*cb+sy*ct*sb, sy*ct*cb-cy*st*sb]


def distance(q, p):
    # The two signs of a unit quaternion represent the same attitude.
    return min(math.dist(q, p), math.dist(q, [-v for v in p]))


def pitch_velocity(initial, step):
    """Rotate the no-wind path through the same pitch change at fixed speed."""
    x, y, z = initial
    h = math.hypot(x, z)
    require(52 < h < 89 and abs(y) < 3 and abs(step) <= 24, "Not a level cruise entry")
    gamma = math.atan2(y, h)+math.radians(step)
    speed = math.hypot(h, y)
    ratio = math.cos(gamma)*speed/h
    return [ratio*x, math.sin(gamma)*speed, ratio*z]


def hidden(args):
    root = args.out.resolve().parent
    require(root.name.startswith("SR20FE_") and root.parent == (args.xplane/"Output/performance-tests").resolve(),
            "Hidden test output required")
    state = json.loads((root/"session.json").read_bytes())
    simulator = state["simulator"]
    require(state["mode"] == "Field" and state["visible_simulator"] is False
            and int(state["api_port"]) == args.port and Path(state["aircraft"]).resolve() ==
            (args.xplane/args.acf).resolve()
            and Path(simulator["executable"]).resolve() == (args.xplane/"X-Plane.exe").resolve()
            and {"--no_joysticks", "--no_sound", "--no_save_prefs"} <= set(simulator["arguments"]),
            "Wrong simulator session")


def check(s, first, phase, paused, grip):
    require(s["version"] == 139 and s["enabled"] and s["aircraft_match"] and s["avionics"]
            and s["paused"] == paused and (paused or s["active"]) and s["running"]
            and s["autopilot_has_power"] and s["current"] > .01 and not any(s["backup"])
            and s["view"] == first["view"] and not any(s[k] for k in ZERO)
            and not s["servos"] and not s["flight_director_mode"] and (grip or not s["disc_held"])
            and all(abs(s[k]) < .01 for k in ("pilot", "roll_switch", "yaw_switch"))
            and all(abs(s[k]-first[k]) < .02 for k in ("flaps", "throttle", "mixture", "trim", "roll_trim")),
            phase+" power, AP, input, trim, frame or guard changed")
    require(abs(s["bank"]) < 64 and abs(s["pitch"]) < 27 and abs(s["Q"]) < 21 and abs(s["P"]) < 58
            and -8 < s["alpha"] < 12 and abs(s["beta"]) < 12 and .28 < s["g"] < 1.85
            and 93 < s["kias"] < 167 and 5400 < s["pa_ft"] < 6600 and s["height_m"] > 1500,
            phase+" outside observation range")


def set_entry(api, args, log, state):
    hidden(args)
    verify_aircraft(api, args.acf)
    require(api.get_scalar(t.PAUSED) == 1 and not state["servos"]
            and not state["flight_director_mode"], "Paused AP-off entry only")
    bank, pitch = CASES[args.case]
    current = api.get_raw(Q)
    heading = state["true_heading"]
    original = orientation(heading, state["pitch"], state["bank"])
    require(len(current) == 4 and distance(current, original) < .004, "Attitude source disagrees")
    velocity = [state["local_v"+c] for c in "xyz"]
    aim = orientation(heading, pitch if pitch is not None else state["pitch"],
                      bank if bank is not None else state["bank"])
    step = path_step(args.case, state["pitch"])
    path = pitch_velocity(velocity, step) if step is not None else velocity
    log["position"] = dict(original=current, aim=aim, velocity=velocity, path=path, path_step_deg=step)
    if bank is None and pitch is None:
        return
    try:
        if pitch is not None:
            for name, value in zip(VELOCITY, path):
                api.set_dataref(name, value)
            require(math.dist([api.get_scalar(n) for n in VELOCITY], path) < .03, "Path not set")
        api.set_dataref(Q, aim)
        require(distance(api.get_raw(Q), aim) < .001 and api.get_scalar(t.PAUSED), "Attitude not set")
    except Exception:
        verify_aircraft(api, args.acf)
        if api.get_scalar(t.PAUSED):
            if distance(api.get_raw(Q), aim) < .001:
                api.set_dataref(Q, current)
            if pitch is not None:
                for name, wanted, prior in zip(VELOCITY, path, velocity):
                    if abs(api.get_scalar(name)-wanted) < .02:
                        api.set_dataref(name, prior)
        raise


def observe(api, args, log):
    hidden(args)
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    refs = {**REFS, **(scale.READS if args.verify else {})}
    api.require_datarefs(set(refs.values()) | {Q})
    require(all(c in api.commands for c in (toga.POP, toga.OFF, a.YOKE_DISCONNECT)), "Missing command")
    log["refs"] = refs
    first = log["initial"] = a.sample(api, log, "start")
    a.guard(first, 139)
    ga.guard(first, True)
    a.check_capture(api, args, first)
    power.verify_faults(first, None)
    require(a.heading_alt(first) and abs(first["fpm"]) < 160 and abs(first["bank"]) < 2
            and abs(first["pitch"]) < 3 and abs(first["pa_ft"]-6000.) < 80
            and 120 < first["kias"] < 141 and first["flaps"] < .01 and not first["usp_events"],
            "Fresh clean offshore entry required")

    def read(label, paused=False):
        s = a.sample(api, log, label)
        check(s, first, label, paused, args.interrupt)
        return s

    def shot(name):
        t.pause(api, True, 10)
        pre = read(name+"_before", True)
        capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, name, log, paused=True)
        log["captures"][name].update(before=pre, after=read(name+"_after", True))

    capture.command(api, toga.POP)
    try:
        a.key(api, log, toga.OFF, wait=.3)
        t.pause(api, False, 10)
        begin = read("coupling_check")
        deadline = time.monotonic()+7
        while read("release")["time"]-begin["time"] < .75:
            require(time.monotonic() < deadline, "No clock")
            time.sleep(.02)
        shot("neutral")
        initial = read("ready", True)
        require(abs(initial["bank"]) < 4 and abs(initial["fpm"]) < 380, "Not trimmed")
        set_entry(api, args, log, initial)
        if args.interrupt:
            api.command(a.YOKE_DISCONNECT, 5.)
            log["commands"].append(a.YOKE_DISCONNECT)
        t.pause(api, False, 10)
        start = initial["time"]
        deadline = time.monotonic()+12
        last = -1.
        while time.monotonic() < deadline:
            s = read("observe")
            age = s["time"]-start
            if age-last > .36:
                print(round(age, 2), *(round(s[k], 4) for k in ("bank", "pitch", "kias", "roll_servo",
                      "servo_pitch", "physical_roll", "physical", "current", "disc_held")), flush=True)
                last = age
            if (age >= 3.2 or abs(s["bank"]) > 58 or abs(s["pitch"]) > 23.5 or abs(s["Q"]) > 13
                    or abs(s["P"]) > 39 or s["kias"] < 106 or s["kias"] > 154 or not .52 < s["g"] < 1.53
                    or abs(s["pa_ft"]-6000.) > 380 or s["alpha"] > 9):
                break
            if age > .48 and "response" not in log["captures"] and not args.interrupt:
                shot("response")
                t.pause(api, False, 10)
            time.sleep(.012)
        else:
            raise TimeoutError("Observation duration")
        shot("end")
    finally:
        try:
            t.pause(api, True, 10)
            verify_aircraft(api, args.acf)
            require(api.get_scalar(t.PAUSED) and not api.get_scalar(REFS["replay"]), "Pause failed")
            if args.interrupt:
                deadline = time.monotonic()+6.
                while api.get_scalar(REFS["disc_held"]) and time.monotonic() < deadline:
                    time.sleep(.05)
                require(not api.get_scalar(REFS["disc_held"]), "Grip did not release")
        finally:
            capture.command(api, toga.POP)
    rows = [s for s in log["trace"] if s["phase"] == "observe"]
    log["result"] = {k: [min(x[k] for x in rows), max(x[k] for x in rows)]
                     for k in ("bank", "pitch", "kias", "g", "roll_servo", "servo_pitch",
                               "physical_roll", "physical", "current", "disc_held")}
    if args.verify:
        scale.verify(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--case", choices=tuple(CASES), required=True)
    p.add_argument("--interrupt", action="store_true")
    p.add_argument("--verify", action="store_true", help="Check roll cues and native response on 1.39V+")
    args = p.parse_args()
    if args.verify and (args.case not in scale.ROLL or args.interrupt and args.case not in scale.ACTIVE):
        p.error("Check roll entries only. A grip comparison requires a bank beyond 45 degrees.")
    if not t.field_trial(args.acf, 139, first="u", probe=True) or args.version != 139:
        p.error("Use a separate 1.39U or later systems trial")
    if args.case in ENTRY_ANGLES and args.acf.split("/")[-2] < "r139z":
        p.error("The paired pitch comparison requires 1.39Z or later")
    hidden(args)
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, interrupt=args.interrupt,
               status="incomplete", verify=args.verify,
               trace=[], commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"esp.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                observe(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
