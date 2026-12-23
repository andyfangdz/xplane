"""Observe an isolated secondary attitude indication in an offshore test.

Use only after systems_entry.py in a hidden, joystick-disabled 1.39 trial.
The optional one-time write affects only an indicated AHRS 2 value, never
the aircraft's orientation, pilot indication, controls, failures or trim.
If X-Plane refreshes the instrument immediately, record the lack of an
excitation. Do not drive overrides or reapply a discarded value.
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
import capture
from lifecycle import verify_aircraft
import toga_card as toga
import trial as t

AHRS = "sim/cockpit2/gauges/indicators/"
REFS = {**ga.REFS,
        **{axis+str(i): AHRS+axis+"_AHARS_deg_"+side
           for axis in ("pitch", "roll") for i, side in enumerate(("pilot", "copilot"), 1)},
        "roll_input": "sim/joystick/yoke_roll_ratio",
        "pitch_input": "sim/joystick/yoke_pitch_ratio"}
EXCLUDE = {"sensor_compare", "ap_disc_cause", "disc_held"}


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(REFS.values()))
    log["refs"] = REFS
    original = log["initial"] = a.sample(api, log, "initial")
    a.guard(original, 139)
    a.check_capture(api, args, original)
    ga.guard(original, True)
    power.verify_faults(original, None)
    axis = args.axis
    one, two = axis+"1", axis+"2"
    require(a.heading_alt(original) and abs(original[one]-original[two]) <= .3
            and not original["sensor_compare"] and abs(original["bank"]) < 3
            and abs(original["fpm"]) < 155 and abs(original["pa_ft"]-6000.) < 80,
            "Fresh, aligned HDG/ALT required")

    def sample(label, paused=False):
        s = a.sample(api, log, label)
        require(all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                         "autopilot_has_power"))
                and not any(s[k] for k in set(ga.GUARDS)-EXCLUDE)
                and s["paused"] == paused and (paused or s["active"]) and s["version"] == 139
                and s["view"] == original["view"] and not any(s["backup"])
                and not any(s[k] for k in ("replay", "path_override", "on_ground", "gpu"))
                and not any(s["override_"+k] for k in a.OVERRIDES)
                and max(abs(s[k]) for k in ("roll_input", "pitch_input")) < .01
                and all(abs(s[k]-original[k]) < .015 for k in ("flaps", "mixture", "throttle")),
                "External change or loss of system")
        require(abs(s["bank"]) < 13 and abs(s["pitch"]) < 12 and 100 < s["kias"] < 150
                and 5770 < s["pa_ft"] < 6220 and abs(s["fpm"]) < 1530, "Position guard")
        return s

    def watch(label, seconds):
        start = sample(label)
        end = time.monotonic()+6.
        while time.monotonic() < end:
            s = sample(label)
            if s["time"]-start["time"] >= seconds:
                return s
            time.sleep(.01)
        raise TimeoutError(label)

    def shot(name):
        t.pause(api, True, 10)
        pre = sample(name+"_before", True)
        capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, name, log, paused=True)
        log["captures"][name].update(before=pre, after=sample(name+"_after", True))
        print(name, *(round(pre[k], 3) for k in (one, two, "sensor_compare", "servos",
                                      "flight_director_mode", "ap_disc_cause")), flush=True)

    target = None
    capture.command(api, toga.POP)
    try:
        shot("aligned")
        target = log["target"] = original[two]+(8. if axis == "pitch" else -9.)
        api.set_dataref(REFS[two], target)
        sample("pulse", True)
        t.pause(api, False, 10)
        watch("offset", .83)
        shot("offset")
    finally:
        try:
            verify_aircraft(api, args.acf)
            t.pause(api, True, 10)
            require(api.get_scalar(t.PAUSED) and not api.get_scalar(REFS["replay"]), "Pause required")
            if target is not None and abs(api.get_scalar(REFS[two])-target) <= .1:
                api.set_dataref(REFS[two], original[two])
            t.pause(api, False, 10)
            try:
                watch("restoring", .48)
                if api.get_scalar(REFS["ap_disc_cause"]) and not api.get_scalar(REFS["servos"]):
                    a.key(api, log, a.YOKE_DISCONNECT, duration=.16, wait=.33)
                shot("restored")
            finally:
                t.pause(api, True, 10)
        finally:
            capture.command(api, toga.POP)
        after = log["after"] = a.sample(api, log, "after")
        require(after["paused"] and abs(after[one]-after[two]) < .5
                and not after["sensor_compare"] and not after["ap_disc_cause"], "Instrument restoration")
    live = [s for s in log["trace"] if s["phase"] == "offset"]
    log["result"] = dict(n=len(live), peak_difference=max(abs(s[one]-s[two]) for s in live),
                         disagree=sum(bool(s["sensor_compare"]) for s in live),
                         coupled=sum(bool(s["servos"]) for s in live))
    print(log["result"], flush=True)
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
    log = dict(version=args.version, acf=args.acf, axis=args.axis, status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"compare.json").open("x", encoding="utf8") as out:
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
