"""Record ROL and NAV indications while flying away from a GPS leg.

Hidden 1.39W+ systems trial, fresh offshore systems_entry.py flight.
Use the native Direct-To controls on the test route and the heading bug.
Do not write the aircraft position, CDI, GPS, autopilot modes or servos.
The next entry reloads the test situation.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_level as lvl
from backup_card import require
import cas_card as cas
import trial as t

NAV = "sim/GPS/g1000n1_nav"
OBSERVE = {
    "track": "sim/cockpit2/gauges/indicators/ground_track_mag_pilot",
    "obs": "sim/cockpit2/radios/actuators/hsi_obs_deg_mag_pilot",
    "dtk": "sim/cockpit/radios/gps_obs_degm",
    "course": "sim/cockpit/radios/gps_course_degtm",
    "xtk": "sim/cockpit2/radios/indicators/gps_xtk",
    "gps_solution": t.MOD+"gps_solution",
    **{k: cas.REFS[k] for k in ("cas_advisories", "cas_chimes", "cas_unacked", "cas_window", "cas_softkey")},
}
KEYS = (NAV, a.wb.GCU+"fms", a.wb.GCU+"com", a.wb.e.CLEAR, a.wb.e.MFD_CMD+"direct", a.wb.e.MFD_CMD+"ent",
        *(a.wb.GCU+c for c in "KLAX"))


def delta(angle, ref):
    return (angle-ref+180.) % 360.-180.


class Course(lvl.Level):
    extra_refs = OBSERVE

    def read(self, name, paused=False):
        s = super().read(name, paused)
        require(s["source"] == 2 and s["gps_id"] in ("", "KLAX") and not s["gps_seq"]
                and s["gps_solution"] == 3 and s["servos"] and s["flight_director_mode"] == 2
                and s["vertical_mode"] == 6 and s["alt_status"] == 2 and abs(s["fpm"]) < 600
                and abs(s["pa_ft"]-6000.) < 90 and abs(s["latitude"]-32.) < 1
                and abs(s["longitude"]+121.) < 1 and not s["cas_warnings"], name+" outside GPS test")
        return s

    def show(self, name):
        self.photograph(name)
        row = self.log["captures"][name]["before"]
        print(name, *(f"{k}={row[k]:.2f}" for k in (
            "roll_status", "nav_status", "gpss_status", "hnav_armed", "dtk", "obs", "track",
            "xtk", "hsi_dots", "gps_dots", "hsi_flag")), flush=True)

    def fly(self):
        first = self.initial
        require(not first["gps_seq"] and first["source"] == 2 and first["gcu"] in (0, 2)
                and first["gps_id"] in ("", "KLAX"), "Unrelated GPS setup")
        t.pause(self.api, False, 10)
        self.watch("start", .6)
        if not first["gps_id"]:
            try:
                a.enter_route(self.api, self.log)
            finally:
                if self.api.get_scalar(a.wb.e.OVERLAY) == 2:
                    a.key(self.api, self.log, a.wb.e.CLEAR)
                if self.api.get_scalar(a.wb.MODE) != first["gcu"]:
                    a.key(self.api, self.log, a.wb.GCU+("com" if first["gcu"] == 2 else "fms"))
            require(self.api.get_scalar(a.wb.MODE) == first["gcu"]
                    and not self.api.get_scalar(a.wb.e.OVERLAY), "Keypad mode not restored")
        active = self.until("direct", lambda s: s["gps_id"] == "KLAX" and s["gps_has_dme"]
                            and 50 < s["gps_nm"] < 220 and s["hsi_flag"] in (1, 2), 6.)
        require(a.heading_alt(active) and abs(active["xtk"]) < .4, "No near-course Direct-To")
        self.show("direct")
        sign = 1 if self.args.side == "right" else -1
        origin = first[lvl.HDG]
        a.key(self.api, self.log, lvl.TURN[self.args.side], duration=.12, wait=.25)
        turn = self.log["turn"] = self.api.get_scalar(lvl.REFS[lvl.HDG])
        require(.7 <= sign*delta(turn, origin) <= 2.1, "Unexpected bug direction")
        for degrees in (8., 18., 32., 47., 65.):
            require(abs(delta(self.api.get_scalar(lvl.REFS[lvl.HDG]), turn)) < .1, "Heading set externally")
            turn = self.log["turn"] = (origin+sign*degrees) % 360.
            self.api.set_dataref(lvl.REFS[lvl.HDG], turn)
            self.watch("turn", .18)
        start = self.read("entry")
        off = self.until("offset", lambda s: (abs(s["xtk"]) > 2.2 or s["time"]-start["time"] > 78)
                         and abs(s["bank"]) < 3. and abs(delta(s["track"], turn)) < 6, 90)
        require(a.heading_alt(off) and abs(off["hsi_dots"]) > 1., "Insufficient lateral deviation")
        self.show("heading")
        a.key(self.api, self.log, lvl.HEADING, duration=.12, wait=.32)
        self.watch("roll", .7)
        self.show("roll")
        require(self.log["captures"]["roll"]["before"]["roll_status"] == 2, "Expected ROL")
        a.key(self.api, self.log, NAV, duration=.13, wait=.24)
        self.watch("select", .8)
        self.show("selected")
        self.watch("stable", 6.)
        self.show("stable")
        # Leave the lateral mode with the pilot. Never toggle HDG
        # if another selection has already put the AP into HDG.
        if self.read("change")["heading_mode"] != 1:
            a.key(self.api, self.log, lvl.HEADING, duration=.13, wait=.34)
        self.watch("changed", .9)
        self.show("changed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--side", choices=("left", "right"), required=True)
    args = p.parse_args()
    args.verify = False
    if not t.field_trial(args.acf, 139, first="w") or args.version != 139:
        p.error("Use a separate 1.39W or later systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, side=args.side, status="incomplete", trace=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"course.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                lvl.run(api, args, log, Course, KEYS)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
