"""Observe armed modes after TO in a separate 1.39 trial.

Use the established KCDW load and simulated pilot. No servos, mode
writes or bar commands. Use three separate pilot axes and verify that
global control, navigation and flight director overrides stay clear.
A GPS run uses a temporary Direct-To. Reload the trial before another
test. These flights measure guidance, not runway performance.
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_director as park
import afcs_ground as g
import backup_card as b
from backup_card import require
import controls as c
import director_flight as d
import maneuvers as m
import pft_card as pft
import takeoff as runway
import toga_card as toga
import trial as t

KEYS = {"plain": (), **{k: keys for k, keys in park.DEPARTURES.items() if k not in ("beacon", "release")}}
DIALS = {"altitude_dial_ft": 3000., "heading_dial_deg_mag_pilot": 225.}
CLEAN = ("servos", "replay", "paused", "path_override", "glideslope_status", "approach_status",
         "override_fd", "override_nav", *("override_"+k for k in a.OVERRIDES))
HEALTH = ("active", "enabled", "aircraft_match", "running", "avionics", "keypads_powered",
          "autopilot_has_power", "ground_rate", "sim_rate")
EXTRA = {**d.EXTRA, **park.DEPARTURE, "state": pft.EXTRA["state"], "bug_kias": t.REFS["bug_kias"],
         **{k: m.REFS[k] for k in ("beta", "warning", "fpm", "g")},
         **{k: a.REFS[k] for k in ("speed_status", "gps_has_dme", "gps_flag", "gps_dest",
                                   "hsi_flag", "gps_seq", *("override_"+k for k in a.OVERRIDES))},
         **{k: g.REFS[k] for k in ("override_fd", "override_nav", "keypads_powered",
                                   *("lamp_"+k for k in ("fd", "hdg", "nav", "flc")))}}
TRACE_KEYS = ("heading_mode", "vertical_mode", "heading_status", "nav_status", "gpss_status",
              "alt_status", "speed_status", "lateral", "vertical", "hnav_armed")
PROBE = ("height_ft", "kias", "bug_kias", "target", d.PITCH, d.ROLL, "altitude_hold_armed",
         "lamp_hdg", "lamp_nav", "lamp_flc", "lamp_fd", "gps_flag", "hsi_flag")


def verified(s):
    return (s["version"] == 139 and s["state"] == 4 and s["flight_director_mode"] in (0, 1)
            and all(s[k] == 1 for k in HEALTH) and all(s[k] == 0 for k in CLEAN)
            and runway.owns_pilot(s, True))


def ground(api, log):
    s = runway.read(api, log, "runup")
    require(verified(s) and s["wheels"] == 3 and s["groundspeed"] < .5
            and s["applied"] > .97 and s["throttle"] > .995 and abs(s["flaps"]-.5) < .01,
            "Unexpected ground state")
    return s


def configure(args):
    require(t.field_trial(args.acf, 139) and args.version == 139, "Use a separate 1.39 systems trial")
    args.set, args.baseline, args.pilot = None, False, "later"
    args.weight = getattr(args, "weight", 3150)
    args.cg, args.trim = ("aft" if args.weight == 3150 else "fwd"), .16
    speed = getattr(args, "climb_kias", 96)
    require(args.weight in (2600, 3150) and speed in (87, 92, 96), "Use a supported departure")
    if getattr(args, "light_entry", False):
        require(args.weight == 2600, "The shallower systems entry is for the forward 2600 lb case")
        # The normal light runway profile can reach 50 ft below the
        # 74 kt handover guard. Adjust only the simulated pilot here.
        # These runs must never be scored as runway performance.
        args.rotate_kias, args.feed, args.climb_pitch = 64.5, .45, 7.8
    refs = runway.REFS | EXTRA
    if args.acf.split("/")[-2] >= "u139f":
        refs.update(park.TO_REFS)
    if args.acf.split("/")[-2] >= "u139g":
        refs.update(park.HDG_REFS)
    return dict(mode=args.mode, version=args.version, weight_lb=args.weight, climb_kias=speed, status="incomplete",
                script_sha256=toga.sha(__file__), commands=[], trace=[], trace_refs=refs,
                sources={Path(mod.__file__).name: toga.sha(mod.__file__) for mod in
                         (m, c, runway, d, park, a, g, pft, toga, toga.e, a.wb, b, t)},
                field="KCDW", qnh_hpa=1013.25, request=runway.request(args.acf), settling=[],
                runup=[], departure=[], selections={})


def direct(api, log):
    ident = a.wb.IDENT
    before = log["entry_route"] = a.wb.nav_id(api.get_batch([ident]))
    require(before in ("", "KLAX") and api.get_scalar(a.wb.e.OVERLAY) == 0, "Unexpected initial route")
    if not before:
        a.enter_route(api, log)
    time.sleep(1.25)
    after = log["route"] = a.wb.nav_id(api.get_batch([ident]))
    s = ground(api, log)
    require(after == "KLAX" and s["gps_has_dme"] and s["source"] == 2 and s["gps_flag"] == 1
            and not s["gps_seq"] and not api.get_scalar(a.wb.e.OVERLAY), "No direct course")


@contextmanager
def selection(api, args, log):
    card = toga.e.Card(api, args, {})
    card.verify()
    require(log["acf"] == args.acf, "Flight changed")
    entry = log["entry"] = ground(api, log)
    require(not any(entry[k] for k in ("lateral", "vertical", "flight_director_mode")),
            "Director must be off")
    if args.mode in park.ROUTED:
        direct(api, log)
    elif args.mode == "nav":
        park.empty_course(api, entry)
    keys = KEYS[args.mode]
    commands = {"toga": toga.TOGA, **{f"select{i}_{k}": b.key(1, k) for i, k in enumerate(keys)}}
    for name in (*commands.values(), toga.OFF):
        require(name in api.commands, "Unavailable AFCS control "+name)
    # The native FLC selection synchronizes this dial even though
    # the observer never sets it in flight. Restore it with the FD off.
    changed, requested = {"bug_kias": entry["bug_kias"]}, False
    try:
        for k, value in DIALS.items():
            changed[k] = entry[k]
            api.set_dataref(EXTRA[k], value)
        time.sleep(.35)
        start = log["preselect"] = ground(api, log)
        require(all(abs(start[k]-val) < .1 for k, val in DIALS.items())
                and not start["flight_director_mode"], "Preselect failed")
        for label, name in commands.items():
            card.verify()
            requested = True
            a.key(api, log, name, duration=.14, wait=.7 if label == "toga" else .45)
            s = log["selections"][label] = ground(api, log)
            print(label, [s[k] for k in TRACE_KEYS], s["bug_kias"], s["target"], flush=True)
            require(s["flight_director_mode"] == 1, label+" director")
            if label == "toga":
                require(s["heading_mode"] == s["vertical_mode"] == 10 and s["target"] == 7.,
                        "Failed initial TO selection")
        yield
    finally:
        errors = log["cleanup_errors"] = []
        if requested:
            try:
                card.verify()
                a.key(api, log, toga.OFF, duration=.18, wait=.35)
            except Exception as exc:
                errors.append(repr(exc))
        for k, value in changed.items():
            try:
                card.verify()
                api.set_dataref(EXTRA[k], value)
            except Exception as exc:
                errors.append(repr(exc))
        time.sleep(.22)
        card.verify()
        refs = {k: EXTRA[k] for k in (*changed, "flight_director_mode", "lateral", "vertical", "servos")}
        final = log["exit"] = {k: api.get_scalar(r) for k, r in refs.items()}
        require(not errors and all(abs(final[k]-changed.get(k, 0.)) < .1 for k in refs),
                "Director or selectors did not reset "+str((errors, final)))


def depart(api, args, log):
    def fly(api, log, origin):
        # The parked run-up and climb are independent of FD guidance.
        for _ in range(40):
            s = runway.read(api, log, "runup")
            if s["state"] == 4:
                break
            require(s["wheels"] == 3 and s["groundspeed"] < .5, "Runup moved")
            time.sleep(.25)
        with selection(api, args, log):
            runway.fly(api, log, ground(api, log))
            d.climb(api, log, target_kias=log["climb_kias"])
    runway.controlled(api, args, log, runway.prepare, fly, lambda data: None, axis_controls=True)


def agl(s):
    return s["y_agl"]/.3048


def describe(s):
    return dict(agl=round(agl(s), 2), **{k: round(s[k], 3) for k in (*TRACE_KEYS, *PROBE)})


def observe(log):
    rows = log["trace"]+log["departure"]
    require(log["departure"] and rows[-1]["height_ft"] >= 525 and not log["restore_errors"]
            and not log["cleanup_errors"], "Incomplete flight")
    require(all(verified(s) and s["flight_director_mode"] == 1 for s in rows),
            "Director or supervisor changed in flight")
    history = []
    for s in rows:
        if not history or any(history[-1][k] != s[k] for k in TRACE_KEYS):
            history.append(describe(s))
    bracket = next(((a, b) for a, b in zip(rows, rows[1:]) if agl(a) < 400 <= agl(b)), None)
    require(bracket, "No measured AGL crossing")
    return dict(history=history, bracket=list(map(describe, bracket)), end=describe(rows[-1]),
                max_gap=max(b["time"]-a["time"] for a, b in zip(rows, rows[1:]) if 300 < agl(b) < 475))


def assess(log):
    """Screen the recorded mode transitions, with a narrow telemetry margin.

    Independent reads can straddle a simulator frame. Require the last
    unchanged and first settled samples on each side of the AGL gate.
    For a deferred FLC press also require the frame of the native request.
    """
    result = observe(log)
    mode = log["mode"]
    require(mode in ("plain", "speed", "heading", "pair", "reverse", "cancel", "nav", *park.ROUTED),
            "Unscored sequence")
    rows = log["trace"]+log["departure"]
    speed = mode in ("pair", "reverse", "speed", "gps", "swap", "instead", "unarm")
    hdg = mode in ("heading", "pair", "reverse", "instead")
    gps = mode in ("direct", "gps", "swap")
    start = log["selections"]["toga"]
    before = [s for s in rows if agl(s) < 396.]
    after = [s for s in rows if agl(s) > 408.]
    require(max(agl(s) for s in before) >= 390. and len(after) >= 10
            and result["max_gap"] <= .35 and agl(rows[-1]) >= 520., "Crossing coverage")
    require(all(s["altitude_hold_armed"] == s["alt_status"] == 1 and s["lamp_fd"] > .05
                and s["altitude_dial_ft"] == 3000. and abs(s["heading_dial_deg_mag_pilot"]-225.) < .1
                and not s["afcs_to_aborted"] for s in rows), "Selector or authority changed")
    require(all(s["heading_mode"] == s["vertical_mode"] == 10 and s["target"] == 7.
                and s["lateral"] == s["vertical"] == 2 and not s["speed_status"]
                and s["afcs_to_flc"] == int(speed) and not s["afcs_to_requests"]
                and s["afcs_to_nav"] == int(gps) and not s["afcs_to_nav_requests"]
                and not s["nav_status"] and s["lamp_nav"] < .02
                and abs(s["bug_kias"]-start["bug_kias"]) < .1
                and s["lamp_flc"] < .02 and s["lamp_hdg"] < .02
                and (agl(s) < 50 or abs(s[d.PITCH]-7.) < .3) for s in before), "Early mode change")
    for s in after:
        lateral = (s["heading_mode"] == 1 and s["heading_status"] == 2 and s["lamp_hdg"] > .05
                   if hdg else s["heading_mode"] in (2, 13) and s["lamp_nav"] > .05
                   if gps else s["heading_mode"] == 10 and s["lateral"] == 2)
        require(lateral and not s["afcs_to_flc"] and not s["afcs_to_nav"]
                and s["afcs_to_nav_requests"] == int(gps), "Unsettled lateral mode or arm")
        require(s["afcs_to_requests"] == int(speed), "Unexpected FLC command count")
        if speed:
            require(s["vertical_mode"] == 5 and s["speed_status"] == 2 and not s["vertical"]
                    and s["lamp_flc"] > .05 and abs(s["bug_kias"]-s["afcs_to_kias"]) <= 1.,
                    "FLC speed reference")
        else:
            require(s["vertical_mode"] == 10 and s["vertical"] == 2 and s["target"] == 7.
                    and not s["speed_status"] and s["lamp_flc"] < .02, "Unexpected vertical mode")
    if "afcs_to_hdg" in start:
        require(all(s["afcs_to_hdg"] == int(hdg) and not s["afcs_to_hdg_requests"] for s in before)
                and all(not s["afcs_to_hdg"] and s["afcs_to_hdg_requests"] == int(hdg) for s in after),
                "Heading selection or activation count")
        if hdg:
            height = rows[-1]["afcs_to_hdg_agl_ft"]
            require(400. <= height <= 405., "Heading activation height")
            result["hdg_request_ft"] = height
    if mode == "nav":
        require(all(s["gps_dest"] == -1 and s["source"] == 2 and not s["hsi_flag"]
                    and not s["gps_flag"] and s["afcs_to_nav_invalid"] == 1 for s in rows),
                "Empty course not confirmed")
    if mode in park.ROUTED:
        require(log["route"] == "KLAX" and all(s["source"] == 2 and s["gps_flag"] == 1
                and s["gps_has_dme"] and not s["gps_seq"] for s in rows), "GPS route changed")
    if gps:
        require(400. <= rows[-1]["afcs_to_nav_agl_ft"] <= 405. and not rows[-1]["afcs_to_nav_aborted"]
                and all(s["gps_dest"] == start["gps_dest"] and s["hsi_flag"] == 1 for s in rows),
                "Navigation course or activation height")
        result["nav_request_ft"] = rows[-1]["afcs_to_nav_agl_ft"]
    for key, changed in (("heading_mode", hdg or gps), ("vertical_mode", speed)):
        index = next((i for i, s in enumerate(rows) if s[key] != 10), None)
        if changed:
            require(index and 395. <= agl(rows[index-1]) <= 405. and 398. <= agl(rows[index]) <= 408.
                    and all(s[key] != 10 for s in rows[index:]), "Bad handoff "+key)
            result[key+"_ft"] = agl(rows[index])
        else:
            require(index is None, "Uncommanded change "+key)
    if speed:
        end = rows[-1]
        require(400. <= end["afcs_to_agl_ft"] <= 405. and
                all(abs(v["kias"]-end["afcs_to_kias"]) < 1. for v in result["bracket"]),
                "Unsubstantiated crossing reference")
        result.update(request_ft=end["afcs_to_agl_ft"], sync_kias=end["afcs_to_kias"],
                      final_kias=end["bug_kias"])
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--mode", choices=tuple(KEYS), required=True)
    p.add_argument("--light-entry", action="store_true",
                   help="Use the 2600 lb systems entry with a later, shallower rotation")
    p.add_argument("--weight", choices=(2600, 3150), type=int, default=3150)
    p.add_argument("--climb-kias", choices=(87, 92, 96), type=int, default=96,
                   help="Target for the test pilot after flap retraction, independent of the FD")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.verify and args.acf.split("/")[-2] < "u139f":
        p.error("The armed reference checks require 1.39 AF or later")
    log = configure(args)
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"departure.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                depart(api, args, log)
            result = log["summary"] = assess(log) if args.verify else observe(log)
            print(json.dumps(result["history"]), flush=True)
            log["status"] = "passed" if args.verify else "observed"
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, allow_nan=False)


if __name__ == "__main__":
    main()
