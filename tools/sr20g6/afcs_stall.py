"""Observe the native stall-warning path under an already coupled pilot AP.

Disposable offshore simulation only, from a fresh cruise test. Reduce
simulated power. Leave all axes, trim, protections, AP and failure flags
alone. Stop just after the warning input, or earlier at an envelope guard.
Reload immediately after the test. No attempt to fly through the break.
"""

import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_pixels as flags
import afcs_power as p
import afcs_trim
import air_sensors as air
import backup_card as b
from backup_card import require
import capture
import cas_card as cas
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import stall_detector
import stalls
import trial as t

REFS = {
    **{
        k: afcs_trim.REFS[k]
        for k in (
            "time",
            "version",
            "aircraft_match",
            "enabled",
            "active",
            "replay",
            "on_ground",
            "paused",
            "servos",
            "flight_director_mode",
            "autopilot_has_power",
            "autopilot_disconnect",
            "heading_mode",
            "vertical_mode",
            "bank",
            "pitch",
            "fpm",
            "pa_ft",
            "kias",
            "avionics",
            "running",
            "throttle",
            "mixture",
            "trim",
            "flaps",
            "breakers_open",
            "path_override",
            "disc_held",
            "side",
            "override_fd",
            "override_nav",
            "gps_id",
            "ap_lamp",
            "backup",
            "external",
            "view",
            *("override_" + k for k in a.OVERRIDES),
            *air.WARN,
        )
    },
    **{k: t.MOD + k for k in (*flags.CONTROL, "cas_practice", "cas_warnings", "cas_cautions")},
    **{k: stalls.REFS[k] for k in ("alpha", "warning", "g", "Q")},
    **{k: r for k, r in cas.REFS.items() if k.startswith("line_")},
    "detector": stall_detector.FAULT,
    "feed": stall_detector.CB + "_amps",
    "stall_angle": stall_detector.EXTRA["threshold"],
    "fd_pitch": t.AP + "flight_director_pitch_deg",
    "servo_pitch": p.REFS["pitch_servo"],
}
CLEAN = (
    "on_ground",
    "path_override",
    "replay",
    "side",
    "override_fd",
    "override_nav",
    "external",
    "breakers_open",
    "disc_held",
    "cas_practice",
    "afcs_faults",
    "detector",
    *("override_" + k for k in a.OVERRIDES),
)


def guard(s, initial):
    require(
        all(
            s[k] == 1
            for k in ("enabled", "active", "aircraft_match", "avionics", "autopilot_has_power", "running")
        )
        and not any(s[k] for k in CLEAN)
        and s["view"] == initial["view"]
        and s["version"] == 139
        and not any(s["backup"])
        and s["feed"] > 0.01
        and not s["paused"],
        "Lost clean aircraft, power or pilot ownership",
    )
    require(
        abs(s["flaps"]) < 0.01
        and abs(s["mixture"] - initial["mixture"]) < 0.01
        and abs(s["bank"]) < 17
        and -9 < s["pitch"] < 19
        and abs(s["Q"]) < 22
        and 56 < s["kias"] < 146
        and -4 < s["alpha"] < 17
        and 0.64 < s["g"] < 1.38
        and 5680 < s["pa_ft"] < 6260
        and abs(s["fpm"]) < 1450,
        "Deceleration guard",
    )


def validate(log, folder):
    rows = log["trace"]
    start = rows[0]
    onset = next((s for s in rows if s["warning"]), None)
    lost = next((s for s in rows if not s["servos"]), None)
    require(onset is not None, "No measured detector activation")
    require(lost is not None and abs(lost["time"] - onset["time"]) < 0.48, "No associated AP release")
    end = log["after"]
    require(
        end["paused"]
        and not end["servos"]
        and end["flight_director_mode"] in (0, 1)
        and end["ap_disc_events"] - start["ap_disc_events"] == 1
        and end["ap_disc_cause"] == 8
        and end["afcs_release_blocked"] == start["afcs_release_blocked"]
        and not end["afcs_faults"]
        and not end["detector"],
        "Warning or mode failure",
    )
    after = [s for s in rows if s["time"] >= lost["time"]]
    require(all(not s["servos"] for s in after), "Servo re-engagement")
    require(
        any(("STALL", cas.WARNING, False) in cas.lines(s) for s in rows if s["warning"]), "Missing red STALL"
    )
    pixels = air.ap_pixels(frame_at(folder, log, "onset"))
    require(
        min(pixels["red"], pixels["white"]) > 32
        and max(pixels["red"], pixels["white"]) > 220
        and pixels["green"] < 15
        and pixels["amber"] < 12,
        "Missing automatic AP label",
    )
    return dict(
        kias=onset["kias"],
        seconds=lost["time"] - onset["time"],
        pa_ft=onset["pa_ft"],
        pitch=onset["pitch"],
        bank=onset["bank"],
        alpha=onset["alpha"],
    )


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(p.REFS.values()) | set(REFS.values()))
    log["refs"] = p.REFS
    initial = log["initial"] = a.sample(api, log, "start")
    a.guard(initial, args.version)
    a.check_capture(api, args, initial)
    p.verify_faults(initial, None)
    require(
        initial["paused"]
        and a.heading_alt(initial)
        and initial["source"] == 2
        and initial["gps_id"] in ("", "KLAX")
        and initial["gps_solution"] == 3
        and abs(initial["latitude"] - 32) < 1
        and abs(initial["longitude"] + 121) < 1
        and abs(initial["pa_ft"] - 6000) < 80
        and abs(initial["bank"]) < 3
        and abs(initial["fpm"]) < 160
        and 0.55 < initial["throttle"] < 0.95
        and not any(initial[k] for k in p.PRISTINE),
        "Requires fresh, paused cruise",
    )
    log["trace"].clear()
    log["refs"] = REFS
    owned = False
    capture.command(api, b.d.PFD)
    try:
        t.pause(api, False, 10)
        try:
            start = a.sample(api, log, "baseline")
            guard(start, initial)
            require(
                not start["warning"]
                and start["servos"]
                and not start["ap_disc_cause"]
                and start["stall_angle"] > 0,
                "AP or detector failed to initialize",
            )
            owned = True
            api.set_dataref(t.THROTTLE, 0.0)
            end = time.monotonic() + 110
            last = event = None
            while time.monotonic() < end:
                s = a.sample(api, log, "deceleration")
                guard(s, initial)
                elapsed = s["time"] - start["time"]
                require(
                    elapsed < 75 and (elapsed < 0.4 or abs(s["throttle"]) < 0.01), "Idle observation stopped"
                )
                if not last or s["time"] > last + 3 or s["warning"] or not s["servos"]:
                    print(
                        *(
                            f"{k}={s[k]:.3f}"
                            for k in (
                                "time",
                                "kias",
                                "alpha",
                                "pa_ft",
                                "pitch",
                                "bank",
                                "warning",
                                "servos",
                                "ap_disc_cause",
                            )
                        ),
                        flush=True,
                    )
                    last = s["time"]
                if event is None and (s["warning"] or not s["servos"]):
                    event = s["time"]
                if event is not None and s["time"] - event >= 0.38:
                    break
                time.sleep(0.018)
            else:
                raise TimeoutError("Simulation time stalled")
        finally:
            t.pause(api, True, 10)
        log["after"] = a.sample(api, log, "frozen")
        capture.screenshot(api, args.xplane / "Output" / "screenshots", args.out, "onset", log, paused=True)
        item = log["captures"]["onset"]
        item.update(ap_pixels=air.ap_pixels(frame_at(args.out, log, "onset")), cas=cas.lines(log["after"]))
    finally:
        try:
            if owned:
                require(api.get_scalar(t.PAUSED) == 1, "Throttle restoration requires pause")
                verify_aircraft(api, args.acf)
                require(abs(api.get_scalar(t.THROTTLE)) < 0.01, "Throttle changed externally")
                api.set_dataref(t.THROTTLE, initial["throttle"])
                require(abs(api.get_scalar(t.THROTTLE) - initial["throttle"]) < 0.001, "Throttle restoration")
        finally:
            capture.command(api, b.d.PFD)
    log["restored"] = a.sample(api, log, "restored")
    require(log["restored"]["paused"] and not log["restored"]["breakers_open"], "Failed to leave paused")
    if args.verify:
        log["result"] = validate(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if (
        not t.field_trial(args.acf, 139)
        or args.version != 139
    ):
        parser.error("Requires a dedicated 1.39 trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(
        version=args.version,
        acf=args.acf,
        trace=[],
        commands=[],
        captures={},
        status="incomplete",
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    with (args.out / "stall.json").open("x", encoding="utf8") as out:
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
