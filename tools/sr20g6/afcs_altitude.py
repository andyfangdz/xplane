"""Coupled climb and descent away from the bug on a hidden offshore entry.

Requires systems_entry.py. Only set the altitude bug and use normal X1000
controls. Keep power, trim and servo engagement with the simulator. Restore
the original settings with the director off and the simulation paused.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_level as lvl
from backup_card import require
import cas_card as cas
from sensor_labels import frame_at
import toga_card as toga
import trial as t

LABEL = "ALTITUDE SEL"
FIELDS = ("cas_advisories", "cas_chimes", "cas_unacked", "cas_window", "cas_softkey")


def selected(s):
    return [k for k in cas.lines(s) if k[0] == LABEL]


class Direction(lvl.Level):
    extra_refs = {k: cas.REFS[k] for k in FIELDS}
    panel_guards = tuple(k for k in lvl.ga.GUARDS if k != "pfd_overlay")

    def read(self, name, paused=False):
        s = super().read(name, paused)
        require(s["pfd_overlay"] in (0, 1) and not s["cas_practice"]
                and s["heading_mode"] == 1 and s["servos"] and s["flight_director_mode"] == 2
                and abs(s["bank"]) < 8 and abs(s["fpm"]) < 1190,
                name+" unexpected page or AP state")
        baseline = self.log.get("baseline")
        require(s["cas_warnings"] == 0 and all(k in ("PITOT HEAT REQD", LABEL) for k, _, _ in cas.lines(s))
                and (baseline is None or (s["cas_cautions"] == baseline["cas_cautions"]
                                          and s["cas_chimes"] == baseline["cas_chimes"])),
                name+" additional alert")
        return s

    def page(self, opened):
        for _ in range(4):
            s = self.read("alerts")
            if not s["cas_unacked"] and s["cas_window"] == opened and s["pfd_overlay"] == opened:
                return
            require(s["cas_window"] == s["pfd_overlay"], "Interrupted Alerts window")
            a.key(self.api, self.log, cas.SOFTKEY, wait=.39)
        raise RuntimeError("Unexpected Alerts softkey response")

    def bug(self, target):
        current = self.read("preselect")["altitude_dial_ft"]
        require(abs(current-self.log.get("alt_bug", self.initial["altitude_dial_ft"])) < .1,
                "Altitude dial changed outside the test")
        self.log["alt_bug"] = target
        self.api.set_dataref(toga.DIAL, target)
        s = self.watch("preselect", .35)
        require(abs(s["altitude_dial_ft"]-target) < .1, "Altitude dial did not settle")

    def fly(self):
        sign = 1 if self.args.direction == "climb" else -1
        toward, away = 6000.+sign*1000., 6000.-sign*1000.
        t.pause(self.api, False, 10)
        try:
            # Cold offshore entries can cross the 15 s PITOT HEAT REQD
            # timer during the first leg. Let it run in HDG/ALT and
            # acknowledge it separately, before measuring the VS advisory.
            settled = self.until("stabilize", lambda r: r["time"] >= 17., 19.)
            require(a.heading_alt(settled) and not selected(settled), "Unexpected entry")
            self.page(False)
            self.log["baseline"] = self.read("baseline")
            self.bug(toward)
            a.key(self.api, self.log, lvl.slow.VS, duration=.13, wait=.26)
            for _ in range(10):
                s = self.read("command")
                require(s["vertical_mode"] == 4 and s["vvi_status"] == 2
                        and s["altitude_hold_armed"] == 1, "VS/ALTS required")
                delta = sign*500.-s["vvi_dial_fpm"]
                if abs(delta) < 45.:
                    break
                a.key(self.api, self.log, toga.NUDGE["up" if delta > 0 else "down"], duration=.14, wait=.22)
            else:
                raise RuntimeError("Could not select the rate")
            self.until("establish", lambda r: 305 < sign*r["fpm"] < 790, 12.)
            self.photograph("toward")
            self.bug(away)
            self.watch("away", .5)
            self.photograph("away")
            if selected(self.read("indication")):
                self.page(True)
                self.watch("opened", .44)
                self.photograph("alerts")
                self.page(False)
            self.bug(toward)
            self.watch("corrected", .65)
            self.photograph("corrected")
        finally:
            if (self.api.get_scalar(self.extra_refs["cas_window"])
                    and self.api.get_scalar(lvl.REFS["pfd_overlay"]) == 1
                    and not self.api.get_scalar(self.extra_refs["cas_unacked"])):
                a.key(self.api, self.log, cas.SOFTKEY)


def assess(log, folder):
    sign = 1 if log["direction"] == "climb" else -1
    shots = log["captures"]
    require(set(shots) == {"toward", "away", "alerts", "corrected"}, "Missing ALTITUDE SEL frame")
    records = {}
    for k, shot in shots.items():
        here = k in ("away", "alerts")
        seen = k == "alerts"
        frame = frame_at(folder, log, k)
        require(lvl.air.ap_pixels(frame)["ap"], k+" pilot AP indication")
        for s in (shot["before"], shot["after"]):
            require(s["paused"] and s["cas_window"] == s["pfd_overlay"] == seen
                    and s["servos"] and s["flight_director_mode"] == 2 and s["vertical_mode"] == 4
                    and s["vvi_status"] == 2 and s["altitude_hold_armed"] == 1
                    and s["cas_chimes"] == log.get("baseline", log["initial"])["cas_chimes"], k+" mode state")
            require(abs(s["vvi_dial_fpm"]-sign*500.) < 45 and 250 < s["fpm"]*sign < 815
                    and abs(s["altitude_dial_ft"]-6000.-sign*(-1000. if here else 1000.)) < .1,
                    k+" command changed")
            require(selected(s) == ([(LABEL, cas.ADVISORY, seen)] if here else [])
                    and s["cas_advisories"] == int(here) and s["cas_unacked"] == int(k == "away"),
                    k+" incorrect advisory "+str(cas.lines(s)))
        s = shot["before"]
        records[k] = [s["altitude_dial_ft"], s["vvi_dial_fpm"], s["fpm"], s["cas_advisories"]]
    require(not log["after"]["pfd_overlay"] and not log["after"]["cas_window"], "Alerts still open")
    return records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--direction", choices=("climb", "descent"), required=True)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, first="u") or args.version != 139:
        p.error("Use a separate 1.39U or later systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, direction=args.direction, status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"altitude.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                lvl.run(api, args, log, Direction, (cas.SOFTKEY,), assess)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
