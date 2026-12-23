"""Observe the settled TO/GA bars. Only a parked K trial can change a setting.

Use 'observe' in flight and on candidates. In a fresh stationary K scene
'pitch', 'arm' and 'both' test the two inputs independently. The experimental
arm command is issued once and only to a disconnected, wings-level director.
The pitch test hands back the original setting after the director is off.
"""
import argparse
import json
from pathlib import Path
import sys
import time

import toga_card as g

ARM = g.a.AP+"altitude_arm"
EXPERIMENTS = ("observe", "pitch", "arm", "both")
DELAY = 7.
PARKED = "Aircraft/SR20 G6 Field Trials/r138k/SR20_G6.acf"


def eligible(mode, acf, experiment):
    return (g.valid(acf) and mode in g.CASES and experiment in EXPERIMENTS
            and (experiment == "observe" or (mode == "ground" and acf == PARKED)))


def require_parked(row, pitch=13.):
    g.guard(row, True, False)
    if (row["flight_director_mode"] != 1 or row["vertical"] != 2 or row["lateral"] != 2
            or row["altitude_hold_armed"] or row["alt_status"] or row["target"] != pitch
            or row["approach_status"] or row["glideslope_status"]
            or row["altitude_dial_ft"]-row["height"] < 400.):
        raise ValueError("Expected K ground selection without altitude capture")


def review(log, folder):
    exp = log["experiment"]
    if (not eligible(log["mode"], log["acf"], exp) or log["script_sha256"] != g.sha(__file__)
            or log["status"] != ("observations_only" if exp == "observe" else "parked_experiment")):
        raise ValueError("Unrecognized test")
    if exp != "observe":
        require_parked(log["entry"])
    writes = []
    if exp in ("pitch", "both"):
        writes.append(["pitch", 7.])
    if exp in ("arm", "both"):
        writes.append([ARM])
    if exp in ("pitch", "both"):
        writes.append(["restore", 13.])
        if log["restored"] != 13.:
            raise ValueError("Pitch was not handed back")
    if log["actions"] != writes:
        raise ValueError("Experimental inputs changed")
    rows = log["ramp"]
    if not rows or not DELAY <= rows[-1]["time"]-rows[0]["time"] <= DELAY+.32:
        raise ValueError("Incomplete settling interval")
    for r in [log["entry"], *rows]:
        g.guard(r, log["mode"] == "ground", False)
        if abs(r["altitude_dial_ft"]-log["selected_ft"]) > 1.:
            raise ValueError("Selected altitude changed")
    first = next(r for r in log["trace"] if r["phase"] == "selected")
    if any(not 0. < b["time"]-a["time"] <= .32 for a, b in zip(rows, rows[1:]+[first])):
        raise ValueError("Gap while settling")
    result = g.score(dict(log, status="observations_only"), folder)
    result["experiment"] = exp
    result["elapsed_s"] = log["trace_selected"]["time"]-log["entry"]["time"]
    return result


class Settled(g.Probe):
    saved = None

    def observe(self, key):
        if key != "selected":
            return super().observe(key)
        log, api, exp = self.log, self.api, self.args.experiment
        entry = log["entry"] = self.read()
        if exp != "observe":
            if not eligible(self.args.mode, self.args.acf, exp):
                raise ValueError("Experimental inputs are only available in the parked K trial")
            self.card.verify()
            require_parked(entry)
            if exp in ("pitch", "both"):
                self.saved = entry["target"]
                api.set_dataref(g.REFS["target"], 7.)
                log["actions"].append(["pitch", 7.])
            if exp in ("arm", "both"):
                row = self.read()
                require_parked(row, 7. if self.saved else entry["target"])
                if ARM not in api.commands:
                    raise RuntimeError("Unavailable altitude arm command")
                api.command(ARM, .18)
                log["actions"].append([ARM])
        rows = log["ramp"] = []
        deadline = time.monotonic()+25.
        while time.monotonic() < deadline:
            row = self.read()
            rows.append(row)
            if row["time"]-rows[0]["time"] >= DELAY:
                time.sleep(.025)
                return super().observe(key)
            time.sleep(.025)
        raise RuntimeError("TO/GA did not settle in time")

    def run(self):
        try:
            super().run()
        finally:
            if self.saved is not None:
                self.card.verify()
                if self.api.get_scalar(g.REFS["target"]) == 7.:
                    self.api.set_dataref(g.REFS["target"], self.saved)
                    self.log["actions"].append(["restore", self.saved])
                self.log["restored"] = self.api.get_scalar(g.REFS["target"])


def main():
    if sys.argv[1:2] == ["review"]:
        for path in map(Path, sys.argv[2:]):
            log = json.loads(path.read_bytes())
            result = review(log, path.parent)
            if result != log["result"]:
                raise ValueError("Result changed")
            print(path.parent.name, result["experiment"], result["checks"])
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=g.CASES)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", required=True, type=int, choices=(138,))
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--nudge", required=True, choices=g.NUDGE)
    p.add_argument("--selected", required=True, type=int)
    p.add_argument("--experiment", choices=EXPERIMENTS, default="observe")
    p.add_argument("--shots", type=Path)
    args = p.parse_args()
    if (not eligible(args.mode, args.acf, args.experiment)
            or args.selected not in ((3000,) if args.mode == "ground" else (6200, 7000))
            or args.shots and not args.shots.is_dir()):
        p.error("Use the appropriate disposable trial, test and altitude")
    args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(mode=args.mode, version=138, acf=args.acf, status="incomplete", nudge=args.nudge,
               selected_ft=args.selected, capture=bool(args.shots), captures={}, sources=g.hashes(),
               script_sha256=g.sha(__file__), commands=[], trace=[], experiment=args.experiment, actions=[])
    if args.mode == "ground":
        log["request"] = g.e.scene(args.acf, True)
    with (args.out/"director.json").open("x", encoding="utf8") as stream:
        try:
            with g.t.XPlaneApi(args.port, timeout=35, workers=18) as api:
                Settled(api, args, log).run()
            log["status"] = "observations_only" if args.experiment == "observe" else "parked_experiment"
            log["result"] = review(log, args.out)
            print(log["result"]["checks"], flush=True)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
