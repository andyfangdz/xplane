"""Observe the Field AP breaker and axis faults at a dedicated paused cruise.

One fault per offshore load. Use a real panel breaker for the servo or
controller feed. Never issue an engage command, write AP modes or touch an
axis. All inputs are restored before leaving the simulation paused.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_pixels as verify
import air_sensors as air
import backup_card as b
import capture
from lifecycle import verify_aircraft
import sensor_labels as pixels
import trial as t

FAILURE = {"ap_servos": "auto_servos", "keypads": "otto", "roll": "servo_ailn", "pitch": "servo_elev",
           "pitch_trim": "trim_elv"}
CIRCUITS = ("ap_servos", "keypads", "pitch_trim")
OPEN = tuple("cb_"+name+"_open" for name in CIRCUITS)
PANEL = b.key(b.PILOT, "ap")
CASES = (*FAILURE, "panel")
REFS = {
    **a.REFS,
    **{k: t.MOD+k for k in (*air.WARN, *OPEN, "breakers_open", *(f"cb_{k}_amps" for k in CIRCUITS),
        "keypads_powered", "gps_solution", "sensor_compare", "standby_failed")},
    **{"failure_"+k: "sim/operation/failures/rel_"+v for k, v in FAILURE.items()},
    "disc_held": t.MOD+"disconnect_held",
    "roll_servo": "sim/joystick/servo_roll_ratio",
    "pitch_servo": "sim/joystick/servo_pitch_ratio",
    "ap_lamp": "sim/cockpit2/annunciators/autopilot",
    "trim_lamp": "sim/cockpit2/annunciators/autopilot_trim_fail",
    "tas_mps": t.REFS["tas_mps"],
}
PRISTINE = (*OPEN, "breakers_open", "disc_held", "sensor_compare", "standby_failed",
            "ap_disc_cause", "gps1_failed", "gps2_failed", "menu", "overlay",
            "approach_status", "glideslope_status", *("failure_"+k for k in FAILURE))
FIXED = ("backup", "source", "gps_id", "view", "mfd_page", "altitude_dial_ft",
         "heading_dial_deg_mag_pilot", "gps_solution", "overlay", "menu")


def verify_faults(s, expected):
    for name in FAILURE:
        b.require(s["failure_"+name] == (6 if expected == name else 0), "Unexpected selector "+name)
    for name in CIRCUITS:
        b.require(s["cb_"+name+"_open"] == int(expected == name), "Breaker "+name)
        if expected == name:
            b.require(abs(s["cb_"+name+"_amps"]) < .01, name+" still drawing")
    b.require(s["breakers_open"] == int(expected in CIRCUITS) and
              s["keypads_powered"] == int(expected != "keypads"), "Unexpected panel response")


@contextmanager
def interrupt(api, log, case):
    if case == "panel":
        a.key(api, log, PANEL, wait=.15)
        yield
        return
    native = REFS["failure_"+case]
    b.require(api.get_scalar(native) == 0, "Pre-existing fault")
    if case in CIRCUITS:
        selector = REFS["cb_"+case+"_open"]
        command = t.MOD+"cb_"+case
        b.require(not api.get_scalar(selector), "Breaker already open")
        try:
            a.key(api, log, command, wait=.6)
            b.require(api.get_scalar(selector) == 1 and api.get_scalar(native) == 6, "Feed stayed on")
            yield
        finally:
            if api.get_scalar(selector) == 1:
                a.key(api, log, command, wait=.6)
            b.require(not api.get_scalar(selector), "Breaker did not close")
    else:
        try:
            api.set_dataref(native, 6)
            b.require(api.get_scalar(native) == 6, "Failed to set axis fault")
            yield
        finally:
            if api.get_scalar(native) == 6:
                api.set_dataref(native, 0)
            b.require(api.get_scalar(native) == 0, "Axis fault was changed externally")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    refs = log["refs"] = REFS.copy()
    if args.verify:
        refs.update({k: t.MOD+k for k in verify.CONTROL})
    api.require_datarefs(set(refs.values()))
    for cmd in (PANEL, a.YOKE_DISCONNECT, *(t.MOD+"cb_"+k for k in CIRCUITS)):
        b.require(cmd in api.commands, "Missing AP control "+cmd)
    start = log["initial"] = a.sample(api, log, "initial")
    a.guard(start, args.version)
    a.check_capture(api, args, start)
    b.require(start["paused"] and a.heading_alt(start) and start["source"] == 2
              and start["gps_id"] in ("", "KLAX") and start["gps_solution"] == 3
              and abs(start["latitude"]-32) < 1 and abs(start["longitude"]+121) < 1
              and abs(start["pa_ft"]-6000) < 80 and abs(start["bank"]) < 3
              and abs(start["fpm"]) < 200 and not any(start[k] for k in PRISTINE),
              "Requires healthy, paused offshore HDG/ALT cruise")
    verify_faults(start, None)
    if args.verify:
        b.require(not start["afcs_faults"], "Pre-existing system fault")
    case = args.case
    selected = None if case == "panel" else case

    def read(label, expected=None, seconds=.2, paused=False):
        deadline = time.monotonic()+8+3*seconds
        began = None
        while time.monotonic() < deadline:
            s = a.sample(api, log, label)
            # A deliberate controller or servo feed interruption can remove
            # power. The normal guard remains in force for every other input.
            a.guard(s, args.version, interrupted_feed=expected)
            b.require(bool(s["paused"]) == paused and (paused or s["active"]) and
                      60 < s["tas_mps"] < 88 and not s["external"] and not s["pfd_overlay"]
                      and all(s[k] == start[k] for k in FIXED), "Unexpected change "+label)
            if began is None:
                began = s["time"]
            if paused or s["time"]-began >= seconds:
                verify_faults(s, expected)
                return s
            time.sleep(.075)
        raise TimeoutError(label)

    def shot(label, expected=None, seconds=.35):
        first = read(label+"_before", expected, seconds)
        capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, label, log, paused=False)
        last = read(label+"_after", expected, 0)
        frame = pixels.frame_at(args.out, log, label)
        observed = air.ap_pixels(frame)
        log["captures"][label].update(before=first, after=last, ap_pixels=observed,
                                        status_pixels=verify.status_pixels(frame))
        print(label, "power AP FD lat vert lamp disc cause", *(first[k] for k in
              ("autopilot_has_power", "servos", "flight_director_mode", "heading_mode",
               "vertical_mode", "ap_lamp", "autopilot_disconnect", "ap_disc_cause")), observed, flush=True)
        return last

    try:
        t.pause(api, False, 8)
        a.key(api, log, b.d.PFD, wait=.75)
        try:
            b.require(a.heading_alt(shot("normal")), "HDG/ALT unstable")
            with interrupt(api, log, case):
                shot("early", selected)
                late = shot("sustained", selected, 5.5)
                if not args.repair_first and late["ap_disc_cause"] and not late["servos"]:
                    a.key(api, log, a.YOKE_DISCONNECT, duration=.28, wait=.38)
                    shot("ack", selected)
            final = shot("restored", seconds=1.3)
            if final["ap_disc_cause"] and not final["servos"]:
                a.key(api, log, a.YOKE_DISCONNECT, duration=.28, wait=.38)
                shot("ack_restored")
        finally:
            a.key(api, log, b.d.PFD)
    finally:
        t.pause(api, True, 8)
        after = log["after"] = read("paused", paused=True)
        b.require(not any(after[k] for k in PRISTINE) and after["paused"], "Incomplete restoration")
    if args.verify:
        log["verified"] = verify.verify(log, args.out)
        log["status"] = "passed"
    else:
        log["status"] = "observations_only"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--case", choices=CASES, required=True)
    p.add_argument("--verify", action="store_true", help="Verify failure and AP indications on newer trials")
    p.add_argument("--repair-first", action="store_true", help="Restore before acknowledging the disconnect")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    args = p.parse_args()
    if not t.field_trial(args.acf, 139):
        p.error("Use a dedicated systems trial")
    if args.repair_first and args.case not in verify.STOPS:
        p.error("Choose an automatic disconnect case for --repair-first")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, case=args.case, acf=args.acf, trace=[], commands=[], captures={},
               repair_first=args.repair_first,
               status="incomplete", script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"power.json").open("x", encoding="utf8") as out:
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
