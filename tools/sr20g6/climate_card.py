"""Parked 1.38 climate control and indicator check. Dedicated trial only.

The four distribution buttons and recirculation use aircraft commands. The
original fan and A/C commands and temperature knob remain the crew inputs.
No pressure, HVAC failure, valve or indicator value is written directly.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys
import time

import climate
import climate_view as view
import capture
import electrical_card as e
import trial as t

FAN = e.REFS["fan"]
MIX = "laminar/sr22/temp_control"
COOL = "sim/cockpit2/pressurization/actuators/air_cond_on"
DIM = "sim/cockpit2/electrical/instrument_brightness_ratio_auto"
BRAKE = "sim/cockpit2/controls/parking_brake_ratio"
ACT = [t.MOD+key for key, _, _ in climate.KEYS]
BREAKERS = ("cabin_air", "cabin_fan", "ac_cond", "ac_compr")
LAMPS = ("panel", "feet", "split", "defrost", "recirc", "ac")
POWER = ("cabin_blower", "cabin_outlet", "hot_air_ratio", "cabin_ac", "cabin_controller",
         "cabin_recirc", "cabin_recirc_available", "cabin_floor_open", "cabin_defrost_open")
PANEL = dict(fan=FAN, mix=MIX, request=COOL) | {k: t.MOD+k for k in POWER}
PARKED = (view.READS | PANEL | dict(time=t.REFS["time"], brightness=DIM, brake=BRAKE,
            hvac=e.FAIL+"rel_HVAC", active=t.MOD+"active", ready=t.MOD+"electrics_ready",
            breakers_open=t.MOD+"breakers_open", ac1=t.MOD+"bus_ac1_volts",
            ac2=t.MOD+"bus_ac2_volts", main1=t.MOD+"bus_main1_volts")
          | {k: t.MOD+k for k in [*("vent_"+x+"_lamp" for x in LAMPS),
                                  *("cb_"+x+"_"+s for x in BREAKERS for s in ("open", "amps"))]})
SHOTS = {"panel": "front", "foot": "front", "split": "front", "defrost": "front",
         "maximum": "front", "side": "left", "spots": "hotspots", "no_control": "front"}
# Each row pins the actual expected position, including refused commands.
# name, fan knob, heat demand, outlet, A/C request, recirculation, breaker out
STEPS = (
    ("panel",      0, 0., 0, 0, 0, ""),
    ("locked",     0, 0., 0, 0, 0, ""),
    ("foot",       1, .5, 1, 0, 0, ""),
    ("split",      2, 1., 2, 0, 0, ""),
    ("defrost",    3, 1., 3, 0, 0, ""),
    ("warm_ac",    3, 1., 3, 1, 0, ""),
    ("available",  3, 0., 2, 1, 0, ""),
    ("maximum",    3, 0., 2, 1, 1, ""),
    ("side",       3, 0., 2, 1, 1, ""),
    ("spots",      3, 0., 2, 1, 1, ""),
    ("fresh",      3, 0., 2, 1, 0, ""),
    ("temp_exit",  3, .025, 2, 1, 0, ""),
    ("rearm",      3, 0., 2, 1, 0, ""),
    ("compressor", 3, 0., 2, 1, 0, "ac_compr"),
    ("condenser",  3, 0., 2, 1, 0, "ac_cond"),
    ("no_blower",  3, 0., 1, 1, 0, "cabin_fan"),
    ("no_control", 3, 0., 1, 1, 0, "cabin_air"),
    ("recovered",  3, 0., 2, 1, 0, ""),
    ("full_cool",  3, 0., 2, 1, 1, ""),
    ("fan_exit",   0, 0., 2, 0, 0, ""),
    ("heat",       3, 1., 2, 0, 0, ""),
)


def hashes():
    return {Path(p).name: view.checksum(Path(p)) for p in
            (__file__, view.__file__, climate.__file__, t.__file__, e.__file__, capture.__file__)}


def valid(path):
    return bool(re.fullmatch(r"Aircraft/SR20 G6 Field Trials/r138[t-z]/SR20_G6\.acf", path))


def match(state, expected, label):
    for k, v in expected.items():
        if not abs(state[k]-v) <= .001:
            raise ValueError(f"{label} {k} read {state[k]}, expected {v}")


def panel_check(s):
    if (s["fan"] not in range(4) or not 0 <= s["mix"] <= 1 or s["request"] not in (0, 1)
            or s["cabin_outlet"] not in range(4) or s["cabin_recirc"] not in (0, 1)
            or s["cabin_controller"] != 1 or (not s["fan"] and s["request"])):
        raise ValueError("Unusable initial cabin controls")


def read(api, refs):
    raw = api.get_batch(list(refs.values()))
    return {k: raw[v][4 if v == DIM else 0] if isinstance(raw[v], list) else raw[v]
            for k, v in refs.items()}


def check(row, step):
    label, fan, mix, outlet, request, recirc, breaker = step
    if (not all(math.isfinite(row[k]) for k in PARKED)
            or not 0 <= row["speed"] < .25 or not .05 <= row["brightness"] <= 1.001
            or not .97 <= row["brake"] <= 1.01):
        raise ValueError("Lost parked or lit condition at "+label)
    powered = breaker != "cabin_air"
    speed = 0 if breaker in ("cabin_air", "cabin_fan") else fan
    ac = bool(request and not breaker and speed)
    expected = dict(active=1, version=138, ground=1, running=1, paused=0, ready=1, path_override=0,
                    external=0, fan=fan, mix=mix, request=request, cabin_controller=powered,
                    cabin_blower=speed, cabin_outlet=outlet, hot_air_ratio=mix if speed and not ac else 0.,
                    cabin_ac=ac, cabin_recirc=recirc, cabin_recirc_available=ac and mix == 0.,
                    cabin_floor_open=outlet in (1, 2), cabin_defrost_open=outlet in (2, 3),
                    breakers_open=bool(breaker), hvac=6 if breaker else 0)
    expected.update({"cb_"+k+"_open": breaker == k for k in BREAKERS})
    selected = [outlet == i for i in range(4)]+[recirc, ac]
    expected.update({"vent_"+k+"_lamp": row["brightness"] if powered and on else 0.
                     for k, on in zip(LAMPS, selected, strict=True)})
    match(row, expected, label)
    # Reconstruct the Field DC model's current at its actual bus voltage.
    # Allow a small time skew between dataref reads at idle.
    for key, source, demand in (("cabin_air", "main1", .1*powered), ("cabin_fan", "ac2", 3.2*speed),
                                ("ac_cond", "ac1", 11.*ac), ("ac_compr", "ac2", 3.*ac)):
        voltage = row[source]
        amps = row[f"cb_{key}_amps"]
        if (not 18 < voltage < 32 or not abs(amps-demand*voltage/28) <= (.06 if demand else .001)):
            raise ValueError(f"{label} {key} drew {amps} A at {voltage} V for {demand} A nominal")


class Panel(e.Card):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.samples = log["cabin_samples"] = {}
        api.require_datarefs(PANEL.values())
        missing = set([*ACT, e.FAN_UP, e.FAN_DOWN, climate.AC]).difference(api.commands)
        if missing:
            raise RuntimeError(f"Missing panel commands {sorted(missing)}")

    def save(self):
        self.verify()
        before = self.log["panel_before"] = read(self.api, PANEL)
        panel_check(before)

    def temperature(self, value):
        self.verify()
        self.api.set_dataref(MIX, value)
        time.sleep(.18)

    def speed(self, value):
        current = self.api.get_scalar(FAN)
        if current not in range(4) or value not in range(4):
            raise ValueError("Fan selector out of range")
        self.send(*([e.FAN_UP if value > current else e.FAN_DOWN] * int(abs(value-current))))

    def cool(self, value):
        if self.api.get_scalar(COOL) != value:
            self.send(climate.AC)

    def restore(self):
        b = self.log["panel_before"]
        self.speed(b["fan"])
        self.temperature(b["mix"])
        self.cool(b["request"])
        self.send(ACT[int(b["cabin_outlet"])])
        if self.api.get_scalar(PANEL["cabin_recirc"]) != b["cabin_recirc"]:
            self.send(ACT[4])
        after = self.log["panel_after"] = read(self.api, PANEL)
        match(after, b, "panel restore")

    def capture(self, name):
        self.verify()
        desired = view.pose(self.log["camera_before"], SHOTS[name])
        for k, v in desired.items():
            self.api.set_dataref(k, v)
        time.sleep(.8)
        observed = self.log["poses"][name] = self.api.get_batch(view.CAMERA)
        match(observed, desired, name)
        capture.screenshot(self.api, self.args.shots, self.args.out, name, self.log, paused=False)

    def exercise(self):
        previous = ""
        for step in STEPS:
            label, fan, mix, outlet, request, recirc, breaker = step
            if previous:
                self.send(t.MOD+"cb_"+previous)
            self.speed(fan)
            self.temperature(mix)
            if label != "fan_exit":
                self.cool(request)
            if label == "locked":
                self.send(climate.AC, ACT[4])
            elif label == "no_control":
                self.send(t.MOD+"cb_"+breaker, ACT[3], ACT[4])
            elif label == "no_blower":
                self.send(t.MOD+"cb_"+breaker, ACT[outlet], ACT[4])
            else:
                self.send(ACT[outlet])
                if label in ("warm_ac", "maximum", "fresh", "full_cool"):
                    self.send(ACT[4])
                elif breaker:
                    self.send(ACT[4], t.MOD+"cb_"+breaker)
            previous = breaker
            time.sleep(.45)
            if label in SHOTS:
                self.capture(label)
            self.verify()
            row = self.samples[label] = read(self.api, PARKED)
            print(label, row["fan"], row["cabin_outlet"], row["cabin_ac"],
                  row["cabin_recirc"], row["brightness"], flush=True)
            check(row, step)
            if label == "fresh":
                self.send(ACT[4])
                self.log["reselected"] = read(self.api, PANEL)
                match(self.log["reselected"], {"cabin_recirc": 1}, "reselect before temperature")


def review(log, folder):
    if (log["status"] != "observed" or log.get("error") or log["restore_errors"]
            or log["version"] != 138 or not valid(log["acf"]) or log["hashes"] != hashes()
            or log["request"] != e.scene(log["acf"], True) or log["paused_after"] != 1
            or list(log["cabin_samples"]) != [s[0] for s in STEPS]
            or set(log["captures"]) != SHOTS.keys() or set(log["poses"]) != SHOTS.keys()
            or set(log["camera_before"]) != set(view.CAMERA) or set(log["panel_before"]) != PANEL.keys()):
        raise ValueError("Unexpected climate trial or incomplete observations")
    panel_check(log["panel_before"])
    match(log["initial"], dict(ground=1, running=1, ready=1, hvac=0, breakers_open=0), "initial")
    match(log["reselected"], dict(cabin_recirc=1, cabin_ac=1, mix=0), "before temperature")
    match(log["final"], dict(ground=1, running=1, hvac=0, breakers_open=0), "final")
    match(log["panel_after"], log["panel_before"], "restore controls")
    match(log["camera_after"], log["camera_before"], "restore camera")
    last = -1.
    for step in STEPS:
        row = log["cabin_samples"][step[0]]
        check(row, step)
        if not last < row["time"]:
            raise ValueError("Climate samples out of order")
        last = row["time"]
    for name, position in SHOTS.items():
        image = log["captures"][name]
        match(log["poses"][name], view.pose(log["camera_before"], position), name)
        if (image["readback"][t.PAUSED] != 0 or image["readback"][capture.VIEW+"view_is_external"]
                or image["sha256"] != view.checksum(folder/(name+".png"))):
            raise ValueError("Wrong view or invalid capture for "+name)
    if len({v["sha256"] for v in log["captures"].values()}) != len(SHOTS):
        raise ValueError("Duplicate climate capture")


def run(api, args, log):
    t.load(api, args, log)
    card = Panel(api, args, log)
    card.verify()
    api.require_datarefs([*PARKED.values(), *view.CAMERA, t.THROTTLE])
    if any(t.MOD+"cb_"+x not in api.commands for x in BREAKERS):
        raise RuntimeError("Missing circuit breaker command")
    if api.get_scalar(t.PAUSED) != 1 or "runway_start" not in log["request"]["data"]:
        raise RuntimeError("Expected a paused ground scene")
    # As on the electrical card, leave the test flight parked at idle.
    api.set_dataref(BRAKE, 1.)
    api.set_dataref(t.THROTTLE, 0.)
    before = log["camera_before"] = api.get_batch(view.CAMERA)
    if not all(math.isfinite(v) for v in before.values()):
        raise ValueError("Unusable initial camera")
    errors = log["restore_errors"] = []
    try:
        t.pause(api, False, 120)
        time.sleep(7)
        initial = log["initial"] = read(api, PARKED)
        match(initial, dict(ground=1, paused=0, running=1, active=1, version=138, ready=1,
                            breakers_open=0, hvac=0, external=0, path_override=0), "initial")
        if not initial["speed"] < .25:
            raise RuntimeError("Not parked")
        card.save()
        try:
            card.exercise()
        finally:
            card.verify()
            for key in reversed(view.CAMERA):
                try:
                    api.set_dataref(key, before[key])
                except Exception as exc:
                    errors.append(f"{key} {exc!r}")
            for cb in BREAKERS:
                try:
                    if api.get_scalar(PARKED[f"cb_{cb}_open"]) == 1:
                        card.send(t.MOD+"cb_"+cb)
                except Exception as exc:
                    errors.append(f"{cb} {exc!r}")
            try:
                card.restore()
            except Exception as exc:
                errors.append(repr(exc))
            log["camera_after"] = api.get_batch(view.CAMERA)
            log["final"] = read(api, PARKED)
            match(log["final"], dict(breakers_open=0, hvac=0, ground=1), "restored")
    finally:
        card.verify()
        t.pause(api, True, 15)
        log["paused_after"] = api.get_scalar(t.PAUSED)


def main():
    if sys.argv[1:2] == ["review"]:
        for path in map(Path, sys.argv[2:]):
            review(json.loads(path.read_bytes()), path.parent)
            print(path, "verified")
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--version", required=True, type=int, choices=(138,))
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--shots", required=True, type=Path)
    p.add_argument("--acf", required=True)
    args = p.parse_args()
    if not valid(args.acf):
        p.error("Requires a separate 1.38 cabin trial")
    args.engine, args.baseline = True, False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, request=e.scene(args.acf, True),
               hashes=hashes(), captures={}, poses={})
    with (args.out/"climate.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=35, workers=12) as api:
                run(api, args, log)
            log["status"] = "observed"
            review(log, args.out)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
