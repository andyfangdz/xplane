"""Native AFCS observations after a dedicated paused 6,000 ft trial.py --wb-route.

Uses the GCU to enter a temporary KLAX Direct-To if needed. Reload the trial
afterward. No approach, flight-plan file, control-axis or AP override writes.
Use --gps-only --capture for the short GPS card. Add --receiver-pairs
to capture each receiver alone and in combination on a separate trial.
Add --field-receivers to use the SR20 practice commands in place of native
receiver failures. Start with both popups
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
YOKE_DISCONNECT = AP+"ap_disc_trim_interrupt"
DISPLAYS = (("pfd", "sim/GPS/g1000n1_popup"), ("mfd", capture.MFD))
ENGINE = wb.e.MFD_CMD+"softkey1"
GUIDANCE = t.MOD+"guidance"
GPS_STATS = ("gps_sources", "fuel_range_nm", "fuel_economy", "fuel_endurance_hr")
HSI = "sim/cockpit2/radios/actuators/HSI_source_select_pilot"
SOURCE = ("hsi_select_nav_1", "hsi_select_nav_2", "hsi_select_gps", "hsi_select_gps2")
FIELD_KEYS = ("fault_gps1", "fault_gps2")
FIELD_FAILURES = tuple(t.MOD+k for k in FIELD_KEYS)
FIELD_READS = (*FIELD_KEYS, "gps_solution", "cas_message_active")
GPS_VALUES = (*GPS_STATS, *FIELD_READS, "gps_integrity_s")
REVERSION = ("gps_reversions", "gps_revert_blocked", "gps_flash_s")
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
    s = {key: raw[name][0] if isinstance(raw[name], list) and key not in (
             "gps_id", "backup", "native_bus_volts", "native_bus_load") else raw[name]
         for key, name in refs.items()}
    s.update(gps_id=wb.nav_id(raw), phase=phase)
    log["trace"].append(s)
    return s


def guard_equipment(s, version, *, interrupted_feed=None):
    # Only a deliberately opened breaker with a matching native failure can
    # explain an expected power loss. Never substitute a value into the sample.
    known_loss = (interrupted_feed in ("ap_servos", "keypads")
                  and s.get("cb_"+interrupted_feed+"_open") == 1
                  and s.get("failure_"+interrupted_feed) == 6)
    if (s["version"] != version or not s["aircraft_match"] or not s["enabled"] or not s["running"]
            or not s["avionics"] or (not s["autopilot_has_power"] and not known_loss) or s["on_ground"]
            or s["replay"] or s["gpu"] or s["path_override"] or any(s["override_"+k] for k in OVERRIDES)):
        raise RuntimeError("Unexpected aircraft, power or control ownership")


def guard(s, version, *, interrupted_feed=None):
    guard_equipment(s, version, interrupted_feed=interrupted_feed)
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
            state = {k: s[k] for k in (*MODES, *GPS_VALUES, *REVERSION, "roll_status", "roll_reference") if k in s}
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


def blank_course(s):
    # X-Plane can report GPS distance available with no destination.
    return (s["source"] == 2 and s["gps_dest"] == -1 and not s["gps_id"]
            and s["gps_solution"] in (1, 2, 3)
            and not any(s[k] for k in ("gps_flag", "hsi_flag", "gps_seq", "nav_status",
                                       "gpss_status", "hnav_armed", "approach_status",
                                       "glideslope_status", "gps1_failed", "gps2_failed")))


def check_empty(before, rows):
    if not rows or not heading_alt(before) or not blank_course(before):
        raise ValueError("No empty GPS entry")
    if any(not blank_course(r) or not heading_alt(r) or r["flight_director_mode"] != 2
           or abs(r["heading_dial_deg_mag_pilot"]-before["heading_dial_deg_mag_pilot"]) > .01
           or abs(r["altitude_dial_ft"]-before["altitude_dial_ft"]) > 1
           or r.get("empty_nav") != before.get("empty_nav", -2)+1 for r in rows):
        raise ValueError("NAV with a confirmed empty GPS must preserve the coupled HDG/ALT selection")


def empty_probe(api, log, args, before):
    if not blank_course(before) or not heading_alt(before):
        raise RuntimeError("Run the empty course check before entering any route")
    if getattr(args, "require_heading", False) and "empty_nav" not in before:
        raise RuntimeError("Missing NAV command monitor")
    begin = len(log["trace"])
    key(api, log, "sim/GPS/g1000n1_nav", wait=.04)
    observe(api, log, "empty_nav", 1.25)
    capture_pair(api, args, log, "empty_nav", (0, 0))
    rows = log["trace"][begin:]
    outcome = log["empty_nav"] = dict(samples=len(rows), held=all(heading_alt(r) for r in rows),
                                      changes=sorted({r["heading_mode"] for r in rows}))
    if "empty_nav" in before:
        outcome["count"] = rows[-1]["empty_nav"]-before["empty_nav"]
    # A diagnostic run can observe a native roll reversion. Capture the
    # evidence and put HDG/ALT back before entering the positive control.
    if (any(not blank_course(r) or not r["servos"] or r["alt_status"] != 2 for r in rows)
            or not set(outcome["changes"]) <= {0, 1}):
        raise RuntimeError("Unexpected mode, source or leg during empty NAV test")
    if not heading_alt(rows[-1]):
        recover(api, log, "empty_recovery")
    if getattr(args, "require_heading", False):
        check_empty(before, rows)


def inject(api, log, channel):
    ref = (FIELD_FAILURES if log["field_receivers"] else GPS_FAILURES)[channel]
    if api.get_scalar(ref) != 0:
        raise RuntimeError(f"Pre-existing GPS{channel+1} failure")
    log["pending"][ref] = 0
    if log["field_receivers"]:
        if any(api.get_scalar(r) for r in GPS_FAILURES):
            del log["pending"][ref]
            raise RuntimeError("Native failure before practice command")
        key(api, log, ref, wait=.4)
        if api.get_scalar(ref) != 1:
            raise RuntimeError("Receiver practice command did not latch")
    else:
        api.set_dataref(ref, 6)


def receiver_state_matches(s, expected, field):
    """Logical receiver failure selectors are separate from the aggregate flag."""
    raw = (s["gps1_failed"], s["gps2_failed"])
    if not field:
        return raw == expected
    return (tuple(s[k]*6 for k in FIELD_KEYS) == expected
            and raw == (6 if all(expected) else 0, 0))


def restore_gps(api, log):
    # Restore in reverse order so one working receiver can become available
    # before the other is repaired. Always attempt every pending restoration.
    for ref in reversed(FIELD_FAILURES + GPS_FAILURES):
        if ref not in log.get("pending", {}):
            continue
        try:
            original = log["pending"][ref]
            current = api.get_scalar(ref)
            if ref in FIELD_FAILURES:
                if current == 1:
                    key(api, log, ref, wait=.45)
            elif current == 6:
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
                or not receiver_state_matches(s, expected, log.get("field_receivers", False))):
            raise RuntimeError(f"Unexpected flight, view or failure state at {phase}")
        return {k: s[k] for k in (*MODES, *GPS_VALUES, *PROBE_REFS, *REVERSION, "roll_status",
                                   "roll_reference", "time", "gps_nm", "hsi_dots", "gps_dots",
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
        if phase != "integrity" or side == "pfd":
            shot(side, toggle)
    if expected == (6, 6):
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


PROBE_REFS = {
    **{f"gia{i}": f"sim/operation/failures/rel_g_gia{i}" for i in (1, 2)},
    **{f"cb{i}": t.MOD+f"cb_gia{i}_open" for i in (1, 2)},
    "message": t.MOD+"cas_message_active",
    "destination_gal": t.MOD+"eis_dest_gal",
    "gps2_nm": "sim/cockpit2/radios/indicators/gps2_dme_distance_nm",
}


def probe(api, log, args):
    """Compare selection, receiver interruption and upstream circuit loss in HDG/ALT."""
    def pair(label, gps=(0, 0), circuit=0):
        state = observe(api, log, label, 3)
        if (not heading_alt(state)
                or any(state[f"gia{i}"] != (6 if i == circuit else 0)
                       or state[f"cb{i}"] != int(i == circuit) for i in (1, 2))):
            raise RuntimeError(label+" lost HDG/ALT or unexpected circuit state")
        capture_pair(api, args, log, label, gps)
        if not heading_alt(log["trace"][-1]):
            raise RuntimeError(label+" lost HDG/ALT")

    s = sample(api, log, "probe_start")
    if any(s[k] for k in ("gps1_failed", "gps2_failed", "gia1", "gia2", "cb1", "cb2")):
        raise RuntimeError("Requires two healthy circuits")
    if not heading_alt(s):
        raise RuntimeError("Probe requires HDG/ALT")
    base = s["source"]

    def select(index):
        if api.get_scalar(HSI) != index:
            key(api, log, AP+SOURCE[index])

    try:
        select(2)
        pair("normal")
        select(3)
        pair("select_gps2")
        select(2)
        if api.get_scalar(HSI) != 2:
            raise RuntimeError("Cannot return to GPS1")
        log["pending"] = {}
        try:
            ref = GPS_FAILURES[0]
            if api.get_scalar(ref) != 0:
                raise RuntimeError("Pre-existing GPS1 failure")
            log["pending"][ref] = 0
            api.set_dataref(ref, 6)
            pair("failed_gps1", (6, 0))
            select(3)
            pair("failed_select_gps2", (6, 0))
        finally:
            restore_gps(api, log)
        select(2)
        pair("gps_restored")
        for i in (2, 1):
            sw, flag = PROBE_REFS[f"cb{i}"], PROBE_REFS[f"gia{i}"]
            cmd = t.MOD+f"cb_gia{i}"
            if api.get_scalar(sw) or api.get_scalar(flag):
                raise RuntimeError("GIA already unavailable")
            try:
                key(api, log, cmd, wait=1)
                pair(f"gia{i}_out", circuit=i)
            finally:
                if api.get_scalar(sw) == 1:
                    key(api, log, cmd, wait=1)
                if api.get_scalar(sw) or api.get_scalar(flag):
                    raise RuntimeError(f"GIA{i} restoration failed")
            pair(f"gia{i}_restored")
    finally:
        select(base)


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
    pairs = getattr(args, "receiver_pairs", False)
    try:
        if pairs:
            capture_pair(api, args, log, "both_working", (0, 0))
            # Try GPS2 first so we can observe GPS1 alone with no history
            # of a dual outage. Start the normal GPS1 test with both healthy.
            inject(api, log, 1)
            observe(api, log, "gps2_failure", 3)
            capture_pair(api, args, log, "gps2_failure", (0, 6))
            restore_gps(api, log)
            back = observe(api, log, "second_restored", 2.5)
            if back["gps1_failed"] or back["gps2_failed"] or back["gps_sources"] != 3:
                raise RuntimeError("GPS2 did not recover")
        for index, phase in enumerate(("gps1_failure", "dual_gps_failure")):
            inject(api, log, index)
            seconds = 8 if args.capture and phase == "dual_gps_failure" else 2.5
            reading = observe(api, log, phase, seconds)
            if not receiver_state_matches(reading, (6, 6*index), log["field_receivers"]):
                raise RuntimeError("GPS failure did not latch")
            if pairs and phase == "gps1_failure":
                capture_pair(api, args, log, phase, (6, 0))
        if args.capture:
            capture_pair(api, args, log, "dual_gps_failure", (6, 6))
    finally:
        restore_gps(api, log)
    if args.capture and "gps_integrity_s" in log["refs"]:
        capture_pair(api, args, log, "integrity", (0, 0))
    observe(api, log, "after_repair", 5 if args.capture else 1.5)
    if args.capture:
        capture_pair(api, args, log, "after_repair", (0, 0))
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
    if log.get("version", 0) >= 138 and not log.get("gps_only"):
        rows = [s for s in log["trace"] if s["phase"] == "yoke_disconnect"]
        result.update(yoke_switch=any(s["disc_held"] and not s["servos"] for s in rows),
                      yoke_remains_off=bool(rows and not rows[-1]["disc_held"] and not rows[-1]["servos"]),
                      yoke_recovered=seen("after_yoke", heading_alt))
    if log.get("gps_failure"):
        result.update(failure_nav_capture=seen("failure_nav", gps_captured),
                      both_faults_read=seen("dual_gps_failure", lambda s:
                                            receiver_state_matches(s, (6, 6), log.get("field_receivers", False))),
                      gps_dme_lost=seen("dual_gps_failure", lambda s: not s["gps_has_dme"]),
                      gps_flag_invalid=seen("dual_gps_failure", lambda s: s["gps_flag"] == 0),
                      gps_id_lost=seen("dual_gps_failure", lambda s: not s["gps_id"]),
                      failure_recovery=seen("post_failure_recovery", heading_alt))
        # Failure selectors establish the test condition, not the actual
        # indication. Preserve baseline, fault and repair values separately.
        result["receiver_readback"] = {
            phase: {key: log["last"][phase][key] for key in
                    ("gps_id", "gps_has_dme", "gps_flag", "gps2_has_dme", "gps2_flag",
                     "source", "hsi_flag", "servos", "nav_status", "gpss_status", *GPS_VALUES)
                    if key in log["last"][phase]}
            for phase in ("before_failure", "gps2_failure", "gps1_failure", "dual_gps_failure", "after_repair")
            if phase in log["last"]}
    if log.get("gps_only"):
        for skipped in ("vs", "altitude", "nav_armed", "gps_capture", "nav1_selected",
                        "disconnect", "disconnect_annunciation"):
            result.pop(skipped)
    return result


def run(api, args, log):
    api.refresh_catalogs()
    wb.e.verify_aircraft(api, log.setdefault("acf", getattr(args, "acf", t.PATH)))
    log["refs"] = dict(REFS)
    if args.version >= 118:
        log["refs"].update({k: t.MOD+k for k in GPS_STATS})
    if getattr(args, "probe_empty", False):
        if "sim/GPS/g1000n1_nav" not in api.commands:
            raise RuntimeError("Missing GPS NAV key")
        if t.MOD+"afcs_empty_nav" in api.datarefs:
            log["refs"]["empty_nav"] = t.MOD+"afcs_empty_nav"
    if t.MOD+"gps_reversions" in api.datarefs:
        log["refs"].update({k: t.MOD+k for k in REVERSION})
        log["refs"]["roll_reference"] = t.AP+"sync_hold_roll_deg"
    if t.MOD+"gps_integrity_s" in api.datarefs:
        log["refs"]["gps_integrity_s"] = t.MOD+"gps_integrity_s"
    log["field_receivers"] = getattr(args, "field_receivers", False)
    if log["field_receivers"] or t.MOD+"gps_solution" in api.datarefs:
        log["refs"].update({k: t.MOD+k for k in FIELD_READS})
    if log["field_receivers"] and set(FIELD_FAILURES).difference(api.commands):
        raise RuntimeError("Receiver practice commands unavailable")
    if args.version >= 138 and not args.gps_only:
        log["refs"]["disc_held"] = t.MOD+"disconnect_held"
    if getattr(args, "probe_paths", False):
        log["refs"].update(PROBE_REFS)
        needed = [t.MOD+"cb_gia1", t.MOD+"cb_gia2", AP+SOURCE[2], AP+SOURCE[3]]
        if set(needed).difference(api.commands):
            raise RuntimeError("Native receiver selection or GIA breaker unavailable")
    api.require_datarefs(log["refs"].values())
    first = log["initial"] = sample(api, log, "initial")
    guard(first, args.version)
    if any(first.get(k) for k in FIELD_KEYS):
        raise RuntimeError("Pre-existing receiver practice fault")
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
        baseline = observe(api, log, "baseline", .6)
        if getattr(args, "probe_empty", False):
            empty_probe(api, log, args, baseline)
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
            if args.version >= 138:
                # The yoke button is a different command from servos_off_any.
                # Keep the actual HSI, pitch and roll modes in the trace.
                key(api, log, YOKE_DISCONNECT, duration=.48, wait=.025)
                last = observe(api, log, "yoke_disconnect", 1.20)
                if last["disc_held"]:
                    raise RuntimeError("AP DISC still held")
                recover(api, log, "after_yoke")
        if getattr(args, "probe_paths", False):
            probe(api, log, args)
        elif args.gps_failure:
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
        if any(after.get(k) != first.get(k) for k in FIELD_KEYS):
            errors.append("Receiver practice fault restoration mismatch")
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
    parser.add_argument("--acf", default=t.PATH, help="Expected relative aircraft path")
    parser.add_argument("--gps-failure", action="store_true",
                        help="After normal checks, briefly fail GPS1 then GPS2 and restore both")
    parser.add_argument("--gps-only", action="store_true",
                        help="Run the GPS failure check without the earlier AFCS exercises")
    parser.add_argument("--probe-empty", action="store_true",
                        help="Press NAV on an empty GPS before the normal GPS capture exercise")
    parser.add_argument("--require-heading", action="store_true",
                        help="Require an empty NAV key to leave coupled HDG/ALT undisturbed")
    parser.add_argument("--probe-paths", action="store_true",
                        help="Observe native GPS2 selection and single GIA circuit losses in HDG/ALT")
    parser.add_argument("--receiver-pairs", action="store_true",
                        help="Also capture normal navigation and each receiver alone on a systems trial")
    parser.add_argument("--field-receivers", action="store_true",
                        help="Use the two SR20 trial practice commands with --receiver-pairs")
    parser.add_argument("--capture", action="store_true",
                        help="Capture both displays on GPS loss and repair, plus failed guidance and ENGINE")
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.require_heading and not args.probe_empty:
        parser.error("--require-heading needs --probe-empty")
    if args.probe_empty and (not args.capture or not args.gps_only or args.probe_paths or args.version < 139
                             or not t.field_trial(args.acf, args.version)):
        parser.error("Use --probe-empty with --gps-only --capture on a fresh systems trial")
    if args.probe_paths:
        if (args.gps_failure or args.receiver_pairs or args.version < 139 or not t.field_trial(args.acf, args.version)):
            parser.error("Use --probe-paths alone with a dedicated systems trial")
        args.gps_only = args.capture = True
    else:
        args.gps_failure = args.gps_failure or args.gps_only
    if args.field_receivers and not (args.receiver_pairs and args.gps_only):
        parser.error("--field-receivers requires --gps-only --capture --receiver-pairs")
    if args.receiver_pairs and not (args.capture and args.version >= 139
                                    and args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
                                    and ".." not in args.acf):
        parser.error("--receiver-pairs needs --capture and a separate systems trial")
    if args.capture and not (args.gps_failure or args.probe_paths):
        parser.error("--capture needs --gps-failure or --gps-only")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(status="incomplete", version=args.version, gps_failure=args.gps_failure,
               gps_only=args.gps_only, receiver_pairs=args.receiver_pairs, probe_paths=args.probe_paths,
               capture=args.capture, captures={},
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
