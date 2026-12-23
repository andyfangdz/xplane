"""Electrical failures on a dedicated, disposable Field trial (1.38+).

Run protection and voltage parked. Use a fresh session for
reserve. It waits for actual discharge at normal speed, up to 33 minutes.
All phases use cockpit or Field commands. No direct voltage, capacity,
failure-flag or force writes. This is a simulator test, not a procedure.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import time

import electrical_card as e
import flap_circuit
import maneuvers as m
import trial as t
from maneuver_checks import check_setup
from release import VERSION


M = t.MOD
AV = "sim/systems/avionics_"
BAT, GEN = e.BAT, e.GEN
FIELDS = ("pfd_powered mfd_powered fuse_conv_open fuse_conv_amps cb_conv_lights_open bus_conv_volts "
          "cb_alt1_open alt1_alert alt1_online alt2_online m1_volts m2_volts ess_volts backup "
          "bat1_amps bat2_amps bat2_volts bat2_minutes bat2_charge_pct bat2_relay source_mask fuses_open "
          "breakers_open eis_pfd_draws standby_on_battery standby_mode electrics_interruptions "
          "electrics_ready fault_diode fault_alt1_volts short_conv_lights").split()
EXTRA = {name: M+name for name in FIELDS}
EXTRA.update(time=t.REFS["time"], clock="sim/time/total_running_time_sec", rate="sim/time/sim_speed",
             actual_rate="sim/time/sim_speed_actual", ground_rate="sim/time/ground_speed",
             fail_bus3=e.REFS["fail_bus3"], fail_pfd=e.REFS["fail_pfd"],
             avionics=e.REFS["avionics"], reversion="sim/cockpit2/EFIS/G1000_reversionary_mode")
AIR_SAMPLES = ("normal", "overvoltage", "early", "caution", "repaired", "both_off", "isolated",
               "essential", "diode", "isolated_again", "power_back", "restored")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def protection(c):
    c.send(BAT+"1_on", BAT+"2_on", AV+"on")
    c.read("both", 3)
    errors = flap_circuit.exercise(c)
    c.send(M+"short_conv_lights")
    c.read("shorted", 2)
    c.send(M+"short_conv_lights", M+"cb_conv_lights")
    c.read("breaker_in")
    c.send(M+"cb_reset")
    c.read("repaired")
    c.send(BAT+"2_off", M+"ground_power")
    c.read("cart", 23)
    c.send(M+"ground_power")
    c.read("below_27", 23)
    c.send(AV+"off", BAT+"1_off", BAT+"2_on")
    c.read("battery")
    c.send(M+"fault_diode")
    c.read("diode")
    c.send(M+"cb_reset")
    c.read("isolated")
    return errors + e.judge({
        "both": [("fuses_open", 0, 0), ("breakers_open", 0, 0), ("bus_conv_volts", 23, 26)],
        "shorted": [("cb_conv_lights_open", 2, 2), ("fuses_open", 1, 1), ("fuse_conv_open", 1, 1),
                    ("bus_conv_volts", *e.OFF), ("pfd_powered", 1, 1)],
        "breaker_in": [("cb_conv_lights_open", 0, 0), ("short_conv_lights", 0, 0),
                       ("fuse_conv_open", 1, 1), ("fuse_conv_amps", -.01, .01), ("bus_conv_volts", *e.OFF)],
        "repaired": [("fuses_open", 0, 0), ("bus_conv_volts", 23, 26), ("breakers_open", 0, 0)],
        # An unfired engine resets both alternator timers at either voltage.
        # The running voltage test below isolates the 27 V threshold.
        "cart": [("running[0]", 0, 0), ("alt1_amps", 0, 0), ("m1_volts", 27, 28.1),
                 ("alt1_alert", 0, 0), ("alt2_alert", 0, 0)],
        "below_27": [("running[0]", 0, 0), ("alt1_amps", 0, 0), ("m1_volts", 22, 26.95),
                     ("alt1_alert", 0, 0), ("alt2_alert", 0, 0)],
        "battery": [("source_mask", 16, 16), ("m2_volts", *e.OFF), ("pfd_powered", 1, 1)],
        "diode": [("fault_diode", 1, 1), ("source_mask", 16, 16), ("m1_volts", *e.OFF),
                  ("m2_volts", 20, 25), ("ess_volts-m2_volts", -.1, .5), ("bat2_amps", -18, -5)],
        "isolated": [("fault_diode", 0, 0), ("m2_volts", *e.OFF), ("bat2_amps", -4, -2)],
    }, c.samples)


def voltage_window(rows):
    """Bracket the low-voltage transition and caution at constant zero output."""
    if not rows:
        raise ValueError("Empty ALT 1 trace")
    for s in rows:
        if (s["running"][0] != 1 or not 500 <= s["rpm"] < 1100 or not 0 <= s["speed"] < .5
                or s["paused"] or s["rate"] != 1 or s["ground_rate"] != 1
                or s["alt1_amps"] != 0 or s["alt1_online"] or s["generator"][0]
                or s["electrics_interruptions"] != rows[0]["electrics_interruptions"]
                or not s["active"] or not s["electrics_ready"]):
            raise ValueError("ALT 1 idle, output or ownership changed")
    for a, b in zip(rows, rows[1:]):
        dt = b["time"] - a["time"]
        if not 0 < dt <= (1.2 if a["cart"] != b["cart"] else .5):
            raise ValueError("Gap or reset in ALT 1 clock")
    i = next((i for i, s in enumerate(rows) if not s["cart"]), len(rows))
    high, low = rows[:i], rows[i:]
    for group, cart in ((high, True), (low, False)):
        if not group or group[-1]["time"] - group[0]["time"] < 21:
            raise ValueError("Short ALT 1 voltage hold")
        if any(s["cart"] != cart or s["external_relay"] != int(cart)
               or not (27 <= s["m1_volts"] <= 28.1 if cart else 22 <= s["m1_volts"] < 27)
               for s in group):
            raise ValueError("ALT 1 test voltage or cart state changed")
    errors = []
    if any(s["alt1_alert"] != 0 for s in high):
        errors.append("Caution with Main Bus 1 at or above 27 V")
    first = next((i for i, s in enumerate(low) if s["alt1_alert"] == 2), len(low))
    if (not 0 < first < len(low) or any(s["alt1_alert"] != 0 for s in low[:first])
            or any(s["alt1_alert"] != 2 for s in low[first:])):
        return dict(errors=errors + ["Missing, immediate or intermittent ALT 1 caution"])
    earliest = low[first-1]["time"] - low[0]["time"]
    latest = low[first]["time"] - high[-1]["time"]
    if not earliest <= 20 <= latest:
        errors.append("ALT 1 onset interval excludes 20 seconds")
    return dict(errors=errors, earliest_s=earliest, latest_s=latest)


def voltage(c):
    """Stationary simulator only. Switch the external source with ALT 1 off."""
    if c.samples["initial"]["ground_power"]:
        raise RuntimeError("Unexpected external power on entry")
    c.send(BAT+"1_on", BAT+"2_on", GEN+"2_on", M+"ground_power", GEN+"1_off")
    trace = c.log["trace"]
    deadline = time.monotonic() + 75.
    refs = {k: c.log["sample_refs"][k] for k in (
        "time", "rate", "ground_rate", "running", "rpm", "speed", "paused", "generator",
        "alt1_amps", "alt1_online", "m1_volts", "external_relay", "alt1_alert",
        "active", "electrics_ready", "electrics_interruptions")}
    for cart in (True, False):
        if not cart:
            c.send(M+"ground_power")
        start = None
        while True:
            raw = c.api.get_batch(refs.values())
            s = {k: raw[v] for k, v in refs.items()}
            trace.append(dict(cart=cart, **s))
            require(time.monotonic() < deadline and s["speed"] < .5 and s["running"][0] and not s["paused"],
                    "Lost stationary ALT 1 test")
            if start is None:
                start = s["time"]
            if s["time"] - start >= 22:
                break
            time.sleep(.12)
    c.send(M+"ground_power")
    c.read("high_again", 2)
    c.send(M+"ground_power", GEN+"1_on")
    c.read("normal", 3)
    result = c.log["timing"] = voltage_window(trace)
    return result["errors"] + e.judge({
        "high_again": [("m1_volts", 27, 28.1), ("alt1_amps", 0, 0), ("alt1_alert", 0, 0)],
        "normal": [("external_relay", 0, 0), ("alt1_online", 1, 1), ("alt1_alert", 0, 0)],
    }, c.samples)


class Parked(e.Card):
    def read(self, label, delay=1.5):
        s = super().read(label, delay)
        raw = self.api.get_batch(EXTRA.values())
        s.update({k: raw[v] for k, v in EXTRA.items()})
        require(s["rate"] == 1, "Use normal simulator speed")
        return s

    def shot(self, label):
        if self.args.shots:
            import capture
            self.verify()
            capture.screenshot(self.api, self.args.shots/"Output/screenshots", self.args.out,
                               label, self.log, paused=False)


def judge_reserve(rows):
    """Power must be continuous up to dropout and absent afterwards."""
    if len(rows) < 3:
        return ["No endurance trace"]
    errors = []
    start = rows[0]
    end = next((i for i, r in enumerate(rows) if not r["pfd_powered"]), len(rows))
    if not 1 <= end < len(rows):
        return ["No complete PFD power transition"]
    elapsed = rows[end]["time"] - start["time"]
    if not 1800 <= elapsed <= 1860:
        errors.append(f"PFD feed duration {elapsed:.1f} simulated seconds")
    if not 30 <= start["bat2_minutes"] <= 32 or abs(start["bat2_minutes"]*60 - elapsed) > 60:
        errors.append("Initial endurance estimate")
    if any(not 0 < b["time"]-a["time"] <= 3 or not 0 < b["clock"]-a["clock"] <= 3
           or b["bat2_charge_pct"] > a["bat2_charge_pct"]+.01
           for a, b in zip(rows, rows[1:])):
        errors.append("Trace gap, clock reset or recharge")
    if (start["bat2_charge_pct"] < 99 or rows[end]["bat2_charge_pct"] > .01 or
            abs((rows[end]["clock"]-start["clock"]) - elapsed) > 1. or
            any(not 0 <= r["bat2_charge_pct"] <= 100 or not math.isfinite(r["bat2_amps"])
                or r["rate"] != 1 or r["ground_rate"] != 1 or r["paused"] or r["running"][0]
                or r["speed"] >= .5 or r["electrics_interruptions"] != start["electrics_interruptions"]
                for r in rows)):
        errors.append("Invalid capacity, time, motion or interrupted model")
    if any(r["source_mask"] != 16 or r["mfd_powered"] or r["bat2_amps"] >= 0 or r["fail_bus3"]
           or r["backup"] != 2 or not r["bat2_relay"] or not 18.5 <= r["ess_volts"] <= 25.
           or r["fail_pfd"] or not r["bus_v"][2] >= 10 for r in rows[:end]):
        errors.append("Changed source, load, speed or native bus")
    if any(b["eis_pfd_draws"] <= a["eis_pfd_draws"] for a, b in zip(rows, rows[1:end])
           if 10 <= a["time"] - start["time"] <= elapsed-3):
        errors.append("PFD backup strip stopped drawing before power loss")
    if any(r["pfd_powered"] for r in rows[end:]):
        errors.append("PFD feed returned without another source")
    if (rows[-1]["time"]-rows[end]["time"] < 5 or rows[-1]["fail_bus3"] != 6
            or not 22.7 <= rows[-1]["bat2_volts"] <= 22.9 or rows[-1]["bat2_amps"] != 0.
            or rows[-1]["bus_v"][2] > 1 or rows[-1]["source_mask"] or rows[-1]["bat2_relay"]
            or rows[-1]["backup"] != 3 or rows[-1]["bat2_minutes"] != -1):
        errors.append("Incomplete loss of native or modeled power")
    return errors


def reserve(c):
    if not c.args.shots:
        return discharge(c)
    from power_card import PFD
    c.send(PFD)
    try:
        return discharge(c)
    finally:
        c.send(PFD)


def discharge(c):
    c.send(BAT+"1_off", BAT+"2_off", GEN+"1_off", GEN+"2_off", AV+"off")
    dark = c.read("dark")
    require(not dark["source_mask"] and not dark["pfd_powered"], "Cold dark start required")
    c.send(BAT+"2_on")
    # Time from the first confirmed feed, with no time or battery overrides.
    rows = c.log["trace"]
    limit = time.monotonic() + 1980
    started = lost = None
    shot = False
    while time.monotonic() < limit:
        delay = .5 if not rows else 1.
        time.sleep(delay)
        raw = c.api.get_batch(c.log["sample_refs"].values())
        s = {k: raw[v] for k, v in c.log["sample_refs"].items()}
        require(s["version"] == c.args.version and s["aircraft_match"] and s["active"] and s["electrics_ready"]
                and not s["paused"] and not s["running"][0] and s["speed"] < .5
                and s["rate"] == 1 and s["ground_rate"] == 1,
                "Lost stationary discharge conditions")
        rows.append(s)
        if started is None:
            require(s["source_mask"] == 16 and s["pfd_powered"] and s["bat2_charge_pct"] >= 99.,
                    "BAT 2 must start full and alone")
            started = s["time"]
        elapsed = s["time"]-started
        if len(rows) % 30 == 1 or not s["pfd_powered"]:
            print(f'{elapsed:.1f}s ESS {s["ess_volts"]:.2f} V BAT 2 {s["bat2_charge_pct"]:.2f}% '
                  f'PFD {s["pfd_powered"]} draws {s["eis_pfd_draws"]}', flush=True)
        if elapsed > 1760 and not shot:
            c.shot("essential")
            shot = True
        if not s["pfd_powered"]:
            if lost is None:
                lost = s["time"]
                c.log["duration_s"] = elapsed
                c.log["dropout_s"] = [rows[-2]["time"]-started, elapsed]
                c.log["runtime_s"] = s["clock"]-rows[0]["clock"]
            if s["time"]-lost >= 8:
                break
    c.shot("depleted")
    errors = judge_reserve(rows)
    c.send(BAT+"1_on")
    c.read("restored_feed", 5)
    c.shot("reenergized")
    errors += e.judge({"restored_feed": [("backup", 1, 1), ("pfd_powered", 1, 1),
                                        ("fail_bus3", 0, 0), ("ess_volts", 22, 26),
                                        ("bat2_amps", .1, 10.5), ("bat2_relay", 1, 1),
                                        ("bat2_charge_pct", .001, 1.)]}, c.samples)
    return errors


def air_checks(samples):
    normal = [("alt1_online", 1, 1), ("alt2_online", 1, 1), ("breakers_open", 0, 0),
              ("pfd_powered", 1, 1), ("mfd_powered", 1, 1), ("fuses_open", 0, 0)]
    isolated = [("backup", 2, 2), ("source_mask", 16, 16), ("m2_volts", *e.OFF),
                ("pfd_powered", 1, 1), ("mfd_powered", 0, 0), ("ess_volts", 22, 25)]
    errors = e.judge({
        "normal": normal,
        "overvoltage": [("cb_alt1_open", 2, 2), ("alt1_online", 0, 0), ("m2_volts", 28, 29)],
        "early": [("alt1_alert", 0, 0), ("m1_volts", 22, 26.99)],
        "caution": [("alt1_alert", 2, 2), ("cb_alt1_open", 2, 2), ("alt2_online", 1, 1)],
        "repaired": normal + [("alt1_alert", 0, 0)],
        "both_off": [("backup", 1, 1), ("bat1_amps", -50, -1)],
        "isolated": isolated, "essential": isolated, "isolated_again": isolated,
        "diode": [("m2_volts", 19, 25), ("m1_volts", *e.OFF), ("fault_diode", 1, 1)],
        "power_back": [("backup", 1, 1), ("m1_volts", 21, 26)],
        "restored": normal + [("avionics", 1, 1), ("backup", 0, 0)],
    }, samples)
    if set(AIR_SAMPLES) == set(samples):
        if samples["essential"]["eis_pfd_draws"] <= samples["isolated"]["eis_pfd_draws"]:
            errors.append("No backup PFD draw in flight")
        if samples["diode"]["bat2_amps"] > samples["isolated"]["bat2_amps"]-1:
            errors.append("No additional BAT 2 load during backfeed")
    else:
        errors.append("Incomplete airborne sequence")
    return errors


def generator_comparison(hold, first):
    """One real simulated switch at a time. Leave both batteries connected."""
    hold("normal", 36.)
    for i in (first, 3-first):
        hold("off"+str(i), 36., (GEN+str(i)+"_off",))
        hold("back"+str(i), 8., (GEN+str(i)+"_on",))


def supply_report(rows):
    """Check either switch order. Exclude the first 4 s of each change."""
    result = {}
    for label in ("normal", "off1", "off2", "back1", "back2"):
        r = [s for s in rows if s.get("phase") == label]
        span = 30. if not label.startswith("back") else 3.
        require(len(r) >= 20 and r[-1]["time"]-r[0]["time"] >= span+4., label+" incomplete hold")
        gaps = [b["time"]-a["time"] for a, b in zip(r, r[1:])]
        require(min(gaps) >= 0. and max(gaps) <= .55, label+" sample gap")
        require(all(s["rate"] == s["ground_rate"] == 1 and s["pfd_powered"] and s["mfd_powered"]
                    and s["electrics_ready"] and not s["breakers_open"] and not s["fuses_open"]
                    and s["electrics_interruptions"] == r[0]["electrics_interruptions"] for s in r),
                label+" power or timing")
        remaining = [s for s in r if s["time"] >= r[0]["time"]+4.]
        first, second = int(label != "off1"), int(label != "off2")
        for s in remaining:
            u, v, w = (s[k+"_volts"] for k in ("m1", "m2", "ess"))
            require(s["alt1_online"] == first and s["alt2_online"] == second
                    and (27.0 < u < 28.3 if first else 22. < u <= 26. and s["bat1_amps"] < -.1)
                    and (28.1 < v < 29.1 if second else e.DIODE[0] <= u-v <= e.DIODE[1])
                    and e.DIODE[0] <= max(u, v)-w <= e.DIODE[1],
                    label+" distribution bus or battery")
            require(not (first and s["alt1_alert"] or second and s["alt2_alert"]),
                    label+" incorrect alternator caution")
        result[label] = item = {k: median(s[k] for s in remaining)
                                for k in ("m1_volts", "m2_volts", "ess_volts", "bat1_amps",
                                          "alt1_amps", "alt2_amps", "kias", "rpm")}
        item["max_gap_s"] = max(gaps)
        if label.startswith("off"):
            k = "alt"+label[-1]
            out = next((s for s in r if s[k+"_online"] == 0), None)
            note = next((s for s in r if s[k+"_alert"]), None)
            require(out and note and 19.45 <= note["time"]-out["time"] <= 20.55
                    and all(s[k+"_alert"] == 2 for s in r if s["time"] >= note["time"]),
                    label+" 20-second caution")
            item["caution_s"] = note["time"]-out["time"]
    return result


def airborne(api, log, args):
    """Run the established level pilot throughout. Never write flight state."""
    sources = args.mode == "sources"
    pilot, loop = m.Pilot(), m.Loop(api, log, 235 if sources else 170)
    entry = m.stabilize(api, log, loop, pilot, 115.)
    samples = log["samples"] = {}
    require(entry["version"] == args.version and entry["active"] and not entry["conflict"]
            and entry["breakers_open"] == entry["fuses_open"] == 0 and entry["avionics"]
            and entry["alt1_online"] and entry["alt2_online"], "Normal unmodified powered entry required")
    c = e.Card(api, args, {})
    c.verify()
    initial = api.get_batch([e.REFS["battery"], e.REFS["generator"]])
    require(all(initial[k][:2] == [1, 1] for k in initial), "Both batteries and both generators required")
    log["switches_before"] = initial

    def hold(label, seconds, commands=()):
        for cmd in commands:
            api.command(cmd, .15)
        start = log["trace"][-1]["time"]
        while True:
            s, dt = loop.next(label)
            require(s["active"] and s["version"] == args.version and s["running"] and s["coupled"]
                    and s["electrics_ready"] and not s["conflict"] and not s["warning"]
                    and 90 <= s["kias"] <= 140 and abs(s["bank"]) < 8 and abs(s["fpm"]) < 900
                    and 5300 < s["pa_ft"] < 6700, "Unstable airborne electrical run")
            m.send(api, pitch=pilot.level(s, dt), roll=pilot.bank(s, 0., dt),
                   yaw=m.clamp(-.03*s["beta"], -.3, .3), throttle=pilot.power(s, 115., dt))
            if s["time"]-start >= seconds:
                samples[label] = {k: s[k] for k in EXTRA}
                samples[label]["bus_v"] = api.get_raw(e.REFS["bus_v"])[:3]
                print(label, *(round(s[k], 2) for k in ("time", "m1_volts", "m2_volts", "ess_volts",
                      "bat2_amps", "source_mask", "alt1_alert", "eis_pfd_draws")), flush=True)
                return
    try:
        if sources:
            generator_comparison(hold, args.first)
        else:
            hold("normal", 2)
            hold("overvoltage", 1.5, (M+"fault_alt1_volts",))
            hold("early", 16.)
            hold("caution", 4.5)
            hold("repaired", 3., (M+"cb_reset",))
            hold("both_off", 3., (GEN+"1_off", GEN+"2_off"))
            hold("isolated", 3., (BAT+"1_off", AV+"off"))
            hold("essential", 5.)
            hold("diode", 3., (M+"fault_diode",))
            hold("isolated_again", 2., (M+"cb_reset",))
            hold("power_back", 2., (BAT+"1_on", AV+"on"))
            hold("restored", 6., (GEN+"1_on", GEN+"2_on"))
    finally:
        c.verify()
        restore = (GEN+"1_on", GEN+"2_on")
        if not sources:
            restore = (M+"cb_reset", BAT+"1_on", AV+"on", *restore)
        for cmd in restore:
            api.command(cmd, .15)
        log["switches_after"] = api.get_batch(initial.keys())
    if sources:
        log["supply_report"] = supply_report(log["trace"])
    else:
        log["errors"] += air_checks(samples)
    if log["switches_after"] != initial:
        log["errors"].append("Generator or battery switch left changed")


def run(api, args, log):
    if args.mode in ("air", "sources"):
        args.alt, args.lead, args.offset, args.climbing = 6000, 0., 790., False
        args.weight, args.cg, args.trim, args.flaps, args.set = 2600, "fwd", .16, 0, None
        log.update(args=vars(args).copy() | {"out": str(args.out), "shots": None},
                   request=t.request(args, {"ktas": 124.2}), sample_refs=m.REFS | m.GO_REFS | EXTRA)
        log["request"]["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
        if args.mode == "sources":
            log["sample_refs"].update({k: M+k for k in ("alt2_alert", "alt1_amps", "alt2_amps")})
            api.require_datarefs(log["sample_refs"].values())
            require(all(GEN+suffix in api.commands for suffix in ("1_on", "1_off", "2_on", "2_off")),
                    "Missing simulator alternator commands")
        m.run(api, args, log, exercise=airborne)
        check_setup(log)
        return
    args.engine = args.mode == "voltage"
    log.update(request=e.scene(args.acf, args.engine), sample_refs=e.REFS | EXTRA)
    t.load(api, args, log)
    c = Parked(api, args, log)
    c.verify()
    api.require_datarefs(log["sample_refs"].values())
    require(api.get_scalar(M+"version") == args.version, "Unexpected trial version")
    if args.engine:
        api.set_dataref("sim/cockpit2/controls/parking_brake_ratio", 1.)
        api.set_dataref(t.THROTTLE, 0.)
    t.pause(api, False, 120)
    try:
        c.read("initial", 3.)
        log["errors"] += {"protection": protection, "voltage": voltage, "reserve": reserve}[args.mode](c)
    finally:
        e.restore(c)
    log["errors"] += log["restore_errors"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("protection", "voltage", "reserve", "air", "sources"))
    p.add_argument("--first", type=int, choices=(1, 2), default=1, help="Which alternator to open first in sources")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shots", type=Path, help="X-Plane root for reserve screenshots")
    p.add_argument("--deadline", type=float)
    args = p.parse_args()
    if (args.version < 138 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or ".." in args.acf or not args.acf.endswith("/SR20_G6.acf")):
        p.error("Use an isolated 1.38+ Field trial")
    if args.mode == "reserve" and args.deadline and args.deadline-time.time() < 2040:
        p.error("Reserve requires at least 34 minutes in a fresh session")
    if args.mode == "sources" and (args.version != 139 or not t.field_trial(args.acf, 139)):
        p.error("Use sources on the separate 1.39 trial")
    args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(mode=args.mode, version=args.version, trace=[], errors=[], captures={}, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
            run(api, args, log)
        log["status"] = "miss" if log["errors"] else "pass_pending_log_review"
    except Exception as exc:
        log.update(status="rejected", error=repr(exc))
        raise
    finally:
        (args.out/"electrical-faults.json").write_text(json.dumps(log, indent=1), encoding="utf8", newline="\n")
        print(log["status"], log["errors"], flush=True)
    return 2 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
