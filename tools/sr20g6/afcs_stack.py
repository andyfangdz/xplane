"""Check the last digit and outline of the live four-digit VS pointer.

Requires a fresh hidden systems_entry.py flight. Only use the altitude
preselector, G1000 VS controls and synthetic CAS messages. Never inject
a sensor fault or move a control surface. Return to a paused flight
with no practice messages, servos or director and with the dials restored.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_level as lvl
from backup_card import require
import cas_card as cas
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import toga_card as toga
import trial as t

STACK = ("FLAPS OVERSPEED", "PITOT HEAT FAIL", "TAKEOFF FLAPS", "STALL WARN FAIL",
         "AP/PFD DIF AHRS", "NO ADC MODES", "AP/PFD DIF ADC", "AP MISCOMPARE",
         "PFD FAN FAIL", "MFD FAN FAIL")
PRACTICE = cas.REFS["cas_practice"]
TARGET = -1100.


class Stack(lvl.Level):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.added = []

    def read(self, name, paused=False):
        s = a.sample(self.api, self.log, name)
        a.guard(s, self.args.version)
        lvl.ga.guard(s, paused)
        require(not any(s[k] for k in (*lvl.slow.AXES, "warning", "disc_held", "detector", "override_esp"))
                and s["feed"] > 0 and abs(s["pilot"]) < .01 and abs(s["roll_input"]) < .01
                and s["cas_practice"] == len(self.added) and s["servos"] and s["heading_mode"] == 1
                and s["vertical_mode"] in (4, 6) and s["flight_director_mode"] == 2
                and all(abs(s[k]-self.initial[k]) < .015 for k in ("flaps", "throttle", "mixture")),
                name+" unexpected aircraft state")
        return s

    def toggle(self, name, enabled):
        verify_aircraft(self.api, self.args.acf)
        require(self.api.get_scalar(t.PAUSED) and not self.api.get_scalar(lvl.REFS["replay"])
                and self.api.get_scalar(PRACTICE) == len(self.added), "Unowned practice state")
        require((name not in self.added) == enabled, "Duplicate practice toggle")
        self.api.set_dataref(PRACTICE, cas.number(name))
        if enabled:
            self.added.append(name)
        else:
            self.added.remove(name)
        require(self.api.get_scalar(PRACTICE) == len(self.added), "Practice count did not follow toggle")
        self.log["practice"].append([name, enabled])

    def fly(self):
        require(not self.initial["cas_practice"], "Practice already active")
        t.pause(self.api, False, 10)
        start = self.read("start")
        require(a.heading_alt(start), "Fresh HDG ALT required")
        self.api.set_dataref(toga.DIAL, 5000.)
        a.key(self.api, self.log, lvl.slow.VS, duration=.13, wait=.24)
        for _ in range(14):
            s = self.read("select")
            require(s["vertical_mode"] == 4 and abs(s["altitude_dial_ft"]-5000.) < 1, "VS selection")
            delta = TARGET-s["vvi_dial_fpm"]
            if abs(delta) < .1:
                break
            a.key(self.api, self.log, toga.NUDGE["down" if delta < 0 else "up"], duration=.13, wait=.19)
        else:
            raise RuntimeError("Cannot set VS")
        self.until("descent", lambda s: -1290 < s["fpm"] < -1030, 12.)
        self.snap("clear")
        lines = cas.lines(self.log["captures"]["clear"]["after"])
        require(all(name == "PITOT HEAT REQD" for name, _, _ in lines), "Unexpected CAS before test")
        try:
            for name in STACK:
                self.toggle(name, True)
            t.pause(self.api, False, 10)
            self.watch("show", .6)
            self.snap("stack")
            t.pause(self.api, False, 10)
            self.watch("flash", .5)
            self.snap("alternate")
        finally:
            t.pause(self.api, True, 10)
            while self.added:
                self.toggle(self.added[-1], False)
        t.pause(self.api, False, 10)
        self.watch("remove", .45)
        self.snap("restored")


def pointer(frame):
    """The 1296 by 759 pilot popup. Find both horizontal edges around the VS."""
    require(frame.size == (1296, 759), "Wrong capture size")
    pixels = frame.convert("RGB").load()

    def white(x, y):
        p = pixels[x, y]
        return min(p) > 80 and max(p)-min(p) < 44

    def width(y):
        return sum(white(x, y) for x in range(929, 958))

    # When a border straddles two screen rows either row can be brighter.
    pairs = ((top, bottom) for top in range(339, 368) for bottom in range(top+15, top+18))
    top, bottom = max(pairs, key=lambda pair: sum(width(row) for row in pair))
    y = round((top+bottom)*.5)
    return dict(y=y, edges=[width(top), width(bottom)],
                edge=sum(white(967, j) for j in range(y-6, y+7)),
                final_digit=sum(white(i, j) for i in range(958, 966) for j in range(y-6, y+7)),
                border=max(range(959, 975), key=lambda x: sum(white(x, j) for j in range(323, 440))),
                border_length=max(sum(white(x, j) for j in range(323, 440)) for x in range(959, 975)))


def assess(log, folder):
    out = {}
    require(not log["initial"]["cas_practice"] and not log["after"]["cas_practice"]
            and log["practice"] == [[k, True] for k in STACK]+[[k, False] for k in reversed(STACK)],
            "Unexpected practice changes")
    for name in ("clear", "stack", "alternate", "restored"):
        busy = name in ("stack", "alternate")
        sample = log["captures"][name]
        for state in (sample["before"], sample["after"]):
            shown = cas.lines(state)
            labels = {label for label, _, _ in shown}
            expected = set(STACK) if busy else set()
            require(not cas.order_errors(shown) and len(shown) == len(labels)
                    and labels-{"PITOT HEAT REQD"} == expected and state["cas_practice"] == len(expected),
                    name+" unexpected alerts")
            require(state["paused"] and state["vertical_mode"] == 4 and state["servos"]
                    and abs(state["vvi_dial_fpm"]-TARGET) < .1 and -1400 < state["fpm"] <= -990,
                    name+" expected four-digit descent")
        obs = out[name] = pointer(frame_at(folder, log, name))
        require(min(obs["edges"]) >= 20 and obs["edge"] >= 10 and obs["final_digit"] >= 45,
                f"{name} VS pointer obscured {obs}")
        if busy:
            require(obs["border"] >= 969 and obs["border_length"] >= 95, f"Overlapping window {obs}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, first="w") or args.version != 139:
        p.error("Use a separate 1.39W or later systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", trace=[], commands=[], practice=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"stack.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                lvl.run(api, args, log, Stack, (), assess)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
