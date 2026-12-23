"""Stationary load/idle comparison, restricted to the hidden SR20 trials.

Original ratios stay in force unless a temporary comparison ratio is
requested. The start card restores both values and verifies shutdown.
"""
import argparse
import json
import math
from pathlib import Path
import re
from statistics import fmean
import sys

import start_card as sc
import trial as t
from release import VERSION

SWITCH = "sim/cockpit2/switches/"
LAMPS = {"nav": "sim/lights/nav_lights_", "landing": "sim/lights/landing_lights_"}
EXTRA = dict(nav=SWITCH+"navigation_lights_on", landing=SWITCH+"landing_lights_on",
             pitot="sim/cockpit/switches/pitot_heat_on", low_ratio=sc.LOW, high_ratio=sc.HIGH,
             gen1="sim/cockpit2/electrical/generator_amps",
             interruptions=t.MOD+"electrics_interruptions")
PRESSURE = dict(ambient_pa="sim/weather/aircraft/barometer_current_pas",
                pressure_alt_ft="sim/flightmodel2/position/pressure_altitude",
                gauge_map_inhg="sim/cockpit2/engine/indicators/MPR_in_hg",
                field_map_inhg=t.MOD+"map_inhg")
KEYS = "rpm gph oil_f oil_psi m1_volts alt1_amps alt2_amps bat1_amps gen1".split()


def sequence(original, comparison):
    # Reverse the order on the second ratio. End at the opening point
    # to distinguish electrical load from slow thermal drift.
    settings = [(original, True), (original, False)]
    if comparison is not None:
        settings.extend([(comparison, False), (comparison, True)])
    return [*settings, settings[0]]


def measure(trace, ratio, lights):
    if not trace or not 31. < trace[-1]["time"]-trace[0]["time"] < 34.:
        raise ValueError("Incomplete idle segment")
    if not all(0 < b["time"]-a["time"] <= .65 for a, b in zip(trace, trace[1:])):
        raise ValueError("Discontinuous idle segment")
    for r in trace:
        if (not all(math.isfinite(r[k]) for k in KEYS) or r["rpm"] < 500 or r["rpm"] > 950
                or max(abs(r[k]-ratio) for k in ("low_ratio", "high_ratio")) > .0001
                or r["nav"] != lights or r["landing"] != lights or not r["strobe"] or r["pitot"]
                or r["battery"] != [1, 1] or r["generators"] != [1, 1] or r["avionics"] != 1
                or r["key"] != 3 or r["throttle"] > .01 or r["pump"] or r["mixture"] < .99
                or r["interruptions"] != trace[0]["interruptions"] or r["paused"] or r["path_override"]
                or not r["running"] or not r["coupled"] or not r["active"] or r["gear"] != [1, 1, 1]
                or r["applied"] <= .97 or r["groundspeed"] >= .25 or r["drift_m"] >= .5):
            raise ValueError("Lost stationary idle or the specified control condition")
    window = [r for r in trace if trace[-1]["time"]-r["time"] <= 5.]
    if len(window) < 12 or window[-1]["time"]-window[0]["time"] < 4.5:
        raise ValueError("Short idle sample")
    speeds = [s["rpm"] for s in window]
    delta = fmean(speeds[len(speeds)//2:]) - fmean(speeds[:len(speeds)//2])
    return dict(ratio=ratio, lights=lights, low=min(speeds), high=max(speeds), delta=delta,
                stable=max(speeds)-min(speeds) <= 35 and abs(delta) <= 8,
                **{k: fmean(r[k] for r in window) for k in KEYS})


def review(log):
    if (log["restore_errors"] or not log["starter_seen"] or not log["idle"]["stable"]
            or log["thermal"] == "hot" and not log["hot_reached"]):
        raise ValueError("Incomplete start, warm-up or restoration")
    baseline = log["ratios_before"]
    original = baseline[sc.LOW]
    if (abs(baseline[sc.HIGH] - original) > .0001 or
            any(abs(log["ratios_after"][k]-v) > .0001 for k, v in baseline.items())):
        raise ValueError("Idle ratios differ or were not restored")
    result = []
    for i, (ratio, lights) in enumerate(sequence(original, log["comparison"])):
        rows = [s for s in log["trace"] if s["phase"] == f"load_{i}"]
        result.append(measure(rows, ratio, lights))
    return result


class Card(sc.Card):
    def observe(self):
        original = self.log["ratios_before"] = self.api.get_batch([sc.LOW, sc.HIGH])
        sc.require(abs(original[sc.LOW]-original[sc.HIGH]) < .0001, "Different low and high idle")
        initial = self.trace[-1]
        self.log["initial_lights"] = {k: initial[k] for k in LAMPS}
        for i, (ratio, lights) in enumerate(sequence(original[sc.LOW], self.args.comparison)):
            sc.verify_aircraft(self.api, self.args.acf)
            for ref, label in ((sc.LOW, "low_ratio"), (sc.HIGH, "high_ratio")):
                if abs(self.trace[-1][label]-ratio) > .0001:
                    self.api.set_dataref(ref, ratio)
            for key, cmd in LAMPS.items():
                if self.trace[-1][key] != lights:
                    self.cmd(cmd+("on" if lights else "off"))
            self.wait(f"settle_{i}", 3., lambda s, dt: dt >= 1.)
            checked = self.trace[-1]["time"]

            def hold(s, elapsed):
                nonlocal checked
                if s["time"] - checked >= 5.:
                    sc.verify_aircraft(self.api, self.args.acf)
                    checked = s["time"]
                return elapsed >= 32.

            phase = f"load_{i}"
            self.wait(phase, 34., hold)
            print(measure([s for s in self.trace if s["phase"] == phase], ratio, lights), flush=True)

    def restore(self):
        try:
            if "initial_lights" in self.log:
                sc.verify_aircraft(self.api, self.args.acf)
                for key, on in self.log["initial_lights"].items():
                    self.cmd(LAMPS[key]+("on" if on else "off"))
                light = self.read("lights_back", check=False)
                sc.require(all(light[k] == v for k, v in self.log["initial_lights"].items()),
                           "Could not restore lamps")
        finally:
            super().restore()


def main():
    if sys.argv[1:2] == ["review"]:
        rows = review(json.loads(Path(sys.argv[2]).read_bytes()))
        print(json.dumps(rows, indent=1))
        return 2 if any(not r["stable"] or not 700 <= r["rpm"] <= 750 for r in rows) else 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--thermal", choices=("cold", "warm", "hot"), required=True)
    p.add_argument("--pressure", action="store_true",
                   help="Also sample local pressure, pressure altitude and both MAP indications on 1.38")
    p.add_argument("--comparison", type=float, help="Optional temporary ratio in the 1.30 to 1.35 range")
    p.add_argument("--acf", required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if (args.version < 137 or not re.fullmatch(r"Aircraft/SR20 G6 Field Trials/[\w-]+/SR20_G6\.acf", args.acf)
            or args.comparison is not None and not 1.30 <= args.comparison <= 1.35):
        p.error("Select a separate trial and a supported comparison")
    if args.pressure and (args.version != 138 or args.comparison is not None):
        p.error("Pressure observation needs the original 1.38 idle settings")
    args.crank_sec, args.idle_ratio = 2., None
    args.rich_crank = args.intake = args.hot_mixture = args.baseline = False
    args.warm_restart = args.thermal != "cold"
    args.warmup = True
    args.hot_hold = args.thermal == "hot"
    args.out.mkdir(parents=True)
    request = sc.ground.request(args.acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = args.warm_restart
    log = dict(status="incomplete", request=request, version=args.version, thermal=args.thermal,
               comparison=args.comparison)
    with (args.out/"idle_load.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=30, workers=12) as api:
                t.load(api, args, log)
                card = Card(api, args, log)
                card.refs.update(EXTRA)
                if args.pressure:
                    card.refs.update(PRESSURE)
                try:
                    card.preflight()
                    card.start()
                    if args.hot_hold:
                        card.warmup()
                    elif args.warm_restart:
                        card.idle()
                    else:
                        card.runup()
                    card.observe()
                    card.shutdown()
                finally:
                    card.restore()
            rows = log["summary"] = review(log)
            log["status"] = "diagnostic_only"
            return 2 if any(not r["stable"] or not 700 <= r["rpm"] <= 750 for r in rows) else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
