"""One simulated trim command during offshore coupling, with AP and FD readback.

Dedicated Field trials only. No feedback, controller, flight axis or
autopilot override. The only writable dataref is the tested trim channel
for restoration while paused. Reload the cruise fixture after each flight.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_pixels as flags
import afcs_power as power
import air_sensors as air
import backup_card as b
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import trial as t


ROCKERS = {"left": ("aileron_trim_left", "roll_trim", -1),
           "right": ("aileron_trim_right", "roll_trim", 1),
           "up": ("pitch_trim_up_elec", "trim", 1),
           "down": ("pitch_trim_down_elec", "trim", -1)}
REFS = {
    **power.REFS,
    "roll_trim": "sim/cockpit2/controls/aileron_trim",
    "roll_failed": "sim/operation/failures/rel_trim_ail",
    "open_roll": t.MOD+"cb_roll_trim_open",
    "amps_roll": t.MOD+"cb_roll_trim_amps",
    "side": t.AP+"autopilot_source",
    "override_fd": "sim/operation/override/override_flightdir",
    "override_nav": "sim/operation/override/override_nav_heading",
}
CLEAR = ("side", "override_fd", "override_nav", "open_roll", "roll_failed", "pfd_overlay", "external")


def restore(api, key, prior):
    b.require(key in ("roll_trim", "trim") and api.get_scalar(REFS["paused"]) == 1,
              "Restore trim only while paused")
    ref = REFS[key]
    current = api.get_scalar(ref)
    b.require(-.65 < prior < .65 and abs(current-prior) < .12, "Unexpected trim movement")
    if abs(current-prior) > .00001:
        api.set_dataref(ref, prior)
    b.require(abs(api.get_scalar(ref)-prior) <= .00001, "Failed trim restoration")


def validate(log):
    switch, start, end = log["switch"], log["initial"], log["after"]
    _, axis, sign = ROCKERS[switch]
    roll = axis == "roll_trim"
    shots = log["captures"]
    names = {"normal", "early", "sustained"} | ({"ack"} if roll else set())
    b.require(set(shots) == names, "Wrong sequence of indications")
    delta = (shots["early"]["before"][axis]-shots["normal"]["after"][axis])*sign
    b.require(.0002 < delta < .09, f"Unconfirmed {switch} input {delta}")
    for name, item in shots.items():
        nominal = name == "normal"
        alarm = roll and name in ("early", "sustained")
        p = item["ap_pixels"]
        flags.require_status(item["status_pixels"], None, name)
        for s in (item["before"], item["after"]):
            b.require(s["ap_disc_cause"] == (16 if alarm else 0)
                      and s["ap_disc_events"]-start["ap_disc_events"] == int(roll and not nominal)
                      and s["ap_disc_ack"]-start["ap_disc_ack"] == int(name == "ack")
                      and not s["afcs_faults"] and s["afcs_release_blocked"] == start["afcs_release_blocked"]
                      and s["heading_mode"] == 1 and s["vertical_mode"] == 6
                      and s["flight_director_mode"] == (2 if nominal else 1)
                      and s["servos"] == s["ap_lamp"] == int(nominal), name+" unexpected AP/FD state")
        if alarm:
            b.require(min(p["red"], p["white"]) > 32 and max(p["white"], p["red"]) > 220
                      and p["green"] < 15 and p["amber"] < 12, "Automatic warning missing")
        elif nominal:
            b.require(p["ap"], "No initial AP")
        elif name == "early":
            b.require(not p["ap"] and p["red"] < 12, "Unexpected automatic warning")
        else:
            b.require(p["fd"] and not p["ap"] and max(p["red"], p["amber"]) < 12,
                      "Expected flight director")
    b.require(not shots["sustained"]["before"]["autopilot_disconnect"]
              and not end["servos"] and not end["disc_held"] and not end["ap_disc_cause"]
              and end["paused"], "Sustained warning or final state")
    if roll:
        b.require(shots["sustained"]["before"]["ap_disc_age_s"] > 5.1
                  and end["ap_disc_pulses"] == shots["ack"]["after"]["ap_disc_pulses"]
                  > start["ap_disc_pulses"], "Unconfirmed warning continuation")
    else:
        b.require(end["ap_disc_pulses"] == start["ap_disc_pulses"], "False automatic continuation")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    refs = log["refs"] = REFS.copy()
    if args.verify:
        refs.update({k: t.MOD+k for k in flags.CONTROL})
    api.require_datarefs(set(refs.values()))
    switch, axis, _ = ROCKERS[args.switch]
    command = "sim/flight_controls/"+switch
    for key in (command, a.YOKE_DISCONNECT, b.d.PFD):
        b.require(key in api.commands, "Missing "+key)
    start = log["initial"] = a.sample(api, log, "initial")
    a.guard(start, args.version)
    a.check_capture(api, args, start)
    power.verify_faults(start, None)
    b.require(start["paused"] and a.heading_alt(start) and start["source"] == 2
              and start["gps_id"] in ("", "KLAX") and start["gps_solution"] == 3
              and abs(start["latitude"]-32) < 1 and abs(start["longitude"]+121) < 1
              and abs(start["pa_ft"]-6000) < 80 and abs(start["bank"]) < 3
              and abs(start["fpm"]) < 200 and abs(start["roll_trim"]) < .03 and abs(start["trim"]) < .4
              and not any(start[k] for k in (*power.PRISTINE, *CLEAR)),
              "Requires paused offshore AP trial")

    def observe(label, seconds):
        initial = None
        limit = time.monotonic()+6+seconds*3
        while time.monotonic() < limit:
            s = a.sample(api, log, label)
            a.guard(s, args.version)
            power.verify_faults(s, None)
            b.require(s["active"] and not s["paused"] and not any(s[k] for k in CLEAR)
                      and not s["disc_held"] and 60 < s["tas_mps"] < 88
                      and abs(s[axis]-start[axis]) < .10
                      and all(s[k] == start[k] for k in power.FIXED), "Unexpected change "+label)
            if initial is None:
                initial = s["time"]
            if s["time"]-initial >= seconds:
                return s
            time.sleep(.08)
        raise TimeoutError(label)

    def shot(name, seconds):
        before = observe(name+"_before", seconds)
        capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, name, log, paused=False)
        after = observe(name+"_after", 0)
        frame = frame_at(args.out, log, name)
        measured = air.ap_pixels(frame)
        log["captures"][name].update(before=before, after=after, ap_pixels=measured,
                                     status_pixels=flags.status_pixels(frame))
        print(name, axis, "servo FD cause", *(before[k] for k in
              (axis, "servos", "flight_director_mode", "ap_disc_cause")), measured, flush=True)
        return after

    changed = False
    try:
        t.pause(api, False, 8)
        a.key(api, log, b.d.PFD, wait=.72)
        try:
            normal = shot("normal", .44)
            b.require(a.heading_alt(normal) and abs(normal["bank"]) < 3
                      and not normal["autopilot_disconnect"], "AP not stable")
            changed = True
            a.key(api, log, command, duration=.14, wait=.08)
            shot("early", .24)
            late = shot("sustained", 5.65)
            if late["ap_disc_cause"] and not late["servos"]:
                a.key(api, log, a.YOKE_DISCONNECT, duration=.25, wait=.42)
                shot("ack", .2)
        finally:
            a.key(api, log, b.d.PFD)
    finally:
        t.pause(api, True, 8)
        if changed:
            restore(api, axis, start[axis])
        end = log["after"] = a.sample(api, log, "paused")
        a.guard(end, args.version)
        b.require(end["paused"] and not any(end[k] for k in (*power.PRISTINE, *CLEAR)),
                  "Unexpected final controls")
    if args.verify:
        validate(log)
    log["status"] = "passed" if args.verify else "observations_only"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--switch", choices=ROCKERS, required=True)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, choices=(139,), required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    args = p.parse_args()
    if not t.field_trial(args.acf, 139):
        p.error("Use only an isolated Field systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(switch=args.switch, acf=args.acf, trace=[], commands=[], captures={},
               status="incomplete", script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"trim.json").open("x", encoding="utf8") as out:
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
