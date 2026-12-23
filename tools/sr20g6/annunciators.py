"""AUX – System Status annunciator test on the parked, hidden SR20 trial.

Requires idle.py. Use only native MFD controls and record the 14 controller
lamps. Do not touch flight controls, failures, frequencies, dimmers or AP.
The simulator runs with --no_sound. Count requests separately from playback.
"""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import time

from afcs_esp import hidden
import afcs_ground as ground
import backup_card as b
from backup_card import require
from gdu_pages import KNOBS
import lifecycle
from sensor_labels import frame_at
import trial as t

STATUS = "AUX - SYSTEM STATUS"
MAP = "NAV - DEFAULT NAV"
KEY = b.key(3, 9)
GCU = ("xpdr", "com", "nav", "crs")
LAMPS = (*ground.LIGHTS, *("gcu_"+k for k in GCU))
RADIOS = {name: "sim/cockpit2/radios/actuators/"+name for name in (
    *(k+"_"+bank+"frequency_hz"+("_833" if k.startswith("com") else "")
      for k in ("com1", "com2", "nav1", "nav2") for bank in ("", "standby_")),
    "transponder_code", "transponder_mode")}
REFS = {**ground.REFS, "gcu": "sim/cockpit/g1000/gcu478_input_sel",
        "ap": "sim/cockpit/autopilot/autopilot_state",
        **RADIOS, **{"lamp_gcu_"+key: "laminar/sr22/annunciators/"+key for key in GCU},
        **{key: t.MOD+key for key in ("ann_test", "ann_test_chimes", "ann_test_played",
                                       "cas_chimes", "cas_warnings", "afcs_pft_state")}}


class Lamps(b.Displays):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update(REFS)
        api.require_datarefs([*REFS.values(), ground.BRIGHTNESS])
        require(all(k in api.commands for k in (*KNOBS.values(), KEY)), "MFD keys unavailable")

    def read(self, label):
        s = super().read(label)
        s["brightness"] = self.api.get_raw(ground.BRIGHTNESS)[4]
        require(not any(s[k] for k in (*ground.GUARDS, *ground.CLEAN)) and s["view"] == 1026
                and s["aircraft_match"] and s["brake"] >= .97 and abs(s["throttle"]) < .02
                and s["mode"] == 0 and not any(s["backup"]) and (s["paused"] or s["active"]),
                label+" requires a stationary, healthy aircraft")
        return s

    def turn(self, ring):
        self.command(KNOBS[ring], .28)
        s = self.read(ring)
        require(s["overlay"] == 0 and not s["pilot_overlay"], "Another page is open")
        return s["page2"]

    def record(self, label):
        state = self.shot(label)
        shot = self.log["captures"][label]
        shot.update(before=state, after=self.read(label+"_after"))

    def operate(self):
        require(self.normal()["page2"] == MAP, "Expected navigation map")
        self.wait("controller", lambda s: s["afcs_pft_state"] == 4 and s["keypads_powered"], 22)
        require(self.turn("outer_up").startswith("WPT") and self.turn("outer_up").startswith("AUX"),
                "Unexpected MFD group order")
        for _ in range(7):
            if self.read("position")["page2"] == STATUS:
                break
            require(self.turn("inner_up").startswith("AUX"), "Left AUX group")
        require(self.read("selected")["page2"] == STATUS, "Missing System Status page")
        time.sleep(2.4)
        self.record("before")
        base = self.log["captures"]["before"]["after"]
        self.command(KEY, .25)
        self.wait("start", lambda s: s["ann_test"] and s["ann_test_chimes"] > base["ann_test_chimes"])
        self.record("test")
        self.wait("repeat", lambda s: s["ann_test_chimes"] >= base["ann_test_chimes"]+3, 7)
        self.command(KEY)
        self.record("cancel")
        count = self.read("quiet")["ann_test_chimes"]
        end = self.read("begin_quiet")["seconds"]+1.35
        require(self.wait("quiet", lambda s: s["seconds"] >= end)["ann_test_chimes"] == count,
                "Test chimes continued")
        self.command(KEY)
        self.wait("restart", lambda s: s["ann_test"] and s["ann_test_chimes"] > count)
        require(self.turn("inner_down") == "AUX - SYSTEM SETUP", "Expected adjacent setup page")
        self.wait("leave", lambda s: not s["ann_test"])
        self.record("left")
        require(self.turn("inner_up") == STATUS, "Re-entry failed")
        self.record("returned")


def pixels(frame):
    require(frame.size == (1296, 759), "Unexpected MFD resolution")
    rgb = frame.convert("RGB")

    def count(rect, ok):
        return sum(n for n, pixel in rgb.crop(rect).getcolors(65536) if ok(*pixel))

    def cyan(r, g, blue):
        return min(g, blue) >= 125 and r < min(g, blue)*.55

    def white(r, g, blue):
        return min(r, g, blue) > 135

    return dict(key=count((809, 664, 879, 679), white),
                label=count((754, 144, 830, 163), white),
                overlap=count((754, 144, 830, 163), cyan),
                aircraft=count((900, 144, 1087, 163), cyan),
                software=count((998, 166, 1087, 186), cyan),
                units=count((480, 160, 511, 592), lambda r, g, b: g > 125 and max(r, b) < g*.5))


def assess(log, folder):
    photos = log["captures"]
    base = photos["before"]["before"]
    first = base["ann_test_chimes"]
    rows = log["observations"]
    samples = rows[rows.index(base):]
    for s in samples:
        require(all(s[k] == base[k] for k in ("ap", "flight_director_mode", "gcu", "afcs_pft_state",
                                               "cas_chimes", "cas_practice", "ann_test_played", *RADIOS)),
                s["label"]+" changed AP, keypad, radios or real alerts")
        require(s["keypads_powered"] and s["brightness"] > .005 and not s["cas_warnings"],
                s["label"]+" lamp supply or real warning")
    stats = {}
    for name in ("before", "test", "cancel", "left", "returned"):
        on = name == "test"
        for state in (photos[name]["before"], photos[name]["after"]):
            require(state["ann_test"] == int(on)
                    and state["page2"] == ("AUX - SYSTEM SETUP" if name == "left" else STATUS),
                    name+" wrong page or test state")
            for key in LAMPS:
                lamp = "lamp_"+key
                expected = state["brightness"] if on else base[lamp]/base["brightness"]*state["brightness"]
                require(abs(state[lamp]-expected) < .025, f"{name} {key} did not follow brightness")
        if name != "left":
            marks = stats[name] = pixels(frame_at(folder, log, name))
            require(marks["label"] > 50 and marks["overlap"] <= 4 and marks["aircraft"] > 100
                    and marks["software"] > 50 and marks["units"] > 60, f"{name} status rows {marks}")
            require(marks["key"] > 750 if on else 35 < marks["key"] < 500, f"{name} key {marks}")
    require(sum(base["lamp_"+key] > .005 for key in LAMPS) < len(LAMPS)
            and photos["cancel"]["before"]["ann_test_chimes"] >= first+3
            and not log["after"]["ann_test"] and log["after"]["page2"] == MAP,
            "Missing test or restoration")
    return dict(requests=log["after"]["ann_test_chimes"]-first, pixels=stats)


def run(api, args, log):
    c = Lamps(api, args, log)
    initial = c.read("initial")
    require(initial["paused"] and not initial["ann_test"], "Already testing")
    try:
        t.pause(api, False, 10)
        c.normal()
        with c.window(b.MULTI):
            try:
                c.operate()
            finally:
                lifecycle.verify_aircraft(api, args.acf)
                current = c.read("cleanup")
                if current["ann_test"] and current["page2"] == STATUS and current["overlay"] == 0:
                    c.command(KEY)
                for _ in range(6):
                    if c.read("map")["page2"] == MAP:
                        break
                    c.turn("outer_down")
    finally:
        t.pause(api, True, 10)
        lifecycle.verify_aircraft(api, args.acf)
        last = log["after"] = c.read("restored")
        require(last["paused"] and last["page2"] == MAP and not last["ann_test"], "Status trial cleanup")
    if args.verify:
        log["result"] = assess(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    args.messages = False
    if not t.field_trial(args.acf, 139, first="x") or args.version != 139:
        p.error("Use a separate 1.39X or later systems trial")
    hidden(args)
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", observations=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"annunciators.json").open("x", encoding="utf8") as out:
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
