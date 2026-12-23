"""Observe ROL and VOR arming with the native simulator radio and pilot CDI.

Requires systems_entry.py --vor. Tune only the NAV1 receiver in a hidden
session and restore its dial, OBS and source. Record real mode transitions
without setting a needle, navigation flag, servo, trim or airplane position.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_altitude as altitude
import afcs_card as a
import cas_card as cas
from sensor_labels import frame_at
from afcs_course import delta, NAV, OBSERVE
from afcs_esp import hidden
import afcs_level as lvl
from backup_card import require
from lifecycle import verify_aircraft
from systems_entry import SXC
import trial as t

VLOC, GPS = (a.AP+a.SOURCE[k] for k in (0, 2))
RADIO = "sim/cockpit2/radios/"
FREQ = RADIO+"actuators/nav1_frequency_hz"
CRS = RADIO+"actuators/nav1_obs_deg_mag_pilot"
IDENT = RADIO+"indicators/nav1_nav_id"
CHANNEL = 11415
# Both radial offsets are initially outside the central CDI scale.
# The first course should be diverging. The second should be closing.
COURSES = {"away": 30., "toward": 355.}
KEYS = (VLOC, GPS, NAV, cas.SOFTKEY)
REFS = {**OBSERVE, "freq": FREQ, "crs": CRS,
        **{k: RADIO+"indicators/nav1_"+v for k, v in (
            ("bearing", "bearing_deg_mag"), ("dme", "dme_distance_nm"),
            ("flag", "flag_from_to_pilot"), ("dots", "hdef_dots_pilot"))}}


class Vor(altitude.Direction):
    extra_refs = REFS
    entry_site = SXC

    def read(self, name, paused=False):
        s = lvl.Level.read(self, name, paused)
        require(s["pfd_overlay"] in (0, 1) and all(k in ("PITOT HEAT REQD", "COURSE SEL")
                                                 for k, _, _ in cas.lines(s)), name+" other alerts")
        require(s["servos"] and s["flight_director_mode"] == 2
                and s["alt_status"] == 2 and s["vertical_mode"] == 6
                and abs(s["fpm"]) < 600 and abs(s["pa_ft"]-6000.) < 90
                and abs(s["latitude"]-SXC[0]) < .15 and abs(s["longitude"]-SXC[1]) < .15
                and not s["cas_warnings"] and not s["cas_practice"], name+" VOR flight envelope")
        if "tuned" in self.log:
            require(s["freq"] == CHANNEL and s["source"] == 0 and abs(delta(s["obs"], s["crs"])) < .1
                    and s["hsi_flag"] == s["flag"] == 1 and 12. < s["dme"] < 28.
                    and abs(delta(s["crs"], self.log["course"])) < .1,
                    name+" VOR source, TO flag or course changed")
        return s

    def ident(self):
        return a.wb.nav_id({a.wb.IDENT: self.api.get_raw(IDENT)})

    def show(self, name):
        self.photograph(name)
        c = self.log["captures"][name]
        require(self.ident() == "SXC", name+" station lost")
        print(name, *(f"{k}={c['before'][k]:.2f}" for k in (
            "roll_status", "nav_status", "hnav_armed", "obs", "track", "dme", "bearing",
            "dots", "hsi_dots", "flag", "cas_advisories")), flush=True)

    def fly(self):
        first = self.initial
        require(first["source"] == 2 and first["freq"] in range(10800, 11800)
                and 0 <= first["crs"] <= 360 and first["gcu"] in (0, 2), "Unexpected initial radio")
        self.api.require_datarefs([IDENT])
        t.pause(self.api, False, 10)
        self.watch("begin", .46)
        try:
            self.until("stabilize", lambda s: s["time"] >= 17., 19.)
            self.page(False)
            require(self.api.get_scalar(FREQ) == first["freq"], "Receiver changed externally")
            self.api.set_dataref(FREQ, CHANNEL)
            self.until("receiving", lambda s: s["freq"] == CHANNEL and s["flag"] in (1, 2)
                       and 12. < s["dme"] < 28. and self.ident() == "SXC", 14.)
            a.key(self.api, self.log, VLOC, wait=.45)
            selected = self.read("source")
            require(selected["source"] == 0 and selected["freq"] == CHANNEL and a.heading_alt(selected)
                    and abs(delta(selected["crs"], first["crs"])) < .1, "Expected HDG and VOR1")
            course = self.log["course"] = COURSES[self.args.geometry]
            self.api.set_dataref(CRS, course)
            self.until("tune", lambda s: s["flag"] == s["hsi_flag"] == 1
                       and abs(delta(s["crs"], course)) < .1 and abs(delta(s["obs"], course)) < .1, 5.)
            self.watch("tune", 1.)
            self.log["tuned"] = self.ident()
            require(self.log["tuned"] == "SXC", "Wrong station")
            self.show("heading")
            a.key(self.api, self.log, lvl.HEADING, duration=.13, wait=.29)
            roll = self.watch("roll", .6)
            require(roll["roll_status"] == 2 and roll["heading_mode"] == 0 and roll["nav_status"] == 0,
                    "No ROL prior to NAV")
            self.show("roll")
            a.key(self.api, self.log, NAV, duration=.13, wait=.24)
            self.watch("select", .74)
            self.show("selected")
            self.watch("hold", 6.)
            self.show("stable")
            if self.args.verify and self.args.geometry == "away":
                self.page(True)
                self.watch("open", .5)
                self.show("alerts")
                self.page(False)
                self.watch("ack", .7)
                self.show("seen")
            current = self.read("change")
            if current["heading_mode"] != 1:
                a.key(self.api, self.log, lvl.HEADING, duration=.13, wait=.33)
            self.watch("change", .7)
            self.show("changed")
        finally:
            t.pause(self.api, True, 10)
            verify_aircraft(self.api, self.args.acf)
            require(self.api.get_scalar(t.PAUSED) and not self.api.get_scalar(lvl.REFS["replay"]),
                    "Paused live cleanup required")
            if (self.api.get_scalar(self.extra_refs["cas_window"])
                    and self.api.get_scalar(lvl.REFS["pfd_overlay"]) == 1):
                a.key(self.api, self.log, cas.SOFTKEY)
            if self.api.get_scalar(a.HSI) == 0:
                a.key(self.api, self.log, GPS, wait=.35)
            for ref, k, temporary in ((CRS, "crs", self.log.get("course", first["crs"])),
                                      (FREQ, "freq", CHANNEL)):
                current = self.api.get_scalar(ref)
                if abs(first[k]-current) > .01:
                    require(abs(current-temporary) < .01, k+" set externally")
                    self.api.set_dataref(ref, first[k])
            last = self.log["radio_restored"] = a.sample(self.api, self.log, "radio_restored")
            require(last["paused"] and all(abs(last[k]-first[k]) < .01 for k in (
                "source", "freq", "crs", "gcu")), "Radio restoration incomplete")


def assess(log, folder):
    away = log["geometry"] == "away"
    shots = log["captures"]
    sequence = ["heading", "roll", "selected", "stable"]
    if away:
        sequence.extend(["alerts", "seen"])
    sequence.append("changed")
    require(list(shots) == sequence, "Incomplete VOR test")
    baseline = shots["heading"]["before"]
    summary = {}
    for name, pair in shots.items():
        frame = frame_at(folder, log, name)
        ap = lvl.air.ap_pixels(frame)
        require(ap["ap"] and ap["green"] > 54 and ap["red"] < 12, name+" AP cell")
        armed = name not in ("heading", "roll")
        roll = name not in ("heading", "changed")
        warning = armed and roll and away
        seen = name in ("alerts", "seen")
        for s in (pair["before"], pair["after"]):
            require(s["servos"] and s["paused"] and s["flight_director_mode"] == 2
                    and s["vertical_mode"] == 6 and s["alt_status"] == 2 and s["source"] == 0
                    and s["gpss_status"] == 0 and s["nav_status"] == s["hnav_armed"] == int(armed)
                    and s["heading_mode"] == int(not roll) and s["roll_status"] == 2*int(roll)
                    and s["heading_status"] == 2*int(not roll), name+" AP mode changed")
            require(s["flag"] == s["hsi_flag"] == 1 and s["freq"] == CHANNEL and s["crs"] == log["course"]
                    and abs(delta(s["obs"], s["crs"])) < .1 and 12 < s["dme"] < 28
                    and (not armed or (s["hsi_dots"]*(-1 if away else 1) > 1.
                                       and 10 < delta(s["track"], s["obs"]) < 70)),
                    name+" course geometry")
            advisory = [line for line in cas.lines(s) if line[0] == "COURSE SEL"]
            require(s["cas_chimes"] == baseline["cas_chimes"] and s["cas_cautions"] == baseline["cas_cautions"]
                    and s["cas_advisories"] == int(warning) and s["cas_unacked"] == int(warning and not seen)
                    and s["cas_softkey"] == (cas.ADVISORY if warning and not seen else 0)
                    and s["cas_window"] == s["pfd_overlay"] == (name == "alerts")
                    and advisory == ([("COURSE SEL", cas.ADVISORY, seen)] if warning else []),
                    name+" course advisory "+str(cas.lines(s)))
        b = pair["before"]
        summary[name] = [b["obs"], b["track"], b["hsi_dots"], b["cas_advisories"]]
    require(shots["stable"]["before"]["time"]-shots["selected"]["after"]["time"] >= 5.9
            and log["tuned"] == "SXC" and not log["after"]["pfd_overlay"]
            and all(abs(log["after"][k]-log["initial"][k]) < .01 for k in ("freq", "crs", "source", "gcu")),
            "Armed interval or radio restoration")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--geometry", choices=COURSES, required=True)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, first="x") or args.version != 139:
        p.error("Use a separate 1.39X or later systems trial")
    if args.verify and args.acf.split("/")[-2] < "r139y":
        p.error("COURSE SEL requires 1.39Y or later")
    hidden(args)
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, geometry=args.geometry, status="incomplete",
               trace=[], commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"vor.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                lvl.run(api, args, log, Vor, KEYS, assess)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
