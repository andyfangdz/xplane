"""Observe ground TO/GA either side of the ALTS threshold, then native NAV.

Only at idle with the parking brake on, in a dedicated 1.38K or V
session. Observe whatever navigation source the freshly loaded scene
provides. Do not enter a flight plan, switch the CDI, or write AFCS modes.
"""
import argparse
from itertools import groupby
import json
import math
from pathlib import Path
import time

import toga_card as g
import trial as t

TRIALS = {f"Aircraft/SR20 G6 Field Trials/r138{c}/SR20_G6.acf" for c in "kv"}
DIALS = (500, 600)
NAV = "sim/GPS/g1000n1_nav"
NAV_KEYS = ("nav_status", "gpss_status", "hnav_armed")
GPS_KEYS = ("gps_flag", "gps_has_dme", "gps_nm", "gps_dots", "hsi_flag", "hsi_dots",
            "gps1_failed", "gps2_failed")
REFS = g.REFS | {k: g.a.REFS[k] for k in (*NAV_KEYS, *GPS_KEYS)}
STABLE = ("source", "vertical", "lateral", "flight_director_mode", "heading_mode",
          "vertical_mode", "altitude_hold_armed", "target", "altitude_dial_ft", *NAV_KEYS)


def guard(row, paused=False):
    g.guard(row, True, paused)
    if (not all(math.isfinite(row[k]) for k in REFS)
            or any(row[k] not in (0, 1, 2) for k in ("nav_status", "gpss_status"))
            or row["hnav_armed"] not in (0, 1) or row["altitude_hold_armed"] not in (0, 1)):
        raise ValueError("Missing or inconsistent mode data")


def guidance(s):
    """Do the status channels identify a usable GPS source in this scene?"""
    return (s["source"] == 2 and s["gps_flag"] in (1, 2) and s["gps_has_dme"] == 1
            and s["gps_nm"] > 0 and s["hsi_flag"] in (1, 2)
            and 6 not in (s["gps1_failed"], s["gps2_failed"]))


def classify(s):
    armed = 1 in (s["nav_status"], s["gpss_status"]) or s["hnav_armed"] == 1
    active = 2 in (s["nav_status"], s["gpss_status"])
    if s["flight_director_mode"] != 1 or s["vertical"] != 2:
        return "director_or_pitch_changed"
    if s["lateral"] == 2 and not active:
        return "armed_with_toga" if armed else "no_arm_indication"
    if s["lateral"] == 0 and active:
        return "active_immediately"
    return "other"


def settled(phase, rows, selected):
    duration = rows[-1]["time"]-rows[0]["time"]
    if (not g.PERIODS[phase] <= duration <= g.PERIODS[phase]+.32
            or any(not 0 < b["time"]-a["time"] <= .32 for a, b in zip(rows, rows[1:]))):
        raise ValueError("Invalid observation interval")
    for r in rows:
        guard(r)
        if r["altitude_dial_ft"] != selected or not 150. <= r["height"] <= 195.:
            raise ValueError("Unexpected PFD or selected altitude")
    stable = [r for r in rows if rows[-1]["time"]-r["time"] <= .5]
    if len(stable) < 4 or any(r[k] != rows[-1][k] for r in stable for k in STABLE):
        raise ValueError("Modes did not settle")
    return {k: rows[-1][k] for k in (*STABLE, *GPS_KEYS, "height")}


def review(d, folder):
    first, last, selected = d["initial"], d["after"], d["selected_ft"]
    if (d["version"] != 138 or d["acf"] not in TRIALS or selected not in DIALS or d.get("error")
            or d["request"] != g.e.scene(d["acf"], True) or d["refs"] != REFS
            or d["sources"] != g.hashes() or d["script_sha256"] != g.sha(__file__)
            or d["cleanup_errors"] or d["commands"] != [g.OFF, g.TOGA, NAV, g.POP, g.POP, g.OFF]):
        raise ValueError("Unexpected inputs or cleanup")
    guard(first)
    g.setup(first, True)
    guard(last, True)
    if (last["flight_director_mode"] or last["vertical"] or last["lateral"]
            or abs(first["altitude_dial_ft"]-last["altitude_dial_ft"]) > 1.
            or first["source"] != last["source"]):
        raise ValueError("Director or selection not restored")
    groups = [(k, list(r)) for k, r in groupby(d["trace"], lambda x: x["phase"])]
    if ([k for k, _ in groups] != list(g.PERIODS)
            or any(not 0 < b["time"]-a["time"] < 1. for a, b in zip(d["trace"], d["trace"][1:]))):
        raise ValueError("Unexpected phase or gap")
    phases = {name: settled(name, rows, selected) for name, rows in groups}
    ready, before, after = (phases[k] for k in g.PERIODS)
    if (any(ready[k] for k in ("vertical", "lateral", "flight_director_mode", *NAV_KEYS))
            or any(before[k] for k in NAV_KEYS)
            or (before["vertical"], before["lateral"], before["flight_director_mode"]) != (2, 2, 1)
            or any(r["source"] != first["source"] for r in d["trace"])):
        raise ValueError("Initial arm, source or TO/GA unsuitable")
    if (len(d["bracket"]) != 2 or set(d["captures"]) != {"director"}
            or g.sha(folder/"director.png") != d["captures"]["director"]["sha256"]):
        raise ValueError("Missing or changed PFD view")
    for s in d["bracket"]:
        guard(s, True)
        if any(s[k] != after[k] for k in STABLE):
            raise ValueError("Mode changed during capture")
    margin = selected-ready["height"]
    return dict(phases=phases, margin_ft=margin, at_least_400=margin >= 400,
                altitude_armed_before_nav=bool(before["altitude_hold_armed"]),
                gps_available=all(guidance(s) for s in (ready, before, after)),
                indication=classify(after), target_after_off=last["target"])


class Parked(g.Probe):
    def read(self, paused=False):
        raw = self.api.get_batch(REFS.values())
        row = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in REFS.items()}
        guard(row, paused)
        return row

    def run(self):
        api, log = self.api, self.log
        if (self.args.acf not in TRIALS or log["selected_ft"] not in DIALS or not self.ground
                or log["request"] != g.e.scene(self.args.acf, True)):
            raise ValueError("Require the dedicated parked test")
        t.load(api, self.args, log)
        log["load_refs"], log["refs"] = log["refs"], dict(REFS)
        self.card.verify()
        api.require_datarefs(REFS.values())
        if api.get_scalar(t.PAUSED) != 1 or any(c not in api.commands for c in
                (g.OFF, g.TOGA, NAV, g.POP, g.capture.SHOT)):
            raise RuntimeError("Require a paused trial with the native commands")
        first = None
        try:
            api.set_dataref(g.BRAKE, 1.)
            api.set_dataref(t.THROTTLE, 0.)
            t.pause(api, False)
            time.sleep(7.)
            first = log["initial"] = self.read()
            g.setup(first, True)
            self.card.verify()
            api.set_dataref(g.DIAL, log["selected_ft"])
            self.key(g.OFF)
            time.sleep(.35)
            ready = self.observe("prepared")
            if (any(ready[k] for k in ("vertical", "lateral", "flight_director_mode", *NAV_KEYS))
                    or ready["altitude_dial_ft"] != log["selected_ft"]
                    or not 150 <= ready["height"] <= 195):
                raise ValueError("Unexpected mode or ground altitude")
            self.key(g.TOGA)
            before = self.observe("selected")
            if ((before["vertical"], before["lateral"], before["flight_director_mode"]) != (2, 2, 1)
                    or any(before[k] for k in NAV_KEYS)):
                raise ValueError("Require both TO/GA axes and no prior NAV")
            self.key(NAV)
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
    p.add_argument("--selected", choices=DIALS, type=int, required=True)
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
    log = dict(selected_ft=args.selected, version=138, acf=args.acf, status="incomplete",
               captures={}, request=g.e.scene(args.acf, True), sources=g.hashes(),
               script_sha256=g.sha(__file__), commands=[], trace=[])
    with (args.out/"director-nav.json").open("x", encoding="utf8") as stream:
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
