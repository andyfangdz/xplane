"""Check the installed blue LVL button offshore on a fresh HDG/ALT entry.

After systems_entry.py in a hidden, joystick-disabled test only. Set
the simulated altitude and heading bugs, then operate the G1000 buttons
and the stock return-to-level control. Never write a servo or axis.
Leave the sim paused with the director off and the bugs restored.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_goaround as ga
import afcs_power as power
import afcs_usp as slow
import air_sensors as air
from backup_card import require
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import toga_card as toga
import trial as t

LEVEL = "sim/autopilot/return_to_level"
HEADING = slow.b.key(1, "hdg")
TURN = {k: slow.b.key(1, "hdg_"+direction) for k, direction in (("left", "down"), ("right", "up"))}
HDG = "heading_dial_deg_mag_pilot"
DIALS = ("altitude_dial_ft", HDG, "vvi_dial_fpm")
LEVEL_REFS = {k: t.MOD+"afcs_level"+suffix for k, suffix in
              (("level", ""), ("entries", "_entries"), ("blocked", "_blocked"))}
CHANGE = {"heading": HEADING, "alt": slow.ALT, "flc": slow.b.key(1, "flc"), "vs": slow.VS}
AXIS_REFS = {"level_roll": t.MOD+"afcs_level_roll", "level_pitch": t.MOD+"afcs_level_pitch",
             "key_flc": "laminar/sr22/annunciators/ap/flc"}
REFS = {**ga.REFS, **slow.REFS, **slow.PROTECTION,
        "hold": t.AP+"heading_hold_status", "roll_ref": t.AP+"sync_hold_roll_deg",
        "roll_input": "sim/joystick/yoke_roll_ratio",
        "ap_state": "sim/cockpit/autopilot/autopilot_state",
        **{"key_"+k: "laminar/sr22/annunciators/ap/"+k for k in ("ap", "lvl", "vs", "hdg", "alt")}}


class Level(slow.minimum.SpeedRun):
    extra_refs = {}
    panel_guards = ga.GUARDS

    def read(self, name, paused=False):
        s = a.sample(self.api, self.log, name)
        require(all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                       "autopilot_has_power"))
                and not any(s[k] for k in (*self.panel_guards, *slow.GUARDS, *slow.AXES, "warning", "gpu",
                                            "replay", "path_override", "on_ground", "ap_disc_cause"))
                and s["paused"] == paused and (paused or s["active"]) and s["version"] == 139
                and s["feed"] > .01 and s["view"] == self.initial["view"] and not any(s["backup"])
                and abs(s["pilot"]) < .01 and abs(s["roll_input"]) < .01
                and all(abs(s[k]-self.initial[k]) < .015 for k in ("flaps", "throttle", "mixture")),
                name+" AP, sensor or input changed")
        require(abs(s["bank"]) < 30 and -12 < s["pitch"] < 14 and abs(s["Q"]) < 18
                and 103 < s["kias"] < 153 and .58 < s["g"] < 1.48
                and 5580 < s["pa_ft"] < 6380 and abs(s["fpm"]) < 1970, name+" flight guard")
        return s

    def watch(self, name, duration):
        first = self.read(name)
        return self.until(name, lambda s: s["time"]-first["time"] >= duration, duration+2.)

    def photograph(self, name):
        self.snap(name)
        s = self.log["captures"][name]["before"]
        print(name, *(f"{k}={s[k]:.2f}" for k in (
            "servos", "heading_mode", "vertical_mode", "key_lvl", "hold", "bank", "fpm",
            "vvi_dial_fpm", "flight_director_roll_deg", "ap_state")), flush=True)
        t.pause(self.api, False, 10)

    def fly(self):
        t.pause(self.api, False, 10)
        self.read("start")
        self.api.set_dataref(toga.DIAL, 5000.)
        a.key(self.api, self.log, slow.VS, duration=.13, wait=.2)
        for _ in range(10):
            s = self.read("select")
            require(s["vertical_mode"] == 4 and s["heading_mode"] == 1 and s["servos"]
                    and abs(s["altitude_dial_ft"]-5000.) < 1., "Select descent")
            delta = s["vvi_dial_fpm"]+500.
            if abs(delta) <= 50.:
                break
            a.key(self.api, self.log, toga.NUDGE["down" if delta > 0 else "up"], duration=.13, wait=.15)
        else:
            raise RuntimeError("No VS command")
        s = self.until("descent", lambda r: -735 < r["fpm"] < -300., 12.)
        # Give the simulator an unambiguous knob direction. On S a
        # single large bug write sometimes started the long way around.
        sign = 1 if self.args.side == "right" else -1
        self.log["turn"] = s[HDG]
        for _ in range(4):
            prior = self.log["turn"]
            a.key(self.api, self.log, TURN[self.args.side], duration=.12, wait=.26)
            self.log["turn"] = self.api.get_scalar(REFS[HDG])
            require(.75 <= sign*((self.log["turn"]-prior+180.) % 360.-180.) <= 2.1,
                    "Unexpected heading detent")
            if sign*((self.log["turn"]-s[HDG]+180.) % 360.-180.) >= 2.5:
                break
        require(2.5 <= sign*((self.log["turn"]-s[HDG]+180.) % 360.-180.) <= 10.,
                "Unable to step the heading bug")
        for angle in (10., 20., 35., 50., 65.):
            turn = self.log["turn"] = (s[HDG]+sign*angle) % 360.
            self.api.set_dataref(REFS[HDG], turn)
            self.watch("bug", .13)
        self.until("turn", lambda r: abs(r["bank"]) > 13. and -970 < r["fpm"] < -220., 13.)
        if self.args.entry == "manual":
            a.key(self.api, self.log, a.YOKE_DISCONNECT, duration=.14, wait=.39)
        self.photograph("before")
        s = self.log["pressed"] = self.read("ready")
        require(s["servos"] == (self.args.entry == "coupled") and abs(s["bank"]) > 9
                and s["fpm"] < -160 and abs(s[HDG]-turn) < .1 and not s["disc_held"],
                "Cannot establish selected entry")
        a.key(self.api, self.log, LEVEL, duration=.13, wait=.12)
        self.watch("roll", .9)
        self.photograph("response")
        vs_test = self.log.get("vs_test")
        if vs_test != "early":
            self.watch("hold", 13.)
            self.photograph("settled")
        change = self.log.get("change")
        if change:
            s = self.log["selection"] = self.read("select_axis")
            require(s["servos"] and s["level"] and s["level_roll"] and s["level_pitch"]
                    and not s.get("transfers"), "Unconfirmed LVL")
            if vs_test == "early":
                require(abs(s["bank"]) > 6 and s["fpm"] < -160, "Missed early VS selection")
            else:
                require(abs(s["bank"]) < 3 and abs(s["fpm"]) < 160, "LVL not settled")
            a.key(self.api, self.log, CHANGE[change], duration=.13, wait=.19)
            self.watch("one_axis", 1.3)
            self.photograph("changed")
            self.watch("retained", 4.25)
            if vs_test == "repeat":
                s = self.read("select_repeat")
                require(s["servos"] and s["vvi_status"] == 2 and s["key_vs"] >= .01
                        and s["transfers"] == 1 and s["level_roll"] and not s["level_pitch"],
                        "No confirmed VS selection to cancel")
                a.key(self.api, self.log, slow.VS, duration=.13, wait=.19)
                self.watch("cancel_vs", 1.3)
                self.photograph("toggle")
            s = self.read("select_last")
            require(s["servos"] and s["flight_director_mode"] == 2, "Lost AP")
            last = slow.ALT if change == "heading" else HEADING
            if vs_test == "heading":
                require(s["level_pitch"] and not s["level_roll"] and not s["transfers"],
                        "No pitch LVL left after HDG")
                self.log["second"] = s
                last = slow.VS
            a.key(self.api, self.log, last, duration=.13, wait=.19)
            self.watch("both_selected", 1.25)
            self.photograph("released")
        elif self.api.get_scalar(REFS["servos"]):
            a.key(self.api, self.log, HEADING, duration=.13, wait=.19)
            self.watch("select_heading", 1.3)
            self.photograph("changed")


def level_pixels(frame):
    """Measure both GDU labels, including the old-mode flash outside the text."""
    def cell(left, right):
        green = []
        yellow = 0
        for x in range(left, right):
            for y in range(91, 115):
                r, g, b = frame.getpixel((x, y))
                if g > 130 and g > 1.6*max(r, b):
                    green.append((x, y))
                yellow += min(r, g) > 140 and b < 107
        if not green:
            return False, yellow
        # Two tall left strokes with long low feet, separated by a V.
        x0 = min(x for x, _ in green)
        y0 = min(y for _, y in green)
        pts = {(x-x0, y-y0) for x, y in green}

        def count(l, t, r, b):
            return sum(l <= x < r and t <= y < b for x, y in pts)

        lv = (35 <= max(x for x, _ in pts) <= 38 and 11 <= max(y for _, y in pts) <= 14
              and all(count(j, 0, j+4, 13) >= 26 and count(j+4, 10, j+11, 14) >= 10
                      and count(j+5, 0, j+11, 9) < 3 for j in (0, 26))
              and count(12, 0, 17, 4) >= 6 and count(21, 0, 25, 4) >= 6
              and count(17, 0, 21, 4) <= 2 and count(16, 9, 22, 14) >= 9)
        return lv, yellow
    left, right = cell(468, 517), cell(616, 662)
    return dict(lateral=left[0], vertical=right[0], spill=left[1]+right[1],
                setting=sum(slow.protection_pixels(frame)["setting"]))


def expected_axes(name, change):
    if name in ("response", "settled"):
        return True, True
    if name in ("changed", "toggle") and change:
        return change != "heading", change == "heading"
    return False, False


def toggled(log, name):
    return log.get("vs_test") == "repeat" and name in ("toggle", "released")


def check_change(log, name, state):
    """Require both surviving guidance and the replacement panel mode."""
    change = log["change"]
    roll, pitch = expected_axes(name, change)
    heading = not roll
    vs_after_hdg = log.get("vs_test") == "heading"
    vertical = ("vs" if vs_after_hdg else "alt") if change == "heading" else change
    s = state
    if log.get("vs_test") or "transfers" in log.get("refs", {}) or "transfers" in s:
        require(s["transfers"] == int(vertical == "vs" and not pitch), name+" wrong VS transfer count")
    require(s["servos"] and s["flight_director_mode"] == 2 and not s["ap_disc_cause"]
            and not s["level"] and s["entries"] == 1 and not s["blocked"]
            and (s["level_roll"], s["level_pitch"]) == (roll, pitch)
            and s["key_lvl"] < .01 and (s["key_hdg"] >= .01) == heading
            and s["heading_mode"] == int(heading) and abs(s[HDG]-log["turn"]) < .1
            and abs(s["altitude_dial_ft"]-5000.) < 1., name+" AP, heading or LVL")
    if roll:
        require(s["roll_status"] == 2 and abs(s["roll_ref"]) < .1, name+" lost roll reference")
    if pitch:
        require(s["vertical_mode"] == 4 and s["vvi_status"] == 2 and abs(s["vvi_dial_fpm"]) < .1
                and not s["altitude_hold_armed"] and max(s["key_alt"], s["key_flc"], s["key_vs"]) < .01,
                name+" lost zero vertical speed")
        return
    if toggled(log, name):
        require(s["vertical_mode"] == 3 and s["pitch_status"] == 2 and not s["vvi_status"]
                and s["altitude_hold_armed"] == 1 and max(s["key_alt"], s["key_flc"], s["key_vs"]) < .01,
                name+" VS reselect did not revert to PIT")
        return
    code = {"alt": 6, "flc": 5, "vs": 4}[vertical]
    require(s["vertical_mode"] == code and s["key_"+vertical] >= .01
            and all(s["key_"+k] < .01 for k in ("alt", "flc", "vs") if k != vertical),
            name+" vertical selection")
    if vertical == "alt":
        require(s["alt_status"] == 2 and abs(s["pa_ft"]-s["altitude_hold_ft"]) < 100., name+" ALT hold")
    elif vertical == "flc":
        require(abs(s["speed_ref"]-log["selection"]["kias"]) < 2.0, name+" FLC sync")
    else:
        when = log["second"] if vs_after_hdg else log["selection"]
        target = s["vvi_dial_fpm"]
        require(s["vvi_status"] == 2 and abs(target-when["fpm"]) <= 105. and abs(target % 100.) < .1
                and s["altitude_hold_armed"] == 1, name+" VS sync or ALTS arm")


def check_level_pixels(folder, log):
    result = {name: level_pixels(frame_at(folder, log, name)) for name in log["captures"]}
    for name, p in result.items():
        roll, pitch = expected_axes(name, log.get("change"))
        require((p["lateral"], p["vertical"]) == (roll, pitch), name+" LVL glyphs "+str(p))
        if toggled(log, name):
            require(p["setting"] < 10, name+" VS setting retained on PIT")
            continue
        if roll or pitch:
            require(p["spill"] <= 2, name+" underlying flash "+str(p))
        if pitch:
            require(p["setting"] < 10, name+" LVL underlying mode "+str(p))
        elif log.get("change") and name in ("changed", "released"):
            require(p["setting"] > 90, name+" missing vertical reference "+str(p))
    return result


def assess(log, folder):
    shots = log["captures"]
    change = log.get("change")
    early = log.get("vs_test") == "early"
    expected = {"before", "response", "changed"}
    if not early:
        expected.add("settled")
    if log.get("vs_test") == "repeat":
        expected.add("toggle")
    require(set(shots) == (expected | {"released"} if change else expected), "Missing LVL captures")
    first, end = [shots[k]["before"] for k in ("before", "changed" if early else "settled")]
    require(abs(first["bank"]) > 9 and first["fpm"] < -160 and first["key_lvl"] < .01
            and not first["level"] and not first["entries"], "No turning descent")
    for k in (("response",) if early else ("response", "settled")):
        require(air.ap_pixels(frame_at(folder, log, k))["ap"], k+" AP cell")
        for s in (shots[k]["before"], shots[k]["after"]):
            require(s["servos"] and s["flight_director_mode"] == 2 and not s["ap_disc_cause"]
                    and s["level"] and s["entries"] == 1 and not s["blocked"]
                    and s["heading_mode"] == 0 and s["vertical_mode"] == 4
                    and abs(s["vvi_dial_fpm"]) < .1 and abs(s["roll_ref"]) < .1
                    and s["key_lvl"] >= .01 and max(s[f"key_{mode}"] for mode in ("vs", "hdg", "alt")) < .01
                    and not s["hnav_armed"] and not s["altitude_hold_armed"]
                    and not s.get("transfers"), k+" mode state")
    if early:
        prior = log["selection"]
        require(prior["fpm"] < -160 and abs(prior["bank"]) > 6 and abs(end["bank"]) < abs(prior["bank"])
                and end["vvi_dial_fpm"] < -100, "Early selection must retain roll and acquire descent")
    else:
        require(abs(end["bank"]) < 3 and abs(end["fpm"]) < 160 and abs(end["flight_director_roll_deg"]) < 1.,
                "Level response")
    if change:
        for k, shot in shots.items():
            for state in ("before", "after"):
                s = shot[state]
                require((s["level_roll"], s["level_pitch"]) == expected_axes(k, change), k+" axis status")
                if k in ("changed", "toggle", "released"):
                    check_change(log, k, s)
                    require(air.ap_pixels(frame_at(folder, log, k))["ap"], k+" AP cell")
        rows = [r for r in log["trace"] if r["phase"] == "retained"]
        require(rows and rows[-1]["time"]-rows[0]["time"] >= 4., "Missing retained mode")
        for s in rows:
            check_change(log, "changed", s)
        if change == "vs":
            target = shots["changed"]["before"]["vvi_dial_fpm"]
            require(all(s["vvi_dial_fpm"] == target for s in rows), "VS changed after transfer")
            if early:
                require(abs(rows[-1]["bank"]) < 3 and abs(rows[-1]["fpm"]-target) < 170.,
                        "No steady wings-level descent after VS")
    last = shots["released" if change else "changed"]["before"]
    require(last["servos"] and last["heading_mode"] == 1 and last["key_lvl"] < .01
            and last["key_hdg"] >= .01 and not last["level"] and last["entries"] == 1,
            "Pilot mode did not replace LVL")
    require((first["bank"] > 0) == (log["side"] == "right"), "Unexpected direction of bank")
    return dict(start_bank=first["bank"], start_fpm=first["fpm"], bank=end["bank"], fpm=end["fpm"],
                loss_ft=first["pa_ft"]-end["pa_ft"], pixels=check_level_pixels(folder, log))


def run(api, args, log, aircraft_type=Level, extras=(), assessor=assess):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    refs = {**REFS, **LEVEL_REFS} if aircraft_type is Level else REFS
    refs = {**refs, **aircraft_type.extra_refs}
    dials = DIALS
    if log.get("change"):
        refs.update(AXIS_REFS)
        if args.acf.split("/")[-2] >= "u139d":
            refs["transfers"] = t.MOD+"afcs_level_vs"
        extras = (*extras, *CHANGE.values())
        if log["change"] == "flc":
            dials = (*dials, "speed_ref")
    api.require_datarefs(set(refs.values()))
    for cmd in (*extras, *TURN.values(), LEVEL, slow.VS, HEADING, a.YOKE_DISCONNECT, toga.POP, toga.OFF, *toga.NUDGE.values()):
        require(cmd in api.commands, "No "+cmd)
    log["refs"] = refs
    first = log["initial"] = a.sample(api, log, "initial")
    a.guard(first, args.version)
    ga.guard(first, True, site=getattr(aircraft_type, "entry_site", (32., -121.)))
    power.verify_faults(first, None)
    a.check_capture(api, args, first)
    require(a.heading_alt(first) and abs(first["fpm"]) < 160 and abs(first["bank"]) < 3
            and abs(first["pa_ft"]-6000.) < 80. and not first["usp_events"], "Fresh entry required")
    aircraft = aircraft_type(api, args, log)
    capture.command(api, toga.POP)
    try:
        aircraft.fly()
    finally:
        try:
            t.pause(api, True, 10)
            verify_aircraft(api, args.acf)
            require(api.get_scalar(t.PAUSED) and not api.get_scalar(REFS["replay"]), "Paused cleanup required")
            if api.get_scalar(REFS["flight_director_mode"]) or api.get_scalar(REFS["servos"]):
                a.key(api, log, toga.OFF, wait=.34)
            require(not api.get_scalar(REFS["flight_director_mode"]) and not api.get_scalar(REFS["servos"]),
                    "Director not released")
            for k in dials:
                value = api.get_scalar(REFS[k])
                if abs(value-first[k]) > .01:
                    if k == "speed_ref":
                        require("selection" in log and abs(value-log["selection"]["kias"]) < 3.,
                                "Unexpected change in FLC speed")
                    elif k != "vvi_dial_fpm":
                        last = log.get("alt_bug", 5000.) if k == DIALS[0] else log.get("turn", first[k])
                        require(abs(value-last) < .1, k+" set externally")
                    api.set_dataref(REFS[k], first[k])
        finally:
            capture.command(api, toga.POP)
        last = log["after"] = a.sample(api, log, "restored")
        require(last["paused"] and not last["servos"] and not last["flight_director_mode"]
                and all(abs(last[k]-first[k]) < .02 for k in dials), "Restoration incomplete")
    if args.verify:
        log["result"] = assessor(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main(aircraft_type=Level, extras=()):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--entry", choices=("manual", "coupled"), required=True)
    p.add_argument("--side", choices=("left", "right"), default="right")
    p.add_argument("--change", choices=tuple(CHANGE), help="First panel selection after LVL on series U")
    p.add_argument("--vs-test", choices=("early", "repeat", "heading"),
                   help="From 1.39 AD, select VS during recovery, cancel with VS or select VS after HDG")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    if args.acf.split("/")[-2].startswith("u139"):
        args.change = args.change or "heading"
    elif args.change:
        p.error("Separate LVL axes require a series U systems trial")
    if args.vs_test:
        needed = "heading" if args.vs_test == "heading" else "vs"
        if args.acf.split("/")[-2] < "u139d" or args.change != needed:
            p.error("--vs-test requires 1.39 AD or later and --change "+needed)
    if aircraft_type is not Level:
        if args.verify or "/r139s/" not in args.acf:
            p.error("The native diagnostic requires the unmodified LVL response on 1.39S")
    elif args.acf.split("/")[-2] < "r139t":
        p.error("LVL check requires 1.39T or later")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, entry=args.entry, side=args.side, status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if args.change:
        log["change"] = args.change
    if args.vs_test:
        log["vs_test"] = args.vs_test
    with (args.out/"level.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log, aircraft_type, extras)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
