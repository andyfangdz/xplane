"""Parked BAT 1 rundown and supply restoration in a hidden systems trial.

Exercise the cockpit switches and Field's simulated external supply.
Measure the bus and both display feeds through relay release. Keep the
simulator's clock, battery charge, faults and voltages under model control.
This is a simulator load case, with no specified real-world duration.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

from afcs_esp import hidden
import electrical_card as e
from power_card import PFD
import power_loss_card as power
from power_loss_card import AV, BAT, GEN, M, require
import trial as t

STROBE = "sim/lights/strobe_lights_"
NAV = "sim/lights/nav_lights_"
PANEL = dict(avionics=AV, landing_sw=e.LANDING, strobe=STROBE, nav=NAV)
REFS = {**e.REFS, **power.EXTRA,
        "nav": "sim/cockpit2/switches/navigation_lights_on",
        "strobe": "sim/cockpit2/switches/strobe_lights_on",
        "path_override": t.REFS["path_override"], "replay": "sim/operation/prefs/replay_mode",
        "park": "sim/cockpit2/controls/wheel_brake_ratio_applied",
        "external_amps": M+"external_amps", "bat1_available": M+"bat1_available"}
SWITCHES = ("avionics", "nav", "strobe", "landing_sw", "fan")
GPU = M+"ground_power"


def fixed(row):
    """A valid ground test cannot move, warp time or change aircraft."""
    require(row["version"] == 139 and row["aircraft_match"] and row["active"] and row["enabled"]
            and row["electrics_ready"] and not row["path_override"] and not row["replay"]
            and not row["paused"] and not row["running"][0] and row["rpm"] < 30.
            and row["speed"] < .25 and row["park"] > .97 and row["rate"] == row["ground_rate"] == 1,
            "Lost stationary, normal-rate conditions")


def measured(rows):
    """Check useful power up to relay release, then sustained loss."""
    require(len(rows) > 3, "No primary reserve trace")
    first = rows[0]
    end = next((i for i, r in enumerate(rows) if not r["bat1_relay"]), len(rows))
    require(1 <= end < len(rows), "Missing BAT 1 relay release")
    last, lost, dark = rows[end-1], rows[end], rows[-1]
    lo, hi = [s["time"]-first["time"] for s in (last, lost)]
    require(hi > 0. and abs(hi-(lost["clock"]-first["clock"])) < 1., "Test clocks disagree")
    require(first["bat1_charge_pct"] >= 98. and 16. <= -first["bat1_amps"] <= 38.
            and 0. < first["bat1_minutes"] and last["bat1_charge_pct"] < 10.
            and dark["time"]-lost["time"] >= 6., "Incomplete rundown")
    for i, r in enumerate(rows):
        fixed(r)
        require(r["electrics_interruptions"] == first["electrics_interruptions"]
                and r["battery"][:2] == [1, 0] and r["generator"][:2] == [0, 0] and not r["ground_power"]
                and not r["breakers_open"] and not r["fuses_open"] and not r["bat2_relay"]
                and 0. <= r["bat1_charge_pct"] <= 100. and math.isfinite(r["bat1_amps"]),
                "Test source or solver changed")
        if i:
            a = rows[i-1]
            require(0. < r["time"]-a["time"] <= 4. and 0. < r["clock"]-a["clock"] <= 4.
                    and r["bat1_charge_pct"] <= a["bat1_charge_pct"]+.01, "Data gap or charge increase")
        if i < end-1:
            require(r["source_mask"] == 8 and r["bat1_available"] and r["bat1_amps"] < -10.
                    and r["backup"] == 1 and min(r["bus_v"][:3]) > 10. and r["m1_volts"] > 10.
                    and r["pfd_powered"] and r["mfd_powered"] and r["fan"] == 3
                    and all(r[k] == 1 for k in PANEL), "Early loss of load or display")
        elif i > end:
            require(not r["bat1_relay"] and not r["pfd_powered"] and not r["mfd_powered"]
                    and not r["source_mask"] and r["backup"] == 3, "Unexpected return of power")
    require(max(dark["bus_v"][:3]) <= 1. and max(dark[k] for k in ("m1_volts", "m2_volts", "ess_volts")) < .5
            and all(dark[k] == 6 for k in ("fail_bus1", "fail_bus2", "fail_bus3"))
            and not dark["bat1_available"] and dark["bat1_minutes"] == -1., "No sustained bus loss")
    # Independent integration with the documented one-hour BAT 1 rating.
    def load(r):
        amps = -r["bat1_amps"]
        return amps * max(1., amps/11.)**.25

    charge = first["bat1_charge_pct"]
    largest = 0.
    for a, b in zip(rows, rows[1:end]):
        charge -= (b["time"]-a["time"])*(load(a)+load(b))*.5/(36.*11.)
        largest = max(largest, abs(charge-b["bat1_charge_pct"]))
    require(largest < .4, "Ampere-hours disagree with state of charge")
    return dict(estimate_s=first["bat1_minutes"]*60., dropout_s=[lo, hi],
                last_power_pct=last["bat1_charge_pct"], max_error_pct=largest)


def restored(samples):
    emergency, off, cart, later = (samples[key] for key in ("backup", "isolated", "cart", "charging"))
    require(emergency["source_mask"] == 16 and emergency["pfd_powered"] and not emergency["mfd_powered"]
            and emergency["bat2_amps"] < -1 and 22. < emergency["ess_volts"] < 25.5
            and max(emergency["m1_volts"], emergency["m2_volts"]) < .5, "Backup feed not isolated")
    require(not off["source_mask"] and off["ground_power"] and not off["external_relay"]
            and abs(off["external_amps"]) < .1, "External supply bypassed master")
    for r in (cart, later):
        require(r["ground_power"] and r["external_relay"] and r["source_mask"] == 4
                and r["external_amps"] > r["bat1_amps"] > 0. and r["bat1_amps"] <= 25.
                and r["pfd_powered"] and r["mfd_powered"] and 26. < r["m1_volts"] < 28.1,
                "No stable restoration from external power")
    require(0. < later["bat1_charge_pct"]-cart["bat1_charge_pct"] < 1., "No measured recharge")


# A simulated, isolated BAT 1 powers the same panel throughout this
# observation. The data files do not identify individual switch changes.
def step_settings():
    off = dict.fromkeys(SWITCHES, 0)
    av = dict(off, avionics=1)
    return (("panel", off), ("radios", av), ("lights", dict.fromkeys(PANEL, 1) | {"fan": 0}),
            ("unlit", av), ("blower", dict(av, fan=2)), ("quiet", av), ("panel_again", off))


def voltage_steps(samples):
    """Signed differences only. Activation is a more negative BAT 1 reading."""
    before, result = None, {}
    for name, target in step_settings():
        row = samples[name]
        fixed(row)
        require(row["source_mask"] == 8 and row["bat1_relay"] and not row["ground_power"]
                and not row["breakers_open"] and not row["fuses_open"]
                and row["pfd_powered"] and all(row[k] == v for k, v in target.items())
                and -30. < row["bat1_amps"] < -1. and 21. < row["m1_volts"] < 26.9
                and 17. < row["m2_volts"] < 27., name+" wrong BAT 1 supply or panel state")
        if before is not None:
            dt = row["time"]-before["time"]
            change = row["bat1_amps"]-before["bat1_amps"]
            sign = -1 if name in ("radios", "lights", "blower") else 1
            require(3. <= dt <= 20. and sign*change > .5
                    and row["bat1_charge_pct"] < before["bat1_charge_pct"], name+" load response")
            values = dict(amps=change, seconds=dt)
            for bus in ("m1", "m2"):
                delta = row[bus+"_volts"]-before[bus+"_volts"]
                require(sign*delta > 0, name+" voltage polarity "+bus)
                values[bus+"_v"] = delta
                values[bus+"_mv_per_a"] = 1000.*delta/change
            result[name] = values
        before = row
    return result


class Battery(power.Parked):
    def sample(self):
        raw = self.api.get_batch(REFS.values())
        row = {}
        for k, ref in REFS.items():
            v = raw[ref]
            if isinstance(v, list):
                v = v[:3] if k in ("battery", "generator", "running", "bus_v") else v[0]
            row[k] = v
        fixed(row)
        return row

    def mark(self, label, delay=1.5):
        time.sleep(delay)
        s = self.log["samples"][label] = self.sample()
        print(label, *(f"{k}={s[k]:.2f}" for k in (
            "time", "bat1_amps", "bat1_charge_pct", "bat1_volts", "m1_volts", "ess_volts",
            "bat1_minutes", "pfd_powered", "mfd_powered")), flush=True)
        return s

    def set_load(self, target):
        self.verify()
        for k, prefix in PANEL.items():
            value = target[k]
            require(value in (0, 1), "Unexpected switch "+k)
            if self.api.get_scalar(REFS[k]) != value:
                self.send(prefix+("on" if value else "off"))
        fan = self.api.get_scalar(REFS["fan"])
        require(fan in (0, 1, 2, 3) and target["fan"] in (0, 1, 2, 3), "Invalid blower")
        for _ in range(abs(int(target["fan"]-fan))):
            self.send(e.FAN_UP if target["fan"] > fan else e.FAN_DOWN)

    def watch(self):
        rows = self.log["trace"]
        lost = None
        pictured = False
        until = min(time.time()+1850., self.args.deadline-100.)
        while time.time() < until:
            time.sleep(.84)
            r = self.sample()
            rows.append(r)
            elapsed = r["time"]-rows[0]["time"]
            require(r["battery"][:2] == [1, 0] and r["generator"][:2] == [0, 0]
                    and not r["ground_power"] and not r["fuses_open"] and not r["breakers_open"],
                    "Unexpected electrical source or fault")
            if len(rows) % 30 == 1 or not r["bat1_relay"]:
                print(f'{elapsed:.2f}s BAT 1 {r["bat1_charge_pct"]:.3f}% {r["bat1_amps"]:.2f} A '
                      f'ESS {r["ess_volts"]:.2f} V PFD {r["pfd_powered"]} MFD {r["mfd_powered"]}', flush=True)
            if self.args.preview and elapsed >= 12.:
                return
            if not pictured and r["bat1_charge_pct"] < 7.:
                self.shot("low")
                pictured = True
            if not r["bat1_relay"]:
                if lost is None:
                    lost = r["time"]
                if r["time"]-lost >= 7.:
                    self.shot("dark")
                    return
        raise RuntimeError("Reached reserve test limit")

    def supplies(self):
        self.send(BAT+"1_off", BAT+"2_on")
        self.mark("backup", 6.)
        self.shot("backup")
        self.send(BAT+"2_off", GPU)
        self.mark("isolated")
        self.send(BAT+"1_on")
        self.mark("cart", 4.)
        self.mark("charging", 9.)
        self.shot("charging")

    def restore(self, initial):
        self.verify()
        if self.api.get_scalar(REFS["ground_power"]):
            self.send(GPU)
        self.send(BAT+"2_off", BAT+"1_off")
        self.set_load(initial)
        s = self.mark("restored")
        require(not s["source_mask"] and not s["ground_power"] and not any(s["battery"][:2])
                and all(s[k] == initial[k] for k in SWITCHES), "Cold controls not restored")


def observe(api, args, log):
    t.load(api, args, log)
    c = Battery(api, args, log)
    c.verify()
    api.require_datarefs(set(REFS.values()))
    required = [BAT+suffix for suffix in ("1_on", "1_off", "2_on", "2_off")]
    required += [value+state for value in PANEL.values() for state in ("on", "off")]
    required += [PFD, GPU, e.FAN_UP, e.FAN_DOWN]
    require(all(k in api.commands for k in required), "Missing test control")
    t.pause(api, False, 120)
    try:
        first = c.mark("initial", 3.)
        require(not any(first["battery"][:2]+first["generator"][:2]) and not first["ground_power"]
                and not first["source_mask"] and not first["breakers_open"] and not first["fuses_open"]
                and first["bat1_charge_pct"] > 99. and all(first[k] in (0, 1) for k in PANEL),
                "Need a fresh dark installation")
        c.send(PFD)
        try:
            c.send(BAT+"1_on")
            if args.steps:
                for name, target in step_settings():
                    c.set_load(target)
                    c.mark(name, 5.)
            c.set_load(dict.fromkeys(PANEL, 1) | {"fan": 3})
            s = c.mark("load", 4.)
            require(s["source_mask"] == 8 and s["backup"] == 1 and s["bat1_relay"]
                    and s["pfd_powered"] and s["mfd_powered"] and s["fan"] == 3
                    and all(s[k] == 1 for k in PANEL) and -38 < s["bat1_amps"] < -16,
                    "Unexpected panel or load")
            c.shot("load")
            c.watch()
            c.supplies()
        finally:
            try:
                c.restore(first)
            finally:
                c.send(PFD)
    finally:
        t.pause(api, True, 10)
    require(api.get_scalar(t.PAUSED), "Test must finish paused")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--acf", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--deadline", type=float, required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--preview", action="store_true", help="Stop after a 12-second load check")
    p.add_argument("--steps", action="store_true", help="Compare lights, avionics and blower with --preview")
    args = p.parse_args()
    if args.steps and (not args.preview or args.deadline-time.time() < 260.):
        p.error("The panel steps require --preview and at least 260 seconds")
    if args.version != 139 or not t.field_trial(args.acf, 139):
        p.error("Use a separate 1.39 aircraft")
    if not math.isfinite(args.deadline) or args.deadline-time.time() < (180. if args.preview else 2020.):
        p.error("Insufficient session time for the battery test")
    hidden(args)
    args.shots, args.baseline, args.engine = args.xplane, False, False
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(request=e.scene(args.acf, False), trace=[], samples={}, captures={}, sample_refs=REFS,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               acf=args.acf, version=args.version, preview=args.preview, status="incomplete")
    try:
        with t.XPlaneApi(args.port, timeout=45, workers=16) as api:
            observe(api, args, log)
        restored(log["samples"])
        if args.steps:
            log["step_result"] = voltage_steps(log["samples"])
        if not args.preview:
            log["metrics"] = measured(log["trace"])
        log["status"] = "preview" if args.preview else "passed"
    except Exception as exc:
        log.update(status="failed", error=repr(exc))
        raise
    finally:
        (args.out/"battery.json").write_text(json.dumps(log, indent=1, allow_nan=False), encoding="utf8")
        print(log["status"], log.get("metrics", {}), flush=True)


if __name__ == "__main__":
    main()
