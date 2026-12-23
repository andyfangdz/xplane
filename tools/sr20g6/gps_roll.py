"""Measure native Roll Hold behavior after a coupled GPS signal loss.

Separate 1.39 trial only, offshore on the paused HDG/ALT case. The
optional --manual command is for the pre-reversion I trial only. Later
trials must enter Roll Hold without a mode command from this test.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import capture
import trial as t
from lifecycle import verify_aircraft


ROLL = a.AP+"wing_leveler"
TARGETS = {"sync": t.AP+"sync_hold_roll_deg", "set": t.AP+"set_roll_deg"}
PROTECT = ("source", "altitude_dial_ft", "heading_dial_deg_mag_pilot", "servos", "vertical_mode",
           "alt_status", "flight_director_mode", "gps_id", "approach_status", "glideslope_status")


def verify(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    refs = log["refs"] = dict(a.REFS)
    refs.update({k: t.MOD+k for k in a.GPS_VALUES})
    refs.update(TARGETS)
    refs["phase_scale"] = "sim/cockpit/radios/gps_cdi_sensitivity"
    refs["ap_side"] = t.AP+"autopilot_source"
    for k in ("gps_reversions", "gps_flash_s", "gps_revert_blocked", "sensor_compare"):
        if t.MOD+k in api.datarefs:
            refs[k] = t.MOD+k
    api.require_datarefs(refs.values())
    verify(set((*a.FIELD_FAILURES, a.AP+"NAV", a.AP+"heading", ROLL)) <= set(api.commands),
           "Missing GPS or AFCS control")
    before = log["initial"] = a.sample(api, log, "initial")
    a.guard(before, args.version)
    a.check_capture(api, args, before)
    verify(before["paused"] and a.heading_alt(before) and before["source"] == 2
           and before["gps_id"] == "KLAX" and before["gps_has_dme"] and not before["gps_seq"]
           and 70 < before["gps_nm"] < 200 and before["gps_sources"] == 3
           and before["gps_solution"] == 3 and not any(before[k] for k in (*a.FIELD_KEYS, "menu",
              "overlay", "gps1_failed", "gps2_failed", "approach_status", "glideslope_status"))
           and abs(before["latitude"]-32) < 1 and abs(before["longitude"]+121) < 1
           and abs(before["pa_ft"]-6000) < 80 and abs(before["bank"]) < 12 and abs(before["fpm"]) < 250,
           "Requires the paused, restored offshore GPS card")
    if not args.manual:
        verify("gps_reversions" in refs, "Requires reversion telemetry")

    def read(label, seconds, until=None):
        state = a.observe(api, log, label, seconds, until)
        for key in PROTECT:
            verify(state[key] == before[key], f"{label} unexpected {key} {state[key]}")
        return state

    def screen(label):
        name = a.DISPLAYS[0][1]
        api.command(name, .2)
        log["commands"].append(name)
        try:
            time.sleep(.65)
            first = read(label+"_before", .1)
            if label == "early" and not args.manual:
                # Catch the illuminated half. Use the sim clock and leave
                # some margin for the screenshot request.
                until = time.monotonic()+3
                while time.monotonic() < until:
                    s = a.sample(api, log, "waiting_flash")
                    a.guard(s, args.version)
                    remain = s["gps_flash_s"]
                    if remain > 0 and (10-remain) % 1 < .19:
                        first = s
                        break
                    if remain <= 0:
                        raise RuntimeError("No lateral GPS annunciation")
                    time.sleep(.025)
                else:
                    raise RuntimeError("Could not identify flash phase")
            capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, label, log, paused=False)
            last = read(label+"_after", .1)
            log["captures"][label].update(before=first, after=last)
        finally:
            a.key(api, log, name, wait=.35)

    def trip():
        a.inject(api, log, 0)
        a.inject(api, log, 1)

    try:
        t.pause(api, False, 8)
        # The previous card finishes as HDG captures. Let the turn
        # complete before requesting a new lateral mode.
        def steady(s):
            return a.heading_alt(s) and abs(s["bank"]) < 3 and abs(s["fpm"]) < 200
        verify(steady(read("steady", 30, steady)), "Waiting for HDG/ALT roll-out")
        a.key(api, log, a.AP+"NAV")
        verify(a.gps_captured(read("nav", 6, a.gps_captured)), "No GPS capture")
        read("coupled", 2.2)
        a.inject(api, log, 0)
        one = read("one", 2)
        verify(a.gps_captured(one), "Lost coupling with one receiver")
        verify(6 < abs(one["bank"]) <= 24, "Loss must start in a banked turn")
        a.inject(api, log, 1)
        loss = read("loss", 1.5)
        verify(loss["gps_solution"] == 0 and loss["gps_sources"] == 0, "No signal loss")
        if args.manual:
            verify(a.gps_captured(loss), "Mode changed without a command")
            a.key(api, log, ROLL)
            if args.level:
                captured = read("captured_bank", .6)
                verify(captured["heading_mode"] == 0 and captured["roll_status"] == 2 and
                       not (captured["nav_status"] or captured["gpss_status"]) and
                       6 < abs(captured["bank"]) < 24 and captured["gps_solution"] == 0,
                       "Require already engaged banked ROL on signal loss")
                verify_aircraft(api, args.acf)
                api.set_dataref(TARGETS[args.level], 0.0)
                log["target_write"] = args.level
        roll = read("roll", 1.2)
        screen("early")
        late = read("late", 9)
        screen("settled")
        log["level"] = (abs(late["bank"]) < 2 and abs(late["flight_director_roll_deg"]) < .5)
        verify(roll["roll_status"] == 2 and not roll["nav_status"] and not roll["gpss_status"],
               "Roll hold not active")
        a.restore_gps(api, log)
        recovered = read("recovered", 2.4)
        verify(recovered["gps_solution"] == 3 and recovered["roll_status"] == 2,
               "Recovery changed roll selection")
        a.key(api, log, a.AP+"heading")
        verify(a.heading_alt(read("pilot_hdg", 3, a.heading_alt)), "Cannot recover HDG/ALT")
        # Loss with HDG already selected must leave both axes alone.
        trip()
        verify(a.heading_alt(read("hdg_failure", 2)), "Unexpected roll mode in HDG")
        a.restore_gps(api, log)
        verify(a.heading_alt(read("restored", 2.5)), "No HDG/ALT after repair")
        verify(steady(read("rollout", 35, steady)), "Heading failed to settle")
        if not args.manual:
            verify(log["level"] and abs(late["sync"]) < .1, "Reversion retained bank")
            verify(late["gps_revert_blocked"] == before["gps_revert_blocked"], "Rejected reversion")
            validate_frames(args.out, log)
            count = before["gps_reversions"]
            verify(loss["gps_reversions"] == count+1 and 0 < loss["gps_flash_s"] <= 10
                   and recovered["gps_flash_s"] == 0 and log["trace"][-1]["gps_reversions"] == count+1,
                   "Expected exactly one reversion and annunciation")
    finally:
        try:
            a.restore_gps(api, log)
        finally:
            t.pause(api, True, 8)
        after = log["after"] = a.sample(api, log, "paused")
        verify(after["paused"] and not log["pending"] and
               all(after[k] == before[k] for k in (*a.FIELD_KEYS, "gps1_failed", "gps2_failed",
                   "source", "backup", "view", "overlay", "menu", "gcu", "mfd_page")),
               "Incomplete restoration")
    verify(a.heading_alt(after), "Did not restore HDG/ALT")
    log["status"] = "observations_only" if args.manual else "passed"


def validate_frames(folder, log):
    """In the lateral annunciator, require the amber flash then green ROL."""
    from sensor_labels import frame_at
    for name in ("early", "settled"):
        frame = frame_at(folder, log, name)
        def count(box, predicate):
            return sum(n for n, rgb in frame.crop(box).getcolors(5000) if predicate(*rgb))
        lateral = (472, 93, 514, 112)
        amber = count(lateral, lambda r, g, b: min(r, g) > 156 and b < 85)
        dark = count(lateral, lambda r, g, b: max(r, g, b) < 110)
        green = lambda r, g, b: g > 127 and g > r*1.6 and g > b*1.4
        rol = count(lateral, green)
        servos = count((524, 93, 560, 112), green)
        alt = count((610, 93, 664, 112), green)
        log["captures"][name]["pixels"] = dict(amber=amber, dark=dark, rol=rol, ap=servos, alt=alt)
        verify(servos > 32 and alt > 44, name+" missing native AP or ALT")
        if name == "early":
            verify(amber > 275 and dark > 50, "Missing amber GPS flash")
        else:
            verify(amber < 20 and rol > 52, "No settled green ROL")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--acf", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--manual", action="store_true")
    p.add_argument("--level", choices=tuple(TARGETS), help="Diagnostic bank reference on trial I")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139):
        p.error("Use a dedicated systems trial")
    if args.level and not args.manual:
        p.error("Reference test requires --manual")
    if args.manual and "/r139i/" not in args.acf:
        p.error("Manual comparison is restricted to 1.39I")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", trace=[], commands=[],
               pending={}, last={}, captures={}, field_receivers=True, manual=args.manual,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"roll.json").open("x", encoding="utf8") as out:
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
