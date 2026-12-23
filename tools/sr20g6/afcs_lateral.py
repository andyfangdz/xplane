"""Timed ROL and HDG advisories after a hidden offshore systems entry.

Select lateral modes with the G1000 keys and leave the aircraft in ALT.
Do not write a timer, change simulation rate or engage a servo. Let the
native clock reach each threshold. Require the message in the CAS list,
an acknowledged Alerts view, a silent transition and actual clearing.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_altitude as altitude
import afcs_card as a
from afcs_esp import hidden
import afcs_level as lvl
from backup_card import require
import cas_card as cas
from sensor_labels import frame_at
import trial as t

TESTS = {"roll": ("ROL MODE", 30., 0), "heading": ("HDG MODE", 600., 1)}
TIMER = "lateral_s"


def mode(s):
    state = s["heading_mode"], s["roll_status"], s["heading_status"]
    if state == (0, 2, 0):
        return "roll"
    return "heading" if state == (1, 0, 2) else None


def reminders(s):
    return [row for row in cas.lines(s) if row[0] in ("ROL MODE", "HDG MODE")]


class Monitor(altitude.Direction):
    extra_refs = {**altitude.Direction.extra_refs, TIMER: t.MOD+"afcs_lateral_time_s", **lvl.LEVEL_REFS}

    def read(self, name, paused=False):
        s = lvl.Level.read(self, name, paused)
        require(s["servos"] and s["flight_director_mode"] == 2 and not s["level"]
                and s["vertical_mode"] == 6 and s["alt_status"] == 2
                and abs(s["bank"]) < 10 and abs(s["fpm"]) < 300 and abs(s["pa_ft"]-6000) < 80
                and s["altitude_dial_ft"] == self.initial["altitude_dial_ft"]
                and abs(s["latitude"]-32) < 1 and abs(s["longitude"]+121) < 1,
                name+" outside HDG or ROL cruise")
        require(s["pfd_overlay"] in (0, 1) and not s["cas_practice"]
                and not s["cas_warnings"] and all(k in ("PITOT HEAT REQD", "ROL MODE", "HDG MODE")
                                                 for k, _, _ in cas.lines(s)), name+" other alerts")
        base = self.log.get("baseline")
        if base:
            require(s["cas_chimes"] == base["cas_chimes"] and s["cas_cautions"] == base["cas_cautions"],
                    "New tone or caution")
        return s

    def change(self):
        first = self.read("knob")
        previous = self.log.get("turn", self.initial[lvl.HDG])
        require(abs(first[lvl.HDG]-previous) < .1, "Heading bug set externally")
        a.key(self.api, self.log, lvl.TURN["right"], duration=.12, wait=.24)
        bug = self.log["turn"] = self.api.get_scalar(lvl.REFS[lvl.HDG])
        require(.75 < (bug-previous) % 360. < 2.1, "Unexpected heading detent")

    def fly(self):
        name, threshold, _ = TESTS[self.args.mode]
        t.pause(self.api, False, 10)
        try:
            self.until("stabilize", lambda r: r["time"] >= 17., 19.)
            self.page(False)
            base = self.log["baseline"] = self.read("baseline")
            require(a.heading_alt(base) and mode(base) == "heading" and 2. < base[TIMER] < 75.
                    and not reminders(base), "Expected fresh HDG")
            self.photograph("entry")
            start = self.read("key")["time"]
            if self.args.mode == "roll":
                a.key(self.api, self.log, lvl.HEADING, duration=.12, wait=.3)
            else:
                self.change()
            self.log["start"] = start
            self.watch("switched", .55)
            self.photograph("selected")
            self.hold(threshold-2.5, start)
            self.photograph("before")
            self.hold(threshold+.9, start)
            self.photograph("active")
            require(reminders(self.read("check")) == [(name, cas.ADVISORY, False)], "Expected "+name)
            self.page(True)
            self.watch("open", .5)
            self.photograph("alerts")
            self.page(False)
            self.watch("closed", 1.4)
            self.photograph("seen")
            if self.args.mode == "roll":
                a.key(self.api, self.log, lvl.HEADING, duration=.12, wait=.3)
            else:
                self.change()
            self.watch("clear", .8)
            self.photograph("cleared")
        finally:
            if (self.api.get_scalar(self.extra_refs["cas_window"])
                    and self.api.get_scalar(lvl.REFS["pfd_overlay"]) == 1
                    and not self.api.get_scalar(self.extra_refs["cas_unacked"])):
                a.key(self.api, self.log, cas.SOFTKEY)

    def hold(self, duration, start):
        deadline = time.monotonic()+2.5*duration+10
        progress = 0
        while time.monotonic() < deadline:
            s = self.read("hold")
            elapsed = s["time"]-start
            require(mode(s) == self.args.mode and abs(s[lvl.HDG]-self.log.get("turn", self.initial[lvl.HDG])) < .1,
                    "Mode or heading bug changed")
            if elapsed >= progress:
                print(self.args.mode, "seconds", round(elapsed, 2), "timer", round(s[TIMER], 2),
                      "alerts", cas.lines(s), flush=True)
                progress += 30
            if elapsed >= duration:
                return
            time.sleep(.42 if duration-elapsed > 4 else .04)
        raise RuntimeError("Clock did not reach threshold")


def measure(rows, name, start):
    label, limit, _ = TESTS[name]
    require(rows and all(mode(s) == name for s in rows), "Unstable guidance")
    times = [s["time"]-start for s in rows]
    require(all(0 <= b-a < 1.6 for a, b in zip(times, times[1:])), "Insufficient sampling")
    entered = None
    for elapsed, s in zip(times, rows):
        # Our time starts just before sending the button. The plugin
        # sees the changed selection on its next guidance frame.
        require(abs(s[TIMER]-min(elapsed, limit)) < .55, "Independent clock disagreement")
        if reminders(s):
            require(reminders(s) == [(label, cas.ADVISORY, False)] and s["cas_softkey"] == cas.ADVISORY
                    and s["cas_unacked"] == 1 and abs(s[TIMER]-limit) < .01,
                    "Unexpected advisory, timing or acknowledgement")
            if entered is None:
                entered = elapsed
        else:
            require(entered is None and elapsed < limit+.45, "Message flickered or arrived late")
    require(entered is not None and limit-.15 <= entered < limit+.85, "Advisory timing")
    return entered


def assess(log, folder):
    shots = log["captures"]
    name, start = log["mode"], log["start"]
    label, limit, _ = TESTS[name]
    require(list(shots) == ["entry", "selected", "before", "active", "alerts", "seen", "cleared"],
            "Missing timed or acknowledgement frame")
    rows = [s for s in log["trace"] if s["phase"] in ("hold", "before_before", "before_after")]
    onset = measure(rows, name, start)
    for key, item in shots.items():
        frame = frame_at(folder, log, key)
        p = lvl.air.ap_pixels(frame)
        require(p["ap"] and p["green"] > 54 and p["red"] < 12, key+" AP cell")
        active = key in ("active", "alerts", "seen")
        seen = key in ("alerts", "seen")
        opened = key == "alerts"
        for s in (item["before"], item["after"]):
            selection = "heading" if key in ("entry", "cleared") else name
            require(mode(s) == selection and s["paused"] and s["servos"] and s["vertical_mode"] == 6
                    and s["key_hdg"] == int(selection == "heading") and s["key_alt"]
                    and not s["key_lvl"] and s["cas_window"] == s["pfd_overlay"] == opened
                    and s["cas_chimes"] == log["baseline"]["cas_chimes"], key+" AP, lamp or window state")
            require(s["cas_advisories"] == int(active) and s["cas_unacked"] == int(active and not seen)
                    and reminders(s) == ([(label, cas.ADVISORY, seen)] if active else []),
                    key+" advisory readback")
            require(not active or abs(s[TIMER]-limit) < .01, key+" timer")
            require(key not in ("selected", "cleared") or s[TIMER] < 2.3, key+" timer did not reset")
        require(item["before"][TIMER] == item["after"][TIMER], "Timer advanced while paused")
    require(not log["after"]["pfd_overlay"] and not log["after"]["cas_window"], "Alerts still open")
    return dict(advisory=label, indicated_s=limit, observed_after_s=onset,
                samples=len(rows), bug=shots["active"]["before"][lvl.HDG],
                cleared=shots["cleared"]["before"][lvl.HDG])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--mode", choices=tuple(TESTS), required=True)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, first="w"):
        p.error("Use a separate 1.39W or later systems trial")
    hidden(args)
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, mode=args.mode, verify=args.verify,
               status="incomplete", trace=[], commands=[], captures={},
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"lateral.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                lvl.run(api, args, log, Monitor, (cas.SOFTKEY,), assess)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
