"""Observe FLC or HDG pressed after ground TO selection in K or V.

Parked exercise with engine idling and wheels braked, one button per
fresh scene. Keep the director uncoupled. Record the native PFD and
whether the initial mode on that axis stayed active.
"""
import argparse
from itertools import groupby
import json
import math
from pathlib import Path
import time

import toga_card as g
import trial as t


BUTTONS = {k: "sim/GPS/g1000n1_"+k for k in ("flc", "hdg")}
TRIALS = {f"Aircraft/SR20 G6 Field Trials/r138{c}/SR20_G6.acf" for c in "kv"}
REFS = g.REFS | dict(bug_kias=t.REFS["bug_kias"], speed_status=t.REFS["speed_status"],
                     heading_bug=g.a.REFS["heading_dial_deg_mag_pilot"])
FIELDS = ("vertical", "lateral", "flight_director_mode", "heading_mode", "vertical_mode",
          "pitch_status", "heading_status", "speed_status", "altitude_hold_armed", "target",
          "heading_bug", "bug_kias")


def verify(row, paused=False):
    g.guard(row, True, paused)
    if not all(math.isfinite(row[k]) for k in REFS):
        raise ValueError("Incomplete button reading")


def response(button, before, after):
    if button not in BUTTONS or (before["vertical"], before["lateral"]) != (2, 2):
        raise ValueError("Need active vertical and lateral TO/GA")
    if any(s["flight_director_mode"] != 1 or s["servos"] for s in (before, after)):
        raise ValueError("Director not uncoupled")
    key, mode = ("speed_status", "vertical") if button == "flc" else ("heading_status", "lateral")
    if before[key] or after[key] not in (0, 1, 2):
        raise ValueError("Unexpected initial or final button state")
    if after[key] == 2 and after[mode] == 0:
        return "active_immediately"
    if after[key] == 1 and after[mode] == 2:
        return "armed_with_toga"
    if after[key] == 0 and after[mode] == 2:
        return "no_arm_indication"
    return "other"


def review(log, folder):
    button, first, last = log["button"], log["initial"], log["after"]
    if (button not in BUTTONS or log["version"] != 138 or log["acf"] not in TRIALS
            or log["request"] != g.e.scene(log["acf"], True) or log["sources"] != g.hashes()
            or log["script_sha256"] != g.sha(__file__) or log["cleanup_errors"] or log["refs"] != REFS
            or log["commands"] != [g.OFF, g.TOGA, BUTTONS[button], g.POP, g.POP, g.OFF]):
        raise ValueError("Unexpected mode test or input")
    verify(first)
    g.setup(first, True)
    verify(last, True)
    if (last["flight_director_mode"] or last["source"] != first["source"]
            or abs(last["altitude_dial_ft"]-first["altitude_dial_ft"]) > 1.):
        raise ValueError("Mode or altitude not restored")
    if set(log["captures"]) != {"director"} or g.sha(folder/"director.png") != log["captures"]["director"]["sha256"]:
        raise ValueError("Missing or changed capture")
    groups = [(k, list(v)) for k, v in groupby(log["trace"], lambda s: s["phase"])]
    if [k for k, _ in groups] != list(g.PERIODS):
        raise ValueError("Missing observation")
    data = {}
    for phase, rows in groups:
        for r in rows:
            verify(r)
            if r["altitude_dial_ft"] != 3000:
                raise ValueError("Altitude dial changed")
        duration = rows[-1]["time"]-rows[0]["time"]
        if (not g.PERIODS[phase] <= duration < g.PERIODS[phase]+.32
                or any(not 0 < b["time"]-a["time"] <= .32 for a, b in zip(rows, rows[1:]))):
            raise ValueError("Time gap")
        end = [r for r in rows if rows[-1]["time"]-r["time"] <= .5]
        if (len(end) < 4 or any(r[k] != rows[-1][k] for r in end for k in FIELDS)):
            raise ValueError("Indications did not settle")
        data[phase] = {k: rows[-1][k] for k in (*FIELDS, "servos")}
    if data["prepared"]["flight_director_mode"] or len(log["bracket"]) != 2:
        raise ValueError("Unexpected initial state or capture")
    for bracket in log["bracket"]:
        verify(bracket, True)
        if any(bracket[k] != data["adjusted"][k] for k in FIELDS):
            raise ValueError("Mode changed during capture")
    return dict(button=button, indication=response(button, data["selected"], data["adjusted"]),
                phases=data, target_after_off=last["target"])


class Parked(g.Probe):
    def read(self, paused=False):
        raw = self.api.get_batch(REFS.values())
        s = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in REFS.items()}
        verify(s, paused)
        return s

    def run(self):
        api, log = self.api, self.log
        if self.args.acf not in TRIALS or not self.ground:
            raise ValueError("Not a ground director trial")
        t.load(api, self.args, log)
        # The shared loader records its own acquisition channels in refs.
        log["load_refs"] = log["refs"]
        log["refs"] = dict(REFS)
        self.card.verify()
        api.require_datarefs(REFS.values())
        if api.get_scalar(t.PAUSED) != 1 or any(c not in api.commands for c in
                (g.OFF, g.TOGA, BUTTONS[self.args.button], g.POP, g.capture.SHOT)):
            raise RuntimeError("Expected a paused trial with panel commands")
        first = None
        try:
            api.set_dataref(g.BRAKE, 1.)
            api.set_dataref(t.THROTTLE, 0.)
            t.pause(api, False)
            time.sleep(7.)
            first = log["initial"] = self.read()
            g.setup(first, True)
            self.card.verify()
            api.set_dataref(g.DIAL, 3000.)
            self.key(g.OFF)
            time.sleep(.35)
            before = self.observe("prepared")
            if before["flight_director_mode"] or before["altitude_dial_ft"] != 3000:
                raise RuntimeError("Could not prepare the flight director")
            self.key(g.TOGA)
            armed = self.observe("selected")
            if (armed["vertical"], armed["lateral"], armed["flight_director_mode"]) != (2, 2, 1):
                raise RuntimeError("TO/GA was not active")
            self.key(BUTTONS[self.args.button])
            self.observe("adjusted")
            self.capture()
        finally:
            errors = log["cleanup_errors"] = []
            if first is not None:
                try:
                    self.key(g.OFF)
                    time.sleep(.35)
                except Exception as exc:
                    errors.append(repr(exc))
                try:
                    self.card.verify()
                    api.set_dataref(g.DIAL, first["altitude_dial_ft"])
                    time.sleep(.25)
                except Exception as exc:
                    errors.append(repr(exc))
            t.pause(api, True)
            log["after"] = self.read(True)
            if errors:
                raise RuntimeError("Director cleanup failed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("button", choices=BUTTONS)
    p.add_argument("--version", type=int, choices=(138,), required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", choices=sorted(TRIALS), required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shots", type=Path, required=True)
    args = p.parse_args()
    if not args.shots.is_dir():
        p.error("Need the session screenshot directory")
    args.baseline = False
    args.mode = "ground"
    args.out.mkdir(parents=True)
    log = dict(button=args.button, version=138, acf=args.acf, status="incomplete", captures={},
               request=g.e.scene(args.acf, True), refs=REFS, sources=g.hashes(),
               script_sha256=g.sha(__file__), commands=[], trace=[])
    with (args.out/"director-button.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=35, workers=18) as api:
                Parked(api, args, log).run()
            log["result"] = review(log, args.out)
            log["status"] = "observations_only"
            print(log["result"])
        except Exception as exc:
            log.update(error=repr(exc), status="rejected")
            raise
        finally:
            json.dump(log, stream, allow_nan=False)


if __name__ == "__main__":
    main()
