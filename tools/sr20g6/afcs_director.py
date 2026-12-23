"""Observe native G1000 director/button behavior at idle in a separate SR20.

Run the hidden harness after idle.py without joystick inputs or feedback.
No engine changes, AP engagement, direct mode writes or axis inputs. The
simulated director is turned off again and its inactive dials restored.
Use the sequence in SR20 AMM 22-10 p. 29 as a display comparison.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_ground as g
import afcs_parked as parked
import air_sensors as air
import backup_card as b
from backup_card import require
import pft_card as pft
from sensor_labels import frame_at
import toga_card as toga
import trial as t

EXTRA = {
    **{k: a.REFS[k] for k in (
        "heading_mode", "vertical_mode", "pitch_status", "flight_director_roll_deg",
        "flight_director_pitch_deg", "alt_status", "speed_status", "vvi_status",
        "altitude_hold_ft", "altitude_dial_ft", "vvi_dial_fpm", "kias", "pitch")},
    **{k: toga.REFS[k] for k in ("height", "target", "lateral", "vertical", "path_override")},
    "ias": t.AP+"airspeed_dial_kts",
    "mach": t.AP+"airspeed_is_mach",
    **{"ref_"+k: t.MOD+"afcs_reference_"+k for k in ("inputs", "state", "limits", "initial", "readback")},
    **pft.EXTRA,
}
SEQUENCE = {
    "toga": toga.TOGA, "cancel": b.key(1, "fd"), "clear": a.YOKE_DISCONNECT,
    "vs": b.key(1, "vs"), "flc": b.key(1, "flc"), "slower": toga.NUDGE["up"],
    "faster": toga.NUDGE["down"], "alt": b.key(1, "alt"), "end": b.key(1, "fd"),
}
DIALS = ("ias", "vvi_dial_fpm", "altitude_dial_ft")
TO_REFS = {k: t.MOD+k for k in ("afcs_to_flc", "afcs_to_requests", "afcs_to_aborted",
                               "afcs_to_agl_ft", "afcs_to_kias", "afcs_to_nav", "afcs_to_nav_requests",
                               "afcs_to_nav_aborted", "afcs_to_nav_invalid", "afcs_to_nav_agl_ft")}
HDG_REFS = {k: t.MOD+k for k in ("afcs_to_hdg", "afcs_to_hdg_requests", "afcs_to_hdg_aborted",
                                 "afcs_to_hdg_agl_ft")}
DEPARTURES = {
    "reverse": ("flc", "hdg"), "heading": ("hdg",), "speed": ("flc",),
    "pair": ("hdg", "flc"), "nav": ("nav",), "cancel": ("flc", "hdg", "hdg", "flc"),
    "release": ("hdg", "flc", "alt"), "gps": ("nav", "flc"),
    "swap": ("hdg", "nav", "flc"), "instead": ("nav", "hdg", "flc"),
    "unarm": ("flc", "nav", "nav"), "direct": ("nav",), "beacon": ("nav", "flc", "nav"),
}
ROUTED = ("gps", "swap", "instead", "unarm", "direct")
DEPARTURE = {k: a.REFS[k] for k in (
    "heading_status", "nav_status", "gpss_status", "source", "hnav_armed", "altitude_hold_armed",
    "gps_flag", "hsi_flag", "gps_seq", "gps_has_dme", "gps_dest",
    "glideslope_status", "approach_status", "heading_dial_deg_mag_pilot")}


VLOC, GPS = (a.AP+a.SOURCE[i] for i in (0, 2))
RADIO = "sim/cockpit2/radios/"
IDENT = RADIO+"indicators/nav1_nav_id"


PROBES = {
    # Compare the two sides of the initial 400 ft condition, then move
    # the selector exactly one click after TO has already been chosen.
    "below": (500., {"toga": toga.TOGA, "higher": b.key(1, "alt_inner_up")}),
    "above": (600., {"toga": toga.TOGA, "lower": b.key(1, "alt_inner_down")}),
    # The installed trainer retained HDG/PIT with no GPS flight plan.
    "empty": (3000., {k: b.key(1, k) for k in ("fd", "hdg", "nav")}),
    "repeat": (3000., {"toga": toga.TOGA, "hdg": b.key(1, "hdg"),
                       "nav": b.key(1, "nav"), "again": b.key(1, "nav")}),
    "source": (3000., {"toga": toga.TOGA, "nav": b.key(1, "nav"), "flc": b.key(1, "flc"),
                       "radio": VLOC, "gps": GPS}),
}


def empty_course(api, state):
    """A scenery reload can keep the last Direct-To even at a new runway."""
    ident = a.wb.IDENT
    api.require_datarefs([ident])
    require(state["source"] == 2 and state["gps_dest"] == -1 and not state["hsi_flag"]
            and not state["gps_flag"] and not a.wb.nav_id(api.get_batch([ident])),
            "Start an empty GPS case before entering the first route in a new session")


class Director(g.Ground):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update(EXTRA)
        if (log.get("probe") or log.get("departure")) and args.acf.split("/")[-2] >= "u139g":
            self.refs.update(HDG_REFS)
        if log.get("probe"):
            if args.acf.split("/")[-2] >= "u139h":
                self.refs["afcs_empty_nav"] = t.MOD+"afcs_empty_nav"
            self.refs.update(DEPARTURE)
            self.refs.update(TO_REFS)
        if log.get("departure"):
            self.refs.update(DEPARTURE)
            if args.acf.split("/")[-2] >= "u139f":
                self.refs.update(TO_REFS)
            if log["departure"] == "beacon":
                self.refs.update(freq=RADIO+"actuators/nav1_frequency_hz",
                                 course=RADIO+"actuators/nav1_obs_deg_mag_pilot",
                                 flag=RADIO+"indicators/nav1_flag_from_to_pilot",
                                 bearing=RADIO+"indicators/nav1_bearing_deg_mag")
            for key in DEPARTURES[log["departure"]]:
                require(b.key(1, key) in api.commands, "No departure key "+key)
        api.require_datarefs(self.refs.values())
        for cmd in (parked.CLEAR, *SEQUENCE.values()):
            require(cmd in api.commands, "No "+cmd)

    def read(self, label):
        s = super().read(label)
        require(not s["path_override"][0] and s["autopilot_has_power"]
                and not s["mach"] and not s["afcs_faults"], label+" supervisor")
        return s

    @contextmanager
    def radio(self):
        """A valid simulator VOR on the ground. Keep the original source and OBS."""
        if self.log.get("departure") != "beacon":
            yield
            return
        prior = self.read("receiver")
        require(prior["source"] == 2 and 10800 <= prior["freq"] <= 11795 and 0 <= prior["course"] <= 360,
                "Unexpected starting receiver")
        require(all(k in self.api.commands for k in (VLOC, GPS)), "Missing source command")
        self.api.require_datarefs([IDENT])
        try:
            self.log["stations"] = found = []
            for channel, name in ((10840, "TEB"), (11570, "SAX"), (11420, "BWZ")):
                self.api.set_dataref(self.refs["freq"], channel)
                self.watch("receiver_settle", 3.1)
                s = self.read("receiver_status")
                ident = a.wb.nav_id({a.wb.IDENT: self.api.get_raw(IDENT)})
                found.append((name, ident, s["flag"], s["bearing"]))
                if ident == name and s["flag"] in (1, 2) and 0 <= s["bearing"] <= 360:
                    break
            else:
                raise RuntimeError("No verified runway VOR "+str(found))
            self.log["station"] = name
            self.command(VLOC)
            course = round(s["bearing"]) % 360
            self.api.set_dataref(self.refs["course"], course)
            self.wait("vor", lambda r: r["source"] == 0 and r["freq"] == channel
                      and r["flag"] == r["hsi_flag"] == 1 and abs(r["course"]-course) < .1, 5.)
            yield
            require(a.wb.nav_id({a.wb.IDENT: self.api.get_raw(IDENT)}) == name, "Receiver changed")
        finally:
            if self.api.get_scalar(self.refs["source"]) == 0:
                self.command(GPS)
            for key in ("freq", "course"):
                self.api.set_dataref(self.refs[key], prior[key])
            self.wait("radio_restored", lambda s: all(abs(s[k]-prior[k]) < .1
                      for k in ("source", "freq", "course")), 5.)

    def direct(self):
        ident = a.wb.IDENT
        self.api.require_datarefs([ident, a.wb.e.OVERLAY, a.wb.MODE])
        start = self.log["initial_waypoint"] = a.wb.nav_id(self.api.get_batch([ident]))
        require(start in ("", "KLAX") and not self.api.get_scalar(a.wb.e.OVERLAY),
                "Start from a fresh runway load without another route")
        if not start:
            a.enter_route(self.api, self.log)
        self.wait("direct", lambda s: s["source"] == 2 and s["gps_flag"] == s["hsi_flag"] == 1
                  and s["gps_has_dme"] and not s["gps_seq"] and not self.api.get_scalar(a.wb.e.OVERLAY), 6.)
        waypoint = self.log["waypoint"] = a.wb.nav_id(self.api.get_batch([ident]))
        require(waypoint == "KLAX", "Unexpected waypoint")

    def probe(self, case):
        """Compare mode selections independently of the takeoff observer."""
        before = self.read("probe_start")
        require(120. < before["height"] < 200. and not before["servos"]
                and not before["flight_director_mode"] and before["source"] == 2,
                "Use the paused KCDW idle setup")
        level, steps = PROBES[case]
        require(all(command in self.api.commands for command in (*steps.values(), parked.CLEAR)),
                "Missing mode selection")
        self.api.set_dataref(self.refs["altitude_dial_ft"], level)
        self.wait("preselection", lambda s: s["altitude_dial_ft"] == level, 3.)
        if case in ("source", "repeat"):
            self.direct()
        if case == "empty":
            empty_course(self.api, before)
        return {**steps, "end": parked.CLEAR}

    @contextmanager
    def restore_source(self):
        try:
            yield
        finally:
            if self.log.get("probe") == "source" and self.api.get_scalar(self.refs["source"]) == 0:
                self.command(GPS)
                self.wait("gps_restored", lambda r: r["source"] == 2, 5.)

    def test(self):
        self.normal()
        self.wait("aligned", lambda s: min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2])
                  and not s["sensor_compare"] and s["state"] == 4 and s["brightness"] > .05, 50)
        case = self.log.get("probe")
        sequence = self.probe(case) if case else SEQUENCE
        if self.log.get("departure"):
            # An altitude at least 400 ft above the runway is a distinct
            # check from the AGL trigger on a later climb.
            prior = self.read("preselect")
            require(-50 < prior["height"] < 500 and not prior["servos"]
                    and not prior["flight_director_mode"], "Unexpected runway conditions")
            self.api.set_dataref(self.refs["altitude_dial_ft"], 3000.)
            self.wait("preset", lambda s: s["altitude_dial_ft"] == 3000., 3.)
            if self.log["departure"] in ROUTED:
                self.direct()
            elif self.log["departure"] == "nav":
                empty_course(self.api, prior)
            keys = DEPARTURES[self.log["departure"]]
            sequence = {"toga": toga.TOGA, **{f"select{i}_{k}": b.key(1, k) for i, k in enumerate(keys)},
                        "end": parked.CLEAR}
        with self.restore_source(), self.radio(), self.window(b.PILOT):
            for name, cmd in (("initial", None), *sequence.items()):
                if cmd:
                    a.key(self.api, self.log, cmd, duration=.13, wait=.22)
                    self.watch("hold_"+name, 4.45 if name == "toga" else .74)
                s = self.snapshot(name)["before"]
                print(name, "fd/lat/vert/ref/vs/ias/alt/ind",
                      *(round(s[k], 2) for k in ("flight_director_mode", "heading_mode", "vertical_mode",
                                                  "flight_director_pitch_deg", "vvi_dial_fpm", "ias",
                                                  "altitude_hold_ft", "height")), flush=True)


def mode_glyphs(frame):
    # Legacy 1024 x 768 GDU, at the English 1296 x 759 pilot popup scale.
    # Locate both green two-letter runs independently, then distinguish
    # the stem of T from the open G and the base of O from the legs of A.
    labels = []
    for x in (468, 613):
        ink = set()
        for i in range(x, x+34):
            for j in range(92, 112):
                r, g, b = frame.getpixel((i, j))[:3]
                if g > 130 and g > 1.6*max(r, b):
                    ink.add((i, j))
        label = "other"
        if 138 <= len(ink) <= 212:
            left, top = map(min, zip(*ink))
            right, bottom = map(max, zip(*ink))
            if 21 <= right-left <= 26 and 12 <= bottom-top <= 15:
                def hits(start, end, y, stop):
                    return sum(start <= i-left < end and y <= j-top < stop for i, j in ink)
                side, stem, foot = hits(0, 4, 6, 13), hits(4, 8, 6, 13), hits(17, 21, 12, 15)
                if side <= 4 and stem >= 14 and foot >= 4:
                    label = "TO"
                elif side >= 13 and stem <= 15 and foot < 4:
                    label = "GA"
        labels.append(label)
    return labels


def departure_arms(image):
    """Count white armed labels in their own cells, clear of native borders."""
    require(image.size == (1296, 759), "Use the standard PFD popup")
    return {key: sum(min(image.getpixel((x, y))[:3]) > 150 for x in range(left, right)
                     for y in range(94, 112))
            for key, left, right in (("hdg", 409, 462), ("alts", 731, 802), ("flc", 802, 854))}


def verify_probe(log, folder):
    """Check mode readbacks on both sides of every captured frame."""
    case = log["probe"]
    level, keys = PROBES[case]
    frames = log["captures"]
    require(list(frames) == ["initial", *keys, "end"], "Incomplete director probe")
    first = frames["initial"]["before"]
    counts = {}
    for name, shot in frames.items():
        active = name in keys
        to = active and case != "empty"
        alt = to and not (case == "below" and name == "toga")
        heading = case == "repeat" and name == "hdg"
        gps = case in ("repeat", "source") and name in ("nav", "flc")
        flc = case == "source" and name in ("flc", "radio", "gps")
        h = level + 100*(int(name == "higher")-int(name == "lower"))
        image = frame_at(folder, log, name)
        ink = counts[name] = departure_arms(image)
        annunciation = air.ap_pixels(image)
        require(not annunciation["ap"] and annunciation["fd"] == active, name+" AP or FD light")
        for label, lit in (("hdg", heading or gps), ("flc", flc), ("alts", alt)):
            require(ink[label] >= (105 if label == "flc" or gps and label == "hdg" else 180)
                    if lit else ink[label] < 10, name+" armed "+label+" "+str(ink))
        if to:
            require(mode_glyphs(image) == ["TO", "TO"], name+" TO cell")
        for s in (shot["before"], shot["after"]):
            require(s["state"] == 4 and s["flight_director_mode"] == int(active)
                    and not any(s[k] for k in ("servos", "ap_lamp", "afcs_faults", "nav_status",
                                               "gpss_status", "hnav_armed", "override_fd", "side"))
                    and s["afcs_to_nav_requests"] == first["afcs_to_nav_requests"]
                    and s["afcs_to_requests"] == first["afcs_to_requests"]
                    and s["afcs_to_nav"] == int(gps) and s["afcs_to_flc"] == int(flc)
                    and s["source"] == (0 if name == "radio" else 2), name+" course or ownership")
            if "afcs_to_hdg" in s:
                require(s["afcs_to_hdg"] == int(heading)
                        and s["afcs_to_hdg_requests"] == first["afcs_to_hdg_requests"],
                        name+" pending HDG")
            if case == "source":
                dropped = name in ("radio", "gps", "end")
                require(s["afcs_to_nav_aborted"] == first["afcs_to_nav_aborted"]+int(dropped),
                        name+" wrong source cancellation count")
            if to:
                require(s["vertical_mode"] == s["heading_mode"] == 10 and s["target"] == 7
                        and s["altitude_dial_ft"] == h and s["alt_status"] == int(alt)
                        and s["altitude_hold_armed"] == int(alt), name+" altitude or TO")
                if name == "toga":
                    require((h-s["height"] >= 400) == alt, "Wrong side of 400 ft preselection")
            if case == "empty" and active:
                hdg = name != "fd"
                require(s["vertical_mode"] == 3 and s["heading_mode"] == int(hdg)
                        and s["heading_status"] == 2*int(hdg) and not s["hsi_flag"]
                        and not s["gps_flag"] and s["gps_dest"] == -1
                        and s.get("afcs_empty_nav") == first.get("afcs_empty_nav", -2)+int(name == "nav"),
                        name+" HDG or course validity")
    return counts


def verify_departure(log, folder):
    mode = log["departure"]
    steps = {"initial": "", "toga": "toga", **{f"select{i}_{k}": k
             for i, k in enumerate(DEPARTURES[mode])}, "end": ""}
    require(list(log["captures"]) == list(steps), "Incomplete TO sequence")
    require(len(log["observations"]) >= 20 and all(not any(s[k] for k in
            ("servos", "ap_lamp", "ap_disc_cause", "afcs_faults", "override_fd", "side"))
            for s in log["observations"]), "Loss of pilot FD ownership")
    heading, flc, nav = False, False, False
    invalid = False
    counts = {}
    for name, command in steps.items():
        if command == "hdg":
            heading, nav = not heading, False
        if command == "nav":
            if mode in ROUTED or mode == "beacon":
                nav = not nav
                heading = False
            else:
                invalid = True
        if command == "flc":
            flc = not flc
        if command == "alt":
            flc = False
        if not command:
            heading = flc = nav = False
        item = log["captures"][name]
        image = frame_at(folder, log, name)
        ink = counts[name] = departure_arms(image)
        alt = command == "alt"
        pix = air.ap_pixels(image)
        require(not pix["ap"] and pix["fd"] == bool(command), name+" FD cell")
        for label, on in (("hdg", heading or nav), ("flc", flc), ("alts", bool(command) and not alt)):
            require(ink[label] >= (105 if label == "flc" or label == "hdg" and nav else 180) if on else ink[label] < 10,
                    name+" armed cell "+label+" "+str(ink))
        if command and not alt:
            require(mode_glyphs(image) == ["TO", "TO"], name+" wrong TO label")
        for s in (item["before"], item["after"]):
            require(s["state"] == 4 and not s["servos"] and not s["afcs_to_requests"]
                    and s["flight_director_mode"] == int(bool(command))
                    and s["afcs_to_flc"] == int(flc) and s["lamp_flc"] < .02
                    and s["afcs_to_nav"] == int(nav)*(2 if mode == "beacon" else 1)
                    and not s["afcs_to_nav_requests"]
                    and s["afcs_to_nav_invalid"] == int(invalid) and not s["nav_status"]
                    and s["lamp_nav"] < .02
                    and s["lamp_hdg"] < .02 and s["altitude_dial_ft"] == 3000.,
                    name+" director or controller readback")
            if "afcs_to_hdg" in s:
                require(s["afcs_to_hdg"] == int(heading) and not s["afcs_to_hdg_requests"],
                        name+" pending HDG")
            if command:
                require(s["lamp_fd"] >= .8*s["brightness"]
                        and s["heading_mode"] == 10
                        and s["vertical_mode"] == (6 if alt else 10)
                        and s["alt_status"] == (2 if alt else 1), name+" active modes")
                if not alt:
                    require(s["vertical"] == 2 and abs(s["target"]-7.) < .01
                            and abs(s["flight_director_pitch_deg"]-7.) <= .25
                            and not s["speed_status"] and s["ias"] == log["captures"]["toga"]["before"]["ias"],
                            name+" pitch or speed changed")
    return counts


def verify(log, folder):
    caps = log["captures"]
    expected = dict(toga=10, vs=4, flc=5, slower=5, faster=5, alt=6)
    require(list(caps) == ["initial", *SEQUENCE], "Incomplete FD sequence")
    require(len(log["observations"]) >= 30 and all(not any(s[k] for k in
            ("servos", "ap_lamp", "ap_disc_cause", "afcs_faults", "override_fd", "side"))
            for s in log["observations"]), "Loss of pilot FD ownership")
    for name, item in caps.items():
        image = frame_at(folder, log, name)
        pix = air.ap_pixels(image)
        mode = expected.get(name)
        if name == "toga":
            require(mode_glyphs(image) == ["TO", "TO"], "Ground TO not shown on both axes")
        require(not pix["ap"] and pix["fd"] == bool(mode) and max(pix["red"], pix["amber"]) < 15
                and pft.classify(image, False)["result"] == "clear", name+" FD cell or equipment status")
        for s in (item["before"], item["after"]):
            require(s["state"] == 4 and s["flight_director_mode"] == int(bool(mode))
                    and (not mode or s["vertical_mode"] == mode), name+" director readback")
            wanted = {"fd"} if mode else set()
            if mode in (4, 5, 6):
                key, ref = {4: ("vs", "vvi"), 5: ("flc", "speed"), 6: ("alt", "alt")}[mode]
                require(s[ref+"_status"] == 2, name+" vertical status")
                wanted.add(key)
            for k in g.LIGHTS:
                value = s["lamp_"+k]
                require(value >= .8*s["brightness"] if k in wanted else value < .02, name+" "+k+" lamp")
            if name == "toga":
                require(s["heading_mode"] == 10 and s["vertical"] == s["lateral"] == 2
                        and abs(s["flight_director_pitch_deg"]-7) <= .25
                        and abs(s["flight_director_roll_deg"]) <= .5 and abs(s["target"]-7) < .01,
                        "Parked TO command")
            if mode == 4:
                require(abs(s["vvi_dial_fpm"]) < .1, "VS zero")
            if mode == 5:
                require(abs(s["ias"]-(81 if name == "faster" else 80)) < .1, name+" FLC sync or stop")
            if mode == 6:
                require(abs(s["height"]-s["altitude_hold_ft"]) <= 20, "ALT sync")
    before, after = log["initial"], log["after"]
    require(after["paused"] and not after["flight_director_mode"]
            and after["ap_disc_events"] == before["ap_disc_events"]
            and all(abs(after[k]-before[k]) < .02 for k in DIALS), "Director restoration")


def execute(api, args, log):
    c = Director(api, args, log)
    prior = log["initial"] = c.read("start")
    require(prior["paused"] and not any(prior[k] for k in g.CLEAN) and prior["backup"] == [0, 0]
            and not prior["mode"] and not prior["flight_director_mode"] and prior["avionics"],
            "Start from a fresh paused idle run")
    try:
        t.pause(api, False, 10)
        c.test()
    finally:
        try:
            if api.get_scalar(c.refs["flight_director_mode"]):
                c.command(parked.CLEAR)
        finally:
            t.pause(api, True, 10)
        s = c.read("off")
        require(s["paused"] and not s["flight_director_mode"] and not s["servos"], "Check director")
        for key in DIALS:
            if abs(s[key]-prior[key]) > .01:
                api.set_dataref(c.refs[key], prior[key])
        after = log["after"] = c.read("restored")
        require(all(abs(after[k]-prior[k]) <= .01 for k in DIALS), "Inactive dial restoration failed")
        for k in (*g.CLEAN, "backup", "mode", "flight_director_mode", "paused", "ap_disc_events", "trim"):
            require(after[k] == prior[k], "Unexpected change "+k)
    if args.verify:
        if log.get("probe"):
            log["armed_pixels"] = verify_probe(log, args.out)
        elif log.get("departure"):
            log["armed_pixels"] = verify_departure(log, args.out)
        else:
            verify(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    selection = p.add_mutually_exclusive_group()
    selection.add_argument("--departure", choices=tuple(DEPARTURES),
                           help="Observe the keys pressed after TO selection during a fresh parked test")
    selection.add_argument("--probe", choices=tuple(PROBES),
                           help="Observe course and selector edges on a fresh KCDW idle entry")
    p.add_argument("--verify", action="store_true")
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    if args.departure and args.verify and args.acf.split("/")[-2] < "u139f":
        p.error("The armed reference checks require 1.39 AF or later")
    if args.probe:
        minimum = {"repeat": "u139g", "empty": "u139h"}.get(args.probe, "u139f") if args.verify else "u139f"
        if args.acf.split("/")[-2] < minimum:
            p.error("Use a later systems trial for this probe")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case="director", status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if args.departure:
        log["departure"] = args.departure
    if args.probe:
        log["probe"] = args.probe
    with (args.out/"director.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                execute(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
