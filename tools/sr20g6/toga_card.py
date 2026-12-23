"""Check the native power-lever TO/GA button in a disposable 1.38 trial.

On the ground reload the parked test at idle. In the air require a paused
offshore 6,000 ft cruise in HDG/ALT from trial.py. This is a mode probe,
not a missed approach. Leave paused with servos and director off. Reload
before any further flight. Never write a mode, pitch command or override.
"""
import argparse
import hashlib
from itertools import groupby
import json
import math
from pathlib import Path
import re
from statistics import median
import sys
import time

import afcs_card as a
import capture
import electrical_card as e
import trial as t

TOGA = a.AP+"take_off_go_around"
OFF = a.AP+"servos_fdir_off"
POP = "sim/GPS/g1000n1_popup"
NUDGE = {key: "sim/GPS/g1000n1_nose_"+key for key in ("up", "down")}
BRAKE = "sim/cockpit2/controls/parking_brake_ratio"
DIAL = a.REFS["altitude_dial_ft"]
CASES = ("ground", "manual", "engaged")
REFS = {k: a.REFS[k] for k in (
    "time", "paused", "altitude_dial_ft", "pa_ft", "pitch", "bank", "fpm", "kias",
    "throttle", "servos", "running", "heading_mode", "heading_status", "vertical_mode",
    "active", "enabled", "version", "aircraft_match", "avionics", "autopilot_has_power",
    "flight_director_mode", "flight_director_pitch_deg", "flight_director_roll_deg",
    "view", "external", "on_ground", "replay", "path_override", "latitude", "longitude",
    "pitch_status", "alt_status", "altitude_hold_armed", "autopilot_disconnect", "disconnect_light",
    "flaps", "gpu", "glideslope_status", "approach_status", "source",
    *("override_"+k for k in a.OVERRIDES))}
REFS.update(target=t.AP+"TOGA_pitch_deg", lateral=t.AP+"TOGA_lateral_status", vertical=t.AP+"TOGA_status",
            height="sim/cockpit2/gauges/indicators/altitude_ft_pilot", brake=BRAKE, gs=t.POS+"groundspeed")
OUTPUTS = ("target", "lateral", "vertical", "flight_director_mode", "servos", "heading_mode",
           "vertical_mode", "pitch_status", "alt_status", "altitude_hold_armed",
           "flight_director_pitch_deg", "flight_director_roll_deg", "pitch", "bank", "height")
PERIODS = {"prepared": .8, "selected": 3., "adjusted": 1.5}


def valid(acf):
    return bool(re.fullmatch(r"Aircraft/SR20 G6 Field Trials/r138[k-tuvwxyz]/SR20_G6\.acf", acf))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hashes():
    return {Path(f).name: sha(f) for f in (__file__, t.__file__, a.__file__, e.__file__, capture.__file__)}


def guard(r, ground, paused):
    if (not all(math.isfinite(r[k]) for k in REFS)
            or r["version"] != 138 or r["aircraft_match"] != 1 or r["enabled"] != 1
            or not (r["running"] and r["avionics"] and r["autopilot_has_power"])
            or (not paused and not r["active"]) or r["on_ground"] != ground or r["paused"] != paused
            or r["gpu"] or r["path_override"] or r["replay"] or r["external"] or r["view"] != 1026
            or any(r["override_"+k] for k in a.OVERRIDES)):
        raise ValueError("Unexpected aircraft, power, view, pause or ownership")
    if ground:
        if (r["servos"] or abs(r["gs"]) > .25 or r["brake"] < .97 or abs(r["throttle"]) > .02):
            raise ValueError("Expected parked idle with brake set and servos off")
    elif (not 5550 < r["pa_ft"] < 6450 or not 105 < r["kias"] < 157 or abs(r["bank"]) >= 20
          or abs(r["pitch"]) >= 12 or abs(r["fpm"]) >= 1400 or abs(r["flaps"]) > .01
          or abs(r["latitude"]-32) > 1 or abs(r["longitude"]+121) > 1):
        raise ValueError("Outside the offshore observation area")


def setup(first, ground):
    if first["approach_status"] or first["glideslope_status"] or first["lateral"] or first["vertical"]:
        raise ValueError("Approach or TO/GA already selected")
    if not ground and (not a.heading_alt(first) or abs(first["height"]-6000.) > 100.
                       or abs(first["bank"]) > 3. or abs(first["fpm"]) > 250):
        raise ValueError("Need paused offshore HDG/ALT at 6,000 ft")


def score(log, folder):
    mode = log["mode"]
    ground = mode == "ground"
    if (mode not in CASES or not valid(log["acf"]) or log["version"] != 138
            or log["status"] != "observations_only" or log.get("error") or log["cleanup_errors"]
            or log["sources"] != hashes() or log["refs"] != REFS or log["nudge"] not in NUDGE
            or log["selected_ft"] not in ((3000,) if ground else (6200, 7000))
            or (ground and log["request"] != e.scene(log["acf"], True))):
        raise ValueError("Unexpected trial or incomplete observation")
    first, last = log["initial"], log["after"]
    guard(first, ground, not ground)
    setup(first, ground)
    guard(last, ground, True)
    if (last["servos"] or last["flight_director_mode"] or last["source"] != first["source"]
            or abs(first["altitude_dial_ft"]-last["altitude_dial_ft"]) > 1.):
        raise ValueError("Failed cleanup")
    commands = ([OFF] if ground else [a.YOKE_DISCONNECT] if mode == "manual" else [])+[TOGA]
    if log["capture"]:
        commands += [POP, POP]
        if set(log["captures"]) != {"director"} or sha(folder/"director.png") != log["captures"]["director"]["sha256"]:
            raise ValueError("Missing or changed PFD capture")
        for r in log["bracket"]:
            guard(r, ground, True)
            if any(r[k] != log["trace_selected"][k] for k in ("vertical_mode", "heading_mode", "servos")):
                raise ValueError("Mode changed across capture")
        if len(log["bracket"]) != 2:
            raise ValueError("Capture was not bracketed")
    if log["commands"] != commands+[NUDGE[log["nudge"]], OFF]:
        raise ValueError("Unexpected command sequence")
    phases = [(k, list(g)) for k, g in groupby(log["trace"], lambda r: r["phase"])]
    if [k for k, _ in phases] != list(PERIODS):
        raise ValueError("Missing or repeated phase")
    report = {}
    for key, rows in phases:
        for r in rows:
            guard(r, ground, False)
            if abs(r["altitude_dial_ft"]-log["selected_ft"]) > 1.:
                raise ValueError("Selected altitude changed")
        duration = rows[-1]["time"]-rows[0]["time"]
        if (not PERIODS[key] <= duration < PERIODS[key]+.32
                or any(not 0. < right["time"]-left["time"] <= .32 for left, right in zip(rows, rows[1:]))):
            raise ValueError("Incomplete or discontinuous "+key)
        end = [r for r in rows if rows[-1]["time"]-r["time"] <= .6]
        if len(end) < 4:
            raise ValueError("Sparse observation")
        report[key] = {k: median(r[k] for r in end) for k in OUTPUTS}
    if log["trace_selected"] != phases[1][1][-1]:
        raise ValueError("Selection readback changed")
    before, held, adjusted = (report[k] for k in PERIODS)
    if (before["servos"] != (mode == "engaged") or before["vertical"] or before["lateral"]
            or mode == "engaged" and not all(a.heading_alt(r) for r in phases[0][1])):
        raise ValueError("Unexpected preselection")
    margin = log["selected_ft"]-before["height"]
    targets = [r for r in phases[1][1] if phases[1][1][-1]["time"]-r["time"] <= .6]
    checks = dict(
        pitch_setting=all(abs(r["target"]-7.) <= .05 for r in targets),
        lateral=all(r["lateral"] == 2 and r["heading_mode"] == 10 for r in targets),
        vertical=all(r["vertical"] == 2 and r["vertical_mode"] == 10 for r in targets),
        director=all(r["servos"] == 0 and r["flight_director_mode"] == 1 for r in targets),
        pitch_bar=all(abs(r["flight_director_pitch_deg"]-7.) <= .25 for r in targets),
        wings_level=all(abs(r["flight_director_roll_deg"]) <= .5 for r in targets),
        pitch_hold=adjusted["vertical_mode"] == 3 and adjusted["pitch_status"] == 2)
    if margin >= 400:
        checks["altitude_armed"] = held["altitude_hold_armed"] == 1
    return dict(report, above_ft=margin, checks=checks)


class Probe:
    def __init__(self, api, args, log):
        self.api, self.args, self.log = api, args, log
        self.ground = args.mode == "ground"
        self.card = e.Card(api, args, log)

    def read(self, paused=False):
        raw = self.api.get_batch(REFS.values())
        row = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in REFS.items()}
        guard(row, self.ground, paused)
        return row

    def key(self, command):
        self.card.verify()
        self.api.command(command, .18)
        self.log["commands"].append(command)

    def observe(self, key):
        start = None
        deadline = time.monotonic()+15
        while time.monotonic() < deadline:
            r = self.read()
            self.log["trace"].append(dict(r, phase=key))
            if start is None:
                start = r["time"]
            if r["time"]-start >= PERIODS[key]:
                return self.log["trace"][-1]
            time.sleep(.025)
        raise RuntimeError("Timed out in "+key)

    def capture(self):
        t.pause(self.api, True)
        self.key(POP)
        try:
            time.sleep(.7)
            self.log["bracket"] = [self.read(True)]
            capture.screenshot(self.api, self.args.shots, self.args.out, "director", self.log)
            self.log["bracket"].append(self.read(True))
        finally:
            self.key(POP)
            time.sleep(.4)
        t.pause(self.api, False)

    def run(self):
        api, log = self.api, self.log
        if self.ground:
            t.load(api, self.args, log)
        else:
            # trial.py paused the aircraft in a different process. This
            # connection has no dataref or command identifiers yet.
            api.refresh_catalogs()
            api.require_datarefs(["sim/aircraft/view/acf_relative_path"])
        log["refs"] = dict(REFS)
        self.card.verify()
        log["acf"] = self.args.acf
        api.require_datarefs(REFS.values())
        if api.get_scalar(t.PAUSED) != 1 or any(c not in api.commands for c in
                [a.YOKE_DISCONNECT, TOGA, POP, OFF, capture.SHOT, *NUDGE.values()]):
            raise RuntimeError("Expected a paused trial with native AFCS commands")
        if self.ground:
            api.set_dataref(BRAKE, 1.)
            api.set_dataref(t.THROTTLE, 0.)
        first = None
        try:
            if self.ground:
                t.pause(api, False)
                time.sleep(7.)
            first = log["initial"] = self.read(not self.ground)
            setup(first, self.ground)
            if not self.ground:
                t.pause(api, False)
            self.card.verify()
            api.set_dataref(DIAL, log["selected_ft"])
            if self.ground:
                self.key(OFF)
            elif self.args.mode == "manual":
                self.key(a.YOKE_DISCONNECT)
            time.sleep(.35)
            before = self.observe("prepared")
            if before["servos"] != (self.args.mode == "engaged"):
                raise RuntimeError("Unexpected engagement before selection")
            self.key(TOGA)
            log["trace_selected"] = self.observe("selected")
            if self.args.shots:
                self.capture()
            self.key(NUDGE[self.args.nudge])
            self.observe("adjusted")
        finally:
            errors = log["cleanup_errors"] = []
            if first is not None:
                try:
                    self.key(OFF)
                    time.sleep(.32)
                except Exception as exc:
                    errors.append(repr(exc))
                try:
                    self.card.verify()
                    api.set_dataref(DIAL, first["altitude_dial_ft"])
                    time.sleep(.3)
                except Exception as exc:
                    errors.append(repr(exc))
            t.pause(api, True)
            log["after"] = self.read(True)
            if errors:
                raise RuntimeError("Failed cleanup")


def main():
    if sys.argv[1:2] == ["review"]:
        for p in map(Path, sys.argv[2:]):
            log = json.loads(p.read_bytes())
            result = score(log, p.parent)
            if log["result"] != result:
                raise ValueError("Result changed")
            print(p.parent.name, result["checks"])
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=CASES)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, choices=(138,), required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--nudge", choices=NUDGE, required=True)
    p.add_argument("--selected", type=int, required=True)
    p.add_argument("--shots", type=Path)
    args = p.parse_args()
    if (not valid(args.acf) or args.selected not in ((3000,) if args.mode == "ground" else (6200, 7000))
            or args.shots and not args.shots.is_dir()):
        p.error("Use a separate 1.38 trial and valid test altitude")
    args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(mode=args.mode, version=args.version, acf=args.acf, status="incomplete", nudge=args.nudge,
               selected_ft=args.selected, capture=bool(args.shots), captures={}, sources=hashes(), commands=[], trace=[])
    if args.mode == "ground":
        log["request"] = e.scene(args.acf, True)
    with (args.out/"toga.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=35, workers=18) as api:
                Probe(api, args, log).run()
            log["status"] = "observations_only"
            log["result"] = score(log, args.out)
            print(log["result"]["checks"], flush=True)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
