"""Native AFCS observations after a dedicated paused 6,000 ft trial.py --wb-route.

Uses the GCU to enter a temporary KLAX Direct-To if needed. Reload the trial
afterward. No approach, flight-plan file, control-axis or AP override writes.
Use --gps-only --capture for the short GPS card. Start with both popups
and utility windows closed and the map showing in a dedicated 3-D cockpit session.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import capture
import trial as t
import wb_destination as wb
from release import VERSION

AP = "sim/autopilot/"
DISPLAYS = (("pfd", "sim/GPS/g1000n1_popup"), ("mfd", capture.MFD))
ENGINE = wb.e.MFD_CMD+"softkey1"
GUIDANCE = t.MOD+"guidance"
GPS_STATS = ("gps_sources", "fuel_range_nm", "fuel_economy", "fuel_endurance_hr")
HSI = "sim/cockpit2/radios/actuators/HSI_source_select_pilot"
SOURCE = ("hsi_select_nav_1", "hsi_select_nav_2", "hsi_select_gps", "hsi_select_gps2")
GPS_FAILURES = ("sim/operation/failures/rel_gps", "sim/operation/failures/rel_gps2")
MODES = ("servos", "flight_director_mode", "heading_mode", "heading_status", "nav_status",
         "gpss_status", "vertical_mode", "vvi_status", "alt_status", "source", "gps_id",
         "gps_has_dme", "gps_flag", "gps2_has_dme", "gps2_flag", "hsi_flag",
         "gps1_failed", "gps2_failed", "autopilot_disconnect", "disconnect_light")
OVERRIDES = ("autopilot", "joystick", "flightcontrol", "control_surfaces", "gps")
REFS = {k: t.REFS[k] for k in (
    "time", "paused", "pa_ft", "kias", "fpm", "bank", "pitch", "hdg", "trim", "flaps",
    "throttle", "mixture", "running", "servos", "heading_status", "vertical_mode",
    "alt_status", "speed_status", "avionics", "path_override")}
REFS.update({k: t.AP+k for k in (
    "heading_mode", "flight_director_mode", "flight_director_pitch_deg", "flight_director_roll_deg",
    "autopilot_has_power", "autopilot_disconnect", "heading_dial_deg_mag_pilot", "altitude_hold_ft",
    "altitude_dial_ft", "vvi_dial_fpm", "roll_status", "pitch_status", "nav_status", "gpss_status",
    "vvi_status", "approach_status", "glideslope_status", "hnav_armed", "altitude_hold_armed")})
REFS.update({k: t.MOD+k for k in ("enabled", "active", "aircraft_match", "version", "wb_estimated",
                                   "eis_selected", "eis_registered", "eis_full_draws")})
REFS.update({"override_"+k: "sim/operation/override/override_"+k for k in OVERRIDES})
REFS.update(source=HSI, gps1_failed=GPS_FAILURES[0], gps2_failed=GPS_FAILURES[1],
            gps_id=wb.IDENT, gps_nm=wb.DISTANCE, gps_has_dme=wb.GPS+"has_dme",
            gps2_has_dme="sim/cockpit2/radios/indicators/gps2_has_dme",
            gps2_flag="sim/cockpit/radios/gps2_fromto",
            gps_seq="sim/cockpit/radios/gps_sequencing", gps_flag="sim/cockpit/radios/gps_fromto",
            gps_dots="sim/cockpit/radios/gps_hdef_dot", gps_dest="sim/cockpit/gps/destination_index",
            hsi_dots="sim/cockpit2/radios/indicators/hsi_hdef_dots_pilot",
            hsi_flag="sim/cockpit2/radios/indicators/hsi_flag_from_to_pilot",
            disconnect_light="sim/cockpit2/annunciators/autopilot_disconnect",
            replay="sim/operation/prefs/replay_mode", gpu="sim/cockpit/electrical/gpu_on",
            view=capture.VIEW+"view_type", external=capture.VIEW+"view_is_external",
            pfd_overlay="sim/cockpit/g1000/g1000_n1_overlay", mfd_page=capture.EIS,
            backup="sim/cockpit2/EFIS/G1000_reversionary_mode",
            on_ground="sim/flightmodel/failures/onground_any", latitude=t.POS+"latitude",
            longitude=t.POS+"longitude", gcu=wb.MODE, overlay=wb.e.OVERLAY, menu=wb.e.STAGE)


def sample(api, log, phase):
    refs = log["refs"]
    raw = api.get_batch(refs.values())
    s = {key: raw[name][0] if isinstance(raw[name], list) and key not in ("gps_id", "backup") else raw[name]
         for key, name in refs.items()}
    s.update(gps_id=wb.nav_id(raw), phase=phase)
    log["trace"].append(s)
    return s


def guard(s, version):
    if (s["version"] != version or not s["aircraft_match"] or not s["enabled"] or not s["running"]
            or not s["avionics"] or not s["autopilot_has_power"] or s["on_ground"]
            or s["replay"] or s["gpu"] or s["path_override"] or any(s["override_"+k] for k in OVERRIDES)):
        raise RuntimeError("Unexpected aircraft, power or control ownership")
    if not (5550 < s["pa_ft"] < 6450 and 105 < s["kias"] < 157 and abs(s["bank"]) < 28
            and abs(s["pitch"]) < 12 and abs(s["fpm"]) < 1400 and abs(s["flaps"]) < .01):
        raise RuntimeError("Outside offshore cruise observation envelope")


def observe(api, log, phase, seconds, until=None):
    # One Web API batch may span several frames. Require consecutive
    # observations for an early exit from a capture or recovery check.
    deadline = time.monotonic() + 8 + 3*seconds
    start = None
    count = 0
    while time.monotonic() < deadline:
        s = sample(api, log, phase)
        guard(s, log["version"])
        if s["paused"] or not s["active"]:
            raise RuntimeError("Pause or plugin suspension during observation")
        if start is None:
            start = s["time"]
        count = count+1 if until and until(s) else 0
        if count >= 2 or s["time"]-start >= seconds:
            state = {k: s[k] for k in (*MODES, *GPS_STATS) if k in s}
            log["last"][phase] = state
            print(phase, "servo/lat/vert/CDI", s["servos"], s["heading_mode"],
                  s["vertical_mode"], s["source"], "NAV/GPSS", s["nav_status"],
                  s["gpss_status"], s["gps_id"], flush=True)
            return s
        time.sleep(.10)
    raise TimeoutError(f"Simulator did not advance during {phase}")


def key(api, log, name, duration=.14, wait=.22):
    api.command(name, duration)
    log["commands"].append(name)
    time.sleep(wait)


def enter_route(api, log):
    # Same MFD and keypad sequence as wb_destination.py, without a popup.
    if api.get_scalar(wb.MODE) != 0:
        key(api, log, wb.GCU+"fms", wait=.38)
    if api.get_scalar(wb.MODE) != 0:
        raise RuntimeError("GCU FMS mode unavailable")
    key(api, log, wb.e.MFD_CMD+"direct", wait=.38)
    if api.get_scalar(wb.MODE) != 0:
        key(api, log, wb.GCU+"fms", wait=.38)
    for char in "KLAX":
        if api.get_scalar(wb.e.OVERLAY) != 2:
            raise RuntimeError("Lost Direct-To dialog")
        key(api, log, wb.GCU+char, .06, .12)
    for _ in range(3):
        if api.get_scalar(wb.e.OVERLAY) != 2:
            break
        key(api, log, wb.e.MFD_CMD+"ent", wait=.38)


def heading_alt(s):
    return t.mode_ok(s, False) and s["heading_mode"] == 1


def gps_captured(s):
    return (s["source"] == 2 and s["servos"] and s["gps_id"] == "KLAX"
            and s["gps_has_dme"] and s["heading_mode"] in (2, 13)
            and 2 in (s["nav_status"], s["gpss_status"]))


def recover(api, log, phase):
    # Avoid toggling a mode already captured. Do not reset the heading bug.
    if api.get_scalar(t.REFS["heading_status"]) != 2:
        key(api, log, AP+"heading")
    if api.get_scalar(t.REFS["alt_status"]) != 2:
        key(api, log, AP+"altitude_hold")
    if not api.get_scalar(t.REFS["servos"]):
        key(api, log, AP+"servos_on")
    s = observe(api, log, phase, 4, heading_alt)
    if not heading_alt(s):
        raise RuntimeError(f"HDG/ALT not confirmed at {phase}")


def restore_gps(api, log):
    # Restore in reverse order so one working receiver can become available
    # before the other is repaired. Always attempt every pending restoration.
    for ref in reversed(GPS_FAILURES):
        if ref not in log.get("pending", {}):
            continue
        try:
            original = log["pending"][ref]
            api.set_dataref(ref, original)
            time.sleep(.15)
            if api.get_scalar(ref) != original:
                raise RuntimeError("GPS failure readback mismatch")
            del log["pending"][ref]
        except Exception as exc:
            log.setdefault("repair_errors", []).append(f"{ref}: {exc}")
    if log.get("pending"):
        raise RuntimeError("GPS failure restoration incomplete")


def check_capture(api, args, first):
    if (first["view"] != 1026 or first["external"] or first["pfd_overlay"]
            or first["mfd_page"] or any(first["backup"]) or not first["eis_registered"]
            or not first["eis_selected"]):
        raise RuntimeError("Capture requires the 3-D cockpit, normal PFD and MFD map")
    for name in (capture.SHOT, ENGINE, GUIDANCE, *(command for _, command in DISPLAYS)):
        if name not in api.commands:
            raise RuntimeError(f"Missing capture command {name}")
    if not (args.xplane/"Output"/"screenshots").is_dir():
        raise RuntimeError("Missing X-Plane screenshot directory")


def capture_pair(api, args, log, phase, expected):
    # G1000 popups are toggles without a visibility dataref. Pair each
    # acknowledged open exactly once, even on cancellation or PNG timeout.
    def checked():
        s = sample(api, log, phase)
        guard(s, log["version"])
        if (s["paused"] or not s["active"] or s["view"] != 1026 or s["external"]
                or s["gps1_failed"] != expected or s["gps2_failed"] != expected):
            raise RuntimeError(f"Unexpected flight, view or failure state at {phase}")
        return {k: s[k] for k in (*MODES, *GPS_STATS, "time", "gps_nm", "hsi_dots", "gps_dots",
                                   "pfd_overlay", "mfd_page", "overlay", "backup", "eis_full_draws")
                if k in s}

    def shot(side, toggle):
        initial = checked()
        label = phase + "_" + side
        api.command(toggle, .2)
        log["commands"].append(toggle)
        try:
            time.sleep(.65)
            before = checked()
            capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, label, log, paused=False)
            after = checked()
            log["captures"][label].update(before=before, after=after)
            if side == "engine":
                log["captures"][label]["custom_draws_advanced"] = (
                    after["eis_full_draws"] > initial["eis_full_draws"])
        finally:
            key(api, log, toggle, .2, .35)

    for side, toggle in DISPLAYS:
        shot(side, toggle)
    if expected == 6:
        shot("guidance", GUIDANCE)
        state = checked()
        if state["overlay"] or state["mfd_page"]:
            raise RuntimeError("MFD map unavailable for engine capture")
        try:
            key(api, log, ENGINE, wait=.6)
            if checked()["mfd_page"] != 3:
                raise RuntimeError("MFD did not enter ENGINE")
            shot("engine", capture.MFD)
        finally:
            if api.get_scalar(capture.EIS) == 3:
                key(api, log, ENGINE, wait=.55)
            if api.get_scalar(capture.EIS) != 0:
                raise RuntimeError("MFD map restoration failed")


def faults(api, log, args):
    # Only simulator failure selectors are writable. Do not synthesize
    # a GPS flag, alter CDI deviation, or clear either receiver's route.
    if api.get_scalar(HSI) != 2:
        key(api, log, AP+"hsi_select_gps")
    s = observe(api, log, "before_failure", .55)
    if s["source"] != 2 or s["gps_id"] != "KLAX" or not s["gps_has_dme"]:
        raise RuntimeError("GPS not available before failure test")
    key(api, log, AP+"NAV", wait=.06)
    observe(api, log, "failure_nav", 5, gps_captured)
    log["pending"] = {}
    try:
        for ref, phase in zip(GPS_FAILURES, ("gps1_failure", "dual_gps_failure")):
            if api.get_scalar(ref) != 0:
                raise RuntimeError("Pre-existing GPS failure")
            log["pending"][ref] = 0
            api.set_dataref(ref, 6)
            seconds = 8 if args.capture and phase == "dual_gps_failure" else 2.5
            reading = observe(api, log, phase, seconds)
            if reading["gps1_failed"] != 6 or (phase == "dual_gps_failure" and reading["gps2_failed"] != 6):
                raise RuntimeError("GPS failure did not latch")
        if args.capture:
            capture_pair(api, args, log, "dual_gps_failure", 6)
    finally:
        restore_gps(api, log)
    observe(api, log, "after_repair", 5 if args.capture else 1.5)
    if args.capture:
        capture_pair(api, args, log, "after_repair", 0)
    if api.get_scalar(HSI) != log["initial"]["source"]:
        key(api, log, AP+SOURCE[log["initial"]["source"]])
    recover(api, log, "post_failure_recovery")


def summarize(log):
    def seen(phase, test):
        return any(test(s) for s in log["trace"] if s["phase"] == phase)

    result = dict(vs=seen("vertical_speed", lambda s: s["servos"] and s["vertical_mode"] == 4
                       and s["vvi_status"] == 2),
                altitude=seen("altitude", heading_alt),
                nav_armed=seen("gps_nav", lambda s: 1 in (s["nav_status"], s["gpss_status"])),
                gps_capture=seen("gps_nav", gps_captured),
                nav1_selected=seen("select_nav1", lambda s: s["source"] == 0),
                disconnect=seen("disconnect", lambda s: not s["servos"]),
                disconnect_annunciation=seen("disconnect", lambda s: s["autopilot_disconnect"]
                                              or s["disconnect_light"]),
                recovered=seen("settled", heading_alt))
    if log.get("gps_failure"):
        result.update(failure_nav_capture=seen("failure_nav", gps_captured),
                      both_faults_read=seen("dual_gps_failure", lambda s: s["gps1_failed"] == s["gps2_failed"] == 6),
                      gps_dme_lost=seen("dual_gps_failure", lambda s: not s["gps_has_dme"]),
                      gps_flag_invalid=seen("dual_gps_failure", lambda s: s["gps_flag"] == 0),
                      gps_id_lost=seen("dual_gps_failure", lambda s: not s["gps_id"]),
                      failure_recovery=seen("post_failure_recovery", heading_alt))
        # Failure selectors establish the test condition, not the actual
        # indication. Preserve baseline, fault and repair values separately.
        result["receiver_readback"] = {
            phase: {key: log["last"][phase][key] for key in
                    ("gps_id", "gps_has_dme", "gps_flag", "gps2_has_dme", "gps2_flag",
                     "source", "hsi_flag", "servos", "nav_status", "gpss_status", *GPS_STATS)
                    if key in log["last"][phase]}
            for phase in ("before_failure", "gps1_failure", "dual_gps_failure", "after_repair")
            if phase in log["last"]}
    if log.get("gps_only"):
        for skipped in ("vs", "altitude", "nav_armed", "gps_capture", "nav1_selected",
                        "disconnect", "disconnect_annunciation"):
            result.pop(skipped)
    return result


def run(api, args, log):
    api.refresh_catalogs()
    wb.e.verify_aircraft(api)
    log["refs"] = dict(REFS)
    if args.version >= 118:
        log["refs"].update({k: t.MOD+k for k in GPS_STATS})
    api.require_datarefs(log["refs"].values())
    first = log["initial"] = sample(api, log, "initial")
    guard(first, args.version)
    if (not first["paused"] or not heading_alt(first) or abs(first["pa_ft"]-6000) > 80
            or abs(first["bank"]) > 3 or abs(first["fpm"]) > 250 or first["source"] not in range(4)
            or first["gps_id"] not in ("", "KLAX") or first["gps_seq"] or first["overlay"]
            or first["menu"] or first["gps1_failed"] or first["gps2_failed"]
            or first["gcu"] not in (0, 2) or abs(first["latitude"]-32) > 1
            or abs(first["longitude"]+121) > 1 or first["approach_status"] or first["glideslope_status"]):
        raise RuntimeError("Requires paused 6k --wb-route HDG/ALT cruise, clear MFD and no unrelated route")
    if args.capture:
        check_capture(api, args, first)
    try:
        t.pause(api, False, 8)
        observe(api, log, "baseline", .6)
        if not first["gps_id"]:
            enter_route(api, log)
        route = observe(api, log, "direct", 4, lambda s: s["gps_id"] == "KLAX" and s["gps_has_dme"]
                        and not s["overlay"] and 50 < s["gps_nm"] < 220)
        if (route["gps_id"] != "KLAX" or not route["gps_has_dme"] or route["overlay"]
                or not 50 < route["gps_nm"] < 220 or not heading_alt(route)):
            raise RuntimeError("Direct-To not confirmed at stable HDG/ALT")
        if not args.gps_only:
            key(api, log, AP+"vertical_speed")
            observe(api, log, "vertical_speed", 1.6)
            recover(api, log, "altitude")
            if api.get_scalar(HSI) != 2:
                key(api, log, AP+"hsi_select_gps")
            if api.get_scalar(HSI) != 2:
                raise RuntimeError("GPS source not selected")
            key(api, log, AP+"NAV", wait=.06)
            observe(api, log, "gps_nav", 6, gps_captured)
            # Changing the pilot's CDI source is a source-reversion exercise.
            # It does not simulate satellite loss, an approach or a GPS failure.
            key(api, log, AP+"hsi_select_nav_1")
            observe(api, log, "select_nav1", 1.8)
            recover(api, log, "heading")
            if api.get_scalar(HSI) != first["source"]:
                key(api, log, AP+SOURCE[first["source"]])
            recover(api, log, "before_disconnect")
            key(api, log, AP+"servos_off_any", wait=.04)
            observe(api, log, "disconnect", .85)
            recover(api, log, "reengage")
        if args.gps_failure:
            faults(api, log, args)
        final = observe(api, log, "settled", 2.)
        if not heading_alt(final):
            raise RuntimeError("Recovered modes did not hold")
    finally:
        errors = log["cleanup_errors"] = []
        def attempt(action):
            try:
                action()
            except Exception as exc:
                errors.append(repr(exc))

        attempt(lambda: restore_gps(api, log))
        # Pause even after an unexpected command or telemetry error.
        attempt(lambda: t.pause(api, True, 8))
        if api.get_scalar(wb.e.OVERLAY) == 2:
            attempt(lambda: key(api, log, wb.e.CLEAR))
        if api.get_scalar(wb.MODE) != first["gcu"]:
            attempt(lambda: key(api, log, wb.GCU+("com" if first["gcu"] == 2 else "fms")))
        if api.get_scalar(HSI) != first["source"]:
            attempt(lambda: key(api, log, AP+SOURCE[first["source"]]))
        after = log["after"] = sample(api, log, "paused")
        if not after["paused"] or any(after[k] != first[k] for k in (
                "gcu", "source", "overlay", "menu", "gps1_failed", "gps2_failed")):
            errors.append("Pause, GCU, HSI source or MFD restoration mismatch")
        if args.capture:
            if any(after[k] != first[k] for k in ("view", "external", "mfd_page", "backup")):
                errors.append("Cockpit view or MFD page restoration mismatch")
            for toggle in (*[name for _, name in DISPLAYS], GUIDANCE):
                if log["commands"].count(toggle) % 2:
                    errors.append(f"Unpaired popup command {toggle}")
        if errors:
            raise RuntimeError(f"Cleanup failed: {errors}")
    if not heading_alt(after):
        raise RuntimeError("Did not finish paused in HDG/ALT")
    log["status"] = "observations_only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--gps-failure", action="store_true",
                        help="After normal checks, briefly fail GPS1 then GPS2 and restore both")
    parser.add_argument("--gps-only", action="store_true",
                        help="Run the GPS failure check without the earlier AFCS exercises")
    parser.add_argument("--capture", action="store_true",
                        help="Capture both displays on GPS loss and repair, plus failed guidance and ENGINE")
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.gps_failure = args.gps_failure or args.gps_only
    if args.capture and not args.gps_failure:
        parser.error("--capture needs --gps-failure or --gps-only")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(status="incomplete", version=args.version, gps_failure=args.gps_failure,
               gps_only=args.gps_only, capture=args.capture, captures={},
               trace=[], commands=[], last={},
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"afcs.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=20) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            log["observations"] = summarize(log)
            json.dump(log, stream, indent=2)
            print(log["status"], log["observations"], args.out)


if __name__ == "__main__":
    main()
