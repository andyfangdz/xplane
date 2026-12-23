"""Electrical system drill in a dedicated Field session. See electrics.md.

Loads its own flight on KCDW runway 22: a cold aircraft, or with --engine an
idling one for the alternator checks of AMM 24-30. The limits are the POH's
and the AMM's. Pass --acf for a trial copy. Ends paused with the switches off
(cold) or the alternators and batteries on (engine).
"""
import argparse
import base64
import json
from pathlib import Path
import time

import takeoff as ground
import trial as t
from release import VERSION

E2 = "sim/cockpit2/electrical/"
FAIL = "sim/operation/failures/"
NATIVE = {
    "time": t.REFS["time"], "paused": t.PAUSED, "running": t.REFS["running"], "speed": t.POS + "groundspeed",
    "bus_v": E2 + "bus_volts", "battery": E2 + "battery_on", "generator": E2 + "generator_on",
    "avionics": "sim/cockpit2/switches/avionics_power_on",
    "nav_lamp": "sim/flightmodel2/lights/nav_lights_brightness_ratio",
    "flap_light": "laminar/sr22/annunciators/flaps_up", "fan": "laminar/sr22/climate_fan_speed",
    "landing_sw": "sim/cockpit2/switches/landing_lights_on",
}
NATIVE.update({"fail_" + name: FAIL + ref for name, ref in dict(
    nav="rel_lites_nav", xpndr="rel_xpndr", com1="rel_com1", gia1="rel_g_gia1", pfd="rel_g_pfd",
    alt1="rel_genera0", alt2="rel_genera1", bus1="rel_esys", bus2="rel_esys2", bus3="rel_esys3").items()})
FIELD = ("version enabled aircraft_match active rpm electrics_ready backup source_mask "
         "m1_volts m2_volts ess_volts m1_amps m2_amps ess_amps m1_alert m2_alert ess_alert "
         "alt1_amps alt2_amps alt1_online alt2_online alt1_alert alt2_alert "
         "bat1_amps bat2_amps bat1_volts bat2_volts bat1_charge_pct bat2_charge_pct bat1_minutes bat2_minutes "
         "bat1_relay bat2_relay external_relay ground_power external_amps breakers_open "
         "bus_ess1_volts bus_ess2_volts bus_main1_volts bus_main2_volts bus_main3_volts bus_noness_volts "
         "bus_avionics_volts cb_nav_open cb_nav_amps cb_avionics_open cb_ess_power_open cb_strobe_open "
         "short_strobe cb_alt1_open cb_alt2_open fault_alt2_volts eis_pfd_draws fuses_open electrics_interruptions "
         "accessory_connected").split()
REFS = dict(NATIVE, **{name: t.MOD + name for name in FIELD})
BAT, GEN = "sim/electrical/battery_", "sim/electrical/generator_"
FAN_DOWN, FAN_UP = "laminar/sr22/fan_speed_left", "laminar/sr22/fan_speed_right"
LANDING = "sim/lights/landing_lights_"
COMMANDS = [BAT + f"{i}_{s}" for i in (1, 2) for s in ("on", "off")] + [
    GEN + f"{i}_{s}" for i in (1, 2) for s in ("on", "off")] + [
    "sim/systems/avionics_on", "sim/systems/avionics_off", "sim/lights/nav_lights_on", "sim/lights/nav_lights_off",
    *(t.MOD + name for name in ("cb_nav", "cb_avionics", "cb_ess_power", "cb_alt1", "cb_reset", "ground_power",
                                "short_strobe", "fault_alt2_volts", "accessory")), FAN_DOWN, FAN_UP, LANDING + "on", LANDING + "off"]

# One diode between buses (AMM 24-30: 0.7 V), with room for wiring drops.
DIODE = (.5, .95)
OFF = (-.01, .5)
# Each row: value or "a-b" difference, low, high. Sources are in electrics.md.
COLD = {
    "dark": [("m1_volts", *OFF), ("m2_volts", *OFF), ("ess_volts", *OFF), ("backup", 3, 3), ("source_mask", 0, 0),
             ("bus_v[0]", -.01, 1), ("bus_v[2]", -.01, 1), ("breakers_open", 0, 0), ("fuses_open", 0, 0)],
    # POH 4-9 preflight: BAT 2 on, essential bus 23 to 25 V, nothing else alive.
    "bat2": [("ess_volts", 23, 25), ("m1_volts", *OFF), ("m2_volts", *OFF), ("bus_ess1_volts", 23, 25),
             ("bus_main1_volts", *OFF), ("bus_noness_volts", *OFF), ("backup", 2, 2), ("source_mask", 16, 16),
             ("bat2_relay", 1, 1), ("bat1_relay", 0, 0), ("bat2_minutes", 30, 32), ("bat2_amps", -12, -2),
             ("bus_v[0]", -.01, 1), ("bus_v[1]", -.01, 1), ("bus_v[2]", 18, 26), ("flap_light", 0, 0)],
    "both": [("m1_volts", 23.3, 26), ("m1_volts-m2_volts", *DIODE), ("ess_volts", 23, 25.3),
             ("backup", 1, 1), ("source_mask", 24, 24), ("bat1_relay", 1, 1), ("bat1_amps", -40, -3),
             ("bus_main3_volts", 23, 26), ("bus_v[0]", 18, 26), ("bus_v[1]", 18, 26), ("bus_avionics_volts", *OFF)],
    "nav_on": [("cb_nav_amps", .5, 3), ("fail_nav", 0, 0), ("nav_lamp[0]", .001, 2), ("bus_avionics_volts", 22, 25.3)],
    "nav_open": [("cb_nav_open", 1, 1), ("cb_nav_amps", -.01, .05), ("fail_nav", 6, 6), ("nav_lamp[0]", -.01, .01),
                 ("breakers_open", 1, 1), ("bus_noness_volts", 22, 25.3)],
    "nav_closed": [("cb_nav_open", 0, 0), ("fail_nav", 0, 0), ("nav_lamp[0]", .001, 2), ("cb_nav_amps", .5, 3)],
    "avionics_open": [("cb_avionics_open", 1, 1), ("bus_avionics_volts", *OFF), ("bus_main1_volts", 22, 25.3),
                      ("fail_xpndr", 6, 6), ("fail_com1", 0, 0)],
    "avionics_closed": [("cb_avionics_open", 0, 0), ("bus_avionics_volts", 22, 25.3), ("fail_xpndr", 0, 0)],
    # AMM 24-30 volt and amp meter test: BAT 1 and AVIONICS on, landing lights and cabin fan off, nothing
    # plugged in. A new flight has the landing light switch on.
    "meter_test": [("bat2_relay", 0, 0), ("bat1_amps", -10, -3), ("m1_volts", 24, 28), ("m2_volts", 24, 28),
                   ("ess_volts", 24, 28), ("alt1_amps", -.01, .01), ("alt2_amps", -.01, .01),
                   ("bus_avionics_volts", 24, 28), ("fan", -.01, .01), ("accessory_connected", 0, 0), ("landing_sw", 0, 0)],
    # BAT 1 alone reaches the essential buses through the isolation diodes. Same bare cockpit.
    "bat1_only": [("bat2_relay", 0, 0), ("m1_volts-ess_volts", *DIODE), ("bus_ess1_volts", 22, 24.8),
                  ("source_mask", 8, 8), ("backup", 1, 1), ("bat1_amps", -10, -2)],
    # ESSENTIAL POWER feeds ESS BUS 1 only. The PFD keeps its MAIN BUS 2 feed.
    "ess_power_open": [("cb_ess_power_open", 1, 1), ("bus_ess1_volts", *OFF), ("bus_ess2_volts", 22, 24.8),
                       ("fail_gia1", 6, 6), ("fail_com1", 6, 6), ("fail_pfd", 0, 0), ("fail_bus3", 0, 0)],
    "ess_power_closed": [("cb_ess_power_open", 0, 0), ("bus_ess1_volts", 22, 24.8), ("fail_gia1", 0, 0),
                         ("fail_com1", 0, 0)],
    # POH 7-57: external power reaches the buses through the BAT 1 switch.
    "ground": [("ground_power", 1, 1), ("external_relay", 1, 1), ("m1_volts", 26.5, 28.2), ("external_amps", 3, 80),
               ("bat1_amps", .05, 30), ("source_mask", 4, 4), ("backup", 0, 0)],
    # Still on the cart a few seconds later: the charge has risen.
    "ground_later": [("external_relay", 1, 1), ("m1_volts", 26.5, 28.2), ("bat1_amps", .05, 30)],
    "ground_off": [("ground_power", 0, 0), ("external_relay", 0, 0), ("external_amps", -.01, .01),
                   ("m1_volts", 23.3, 26.5)],
    "short": [("cb_strobe_open", 2, 2), ("short_strobe", 1, 1), ("cb_nav_open", 0, 0), ("bus_noness_volts", 22, 26.5),
              ("breakers_open", 1, 1)],
    "reset": [("cb_strobe_open", 0, 0), ("short_strobe", 0, 0), ("breakers_open", 0, 0)],
    "bat2_only": [("ess_volts", 22.8, 25), ("m1_volts", *OFF), ("m2_volts", *OFF), ("backup", 2, 2),
                  ("source_mask", 16, 16), ("bus_v[0]", -.01, 1), ("bus_v[1]", -.01, 1), ("bus_v[2]", 18, 26)],
    "bat2_loaded": [("ess_volts", 22.8, 25), ("backup", 2, 2), ("bat2_amps", -12, -2), ("flap_light", 0, 0),
                    ("bus_v[0]", -.01, 1), ("bus_v[2]", 18, 26)],
    "restored": [("m1_volts", *OFF), ("ess_volts", *OFF), ("backup", 3, 3), ("breakers_open", 0, 0),
                 ("fail_nav", 0, 0), ("fail_bus1", 0, 0), ("fail_bus3", 0, 0)],
}
# AMM 24-30 functional test, steps (l) to (o), and POH 7-55 set points.
ENGINE = {
    "both_on": [("alt1_online", 1, 1), ("alt2_online", 1, 1), ("m1_volts", 27.0, 28.3), ("m2_volts", 28.1, 29.1),
                ("m2_volts-ess_volts", *DIODE), ("alt1_amps", .5, 72), ("alt2_amps", 2, 50), ("bat1_amps", -.3, 25),
                ("source_mask", 3, 3), ("backup", 0, 0), ("m1_alert", 0, 0), ("m2_alert", 0, 0), ("ess_alert", 0, 0),
                ("fail_alt1", 0, 0), ("fail_alt2", 0, 0), ("fail_bus1", 0, 0), ("bus_v[0]", 26, 29.5), ("fuses_open", 0, 0),
                ("breakers_open", 0, 0), ("alt1_alert", 0, 0), ("alt2_alert", 0, 0)],
    "alt1_only": [("alt2_online", 0, 0), ("m1_volts", 27.0, 28.3), ("m1_volts-m2_volts", *DIODE),
                  ("m1_volts-ess_volts", *DIODE), ("alt1_amps", 2, 72), ("alt2_amps", -.01, .1), ("backup", 0, 0)],
    "alt2_only": [("alt1_online", 0, 0), ("m1_volts", 22, 26), ("m2_volts", 28.1, 29.1), ("m2_volts-ess_volts", *DIODE),
                  ("alt2_amps", 2, 50), ("alt1_amps", -.01, .1), ("bat1_amps", -40, -.3), ("source_mask", 10, 10)],
    "both_off": [("m1_volts", 22, 26), ("m1_volts-m2_volts", *DIODE), ("ess_volts", 22, 26), ("backup", 1, 1),
                 ("alt1_amps", -.01, .1), ("alt2_amps", -.01, .1)],
    "both_back": [("alt1_online", 1, 1), ("alt2_online", 1, 1), ("m1_volts", 27.0, 28.3), ("m2_volts", 28.1, 29.1),
                  ("bat1_amps", .05, 25)],
    "alt1_breaker": [("cb_alt1_open", 1, 1), ("alt1_online", 0, 0), ("fail_alt1", 6, 6), ("m1_volts", 22, 26),
                     ("m2_volts", 28.1, 29.1)],
    "alt1_breaker_in": [("cb_alt1_open", 0, 0), ("alt1_online", 1, 1), ("fail_alt1", 0, 0), ("m1_volts", 27.0, 28.3)],
    # AMM 24-30: more than 32 V opens the alternator's breaker.
    "overvoltage": [("fault_alt2_volts", 1, 1), ("cb_alt2_open", 2, 2), ("alt2_online", 0, 0), ("m2_volts", 20, 32),
                    ("m1_volts-m2_volts", *DIODE)],
    "overvoltage_reset": [("fault_alt2_volts", 0, 0), ("cb_alt2_open", 0, 0), ("alt2_online", 1, 1),
                          ("m2_volts", 28.1, 29.1), ("breakers_open", 0, 0)],
    # A running alternator carries its own field. Without BAT 1 it cannot start again.
    "bat1_off": [("bat1_relay", 0, 0), ("alt1_online", 1, 1), ("m1_volts", 27.0, 28.3), ("alt1_amps", .3, 72)],
    "alt1_no_field": [("alt1_online", 0, 0), ("m1_volts", *OFF), ("bus_main3_volts", *OFF), ("m2_volts", 28.1, 29.1),
                      ("ess_volts", 27.0, 28.6), ("bus_v[0]", -.01, 1), ("bus_v[1]", 26, 29.5)],
    "bat1_on": [("bat1_relay", 1, 1), ("alt1_online", 1, 1), ("m1_volts", 27.0, 28.3), ("fail_alt1", 0, 0),
                ("fail_bus1", 0, 0), ("bus_v[0]", 26, 29.5)],
}


def value(sample, key):
    """A reading, an array element "name[i]" or a difference "a-b"."""
    if "-" in key:
        first, second = key.split("-")
        return value(sample, first) - value(sample, second)
    if key.endswith("]"):
        name, index = key[:-1].split("[")
        return sample[name][int(index)]
    return sample[key]


def judge(table, samples):
    """Every limit a labelled sample misses, as text. A missing sample is an error."""
    errors = []
    for label, rows in table.items():
        sample = samples.get(label)
        if sample is None:
            errors.append(f"{label}: not sampled")
            continue
        for key, low, high in rows:
            got = value(sample, key)
            if not low <= got <= high:
                errors.append(f"{label}: {key} {got:.3f}, expected {low:g} to {high:g}")
    return errors


def sensor_limits():
    """Loads and native failure states follow the two independent ADAHRS feeds."""
    result = {}
    for label, feeds in {
        "dark": (False, False), "bat2": (True, False), "both": (True, True),
        "nav_on": (True, True), "avionics_open": (True, True), "bat1_only": (True, True),
        "ess_power_open": (False, True), "ess_power_closed": (True, True),
        "ground": (True, True), "bat2_only": (True, False), "bat2_loaded": (True, False),
        "restored": (False, False),
    }.items():
        rows = result[label] = []
        for i, fed in enumerate(feeds, 1):
            # Do not leave failures set with both buses off.
            state = 6 if any(feeds) and not fed else 0
            rows.extend((name+str(i), state, state) for name in ("adc", "ahrs"))
            rows.append(("sensor_amps"+str(i), .01, 5.) if fed
                        else ("sensor_amps"+str(i), -.001, .001))
    return result


def trends(samples, engine):
    """Checks that compare two samples."""
    errors = []

    def need(name, ok):
        if not ok:
            errors.append(name)
    s = samples
    if engine:
        need("ALT 1 takes the MAIN BUS 2 loads when ALT 2 stops",
             s["alt1_only"]["alt1_amps"] > s["both_on"]["alt1_amps"] + 3)
        need("BAT 1 discharges on both alternators off", s["both_off"]["bat1_amps"] < -3)
    else:
        need("pulling NAV LIGHTS lengthens the BAT 1 estimate",
             s["nav_open"]["bat1_minutes"] > max(s["nav_on"]["bat1_minutes"], s["nav_closed"]["bat1_minutes"]))
        need("the avionics add to the BAT 1 discharge", s["meter_test"]["bat1_amps"] < s["bat1_only"]["bat1_amps"] - .5)
        need("BAT 2 charge falls under load", s["bat2_loaded"]["bat2_charge_pct"] < s["bat2_only"]["bat2_charge_pct"])
        # The full-charge limit belongs at initial switch-on. After the
        # switching sequence, check that the remaining estimate reflects
        # the actual charge and counts down while the load stays constant.
        first, last = s["bat2_only"], s["bat2_loaded"]
        elapsed = last["time"] - first["time"]
        spent = 60 * (first["bat2_minutes"] - last["bat2_minutes"])
        need("BAT 2 reserve tracks charge", all(
            0 < r["bat2_charge_pct"] <= 100 and 30 <= 100 * r["bat2_minutes"] / r["bat2_charge_pct"] <= 32
            for r in (first, last)))
        need("BAT 2 reserve counts down in simulator time", elapsed >= 6 and .85*elapsed <= spent <= 1.15*elapsed)
        need("the PFD keeps drawing on BAT 2", s["bat2_loaded"]["eis_pfd_draws"] > s["bat2_only"]["eis_pfd_draws"])
        need("ground power charges BAT 1", s["ground_later"]["bat1_charge_pct"] > s["ground"]["bat1_charge_pct"])
    return errors


def scene(acf, running):
    """KCDW runway 22 in still air. The takeoff card's proven ground request."""
    request = ground.request(acf)
    request["data"]["engine_status"]["all_engines"]["running"] = running
    return request


class Card:
    def __init__(self, api, args, log):
        self.api, self.args, self.log, self.start = api, args, log, time.monotonic()
        self.samples = log["samples"] = {}
        self.refs = REFS

    def verify(self):
        raw = self.api.get_raw("sim/aircraft/view/acf_relative_path")
        path = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
        if path.split(b"\0")[0].decode().replace("\\", "/") != self.args.acf:
            raise RuntimeError("Wrong aircraft. No changes permitted")

    def send(self, *commands):
        for command in commands:
            self.verify()
            self.api.command(command, .2)
            time.sleep(.25)

    def read(self, label, delay=1.5):
        time.sleep(delay)
        raw = self.api.get_batch(self.refs.values())
        s = {key: raw[ref][:4] if isinstance(raw[ref], list) else raw[ref] for key, ref in self.refs.items()}
        s["wall_s"] = round(time.monotonic() - self.start, 2)
        self.samples[label] = s
        if (s["version"] != self.args.version or not s["enabled"] or not s["aircraft_match"] or s["paused"]
                or not s["active"] or not s["electrics_ready"]):
            raise RuntimeError(f"{label}: Field Edition {self.args.version} is not running the electrical model")
        if s["speed"] > .5 or bool(s["running"][0]) != self.args.engine:
            raise RuntimeError(f"{label}: lost the stationary test condition")
        print(label, "M1 %.2f M2 %.2f ESS %.2f" % (s["m1_volts"], s["m2_volts"], s["ess_volts"]),
              "ALT %.1f %.1f BAT %.1f %.1f" % (s["alt1_amps"], s["alt2_amps"], s["bat1_amps"], s["bat2_amps"]),
              "native", [round(v, 1) for v in s["bus_v"][:3]], flush=True)
        return s


def shots(c, tag):
    """Optional pictures of the two plugin windows. A failed picture never fails the card."""
    if not c.args.shots:
        return
    import capture
    c.log.setdefault("captures", {})
    for label, toggle in (("systems", t.MOD + "electrical"), ("breakers", t.MOD + "breakers")):
        try:
            c.send(toggle)
            try:
                time.sleep(.8)
                capture.screenshot(c.api, c.args.shots / "Output" / "screenshots", c.args.out,
                                   f"{tag}_{label}", c.log, paused=False)
            finally:
                c.send(toggle)
        except Exception as exc:
            c.log.setdefault("shot_errors", []).append(f"{tag}_{label}: {exc!r}")


def bare(c):
    """Landing lights and cabin fan off and the 12 V accessory unplugged, as the AMM test assumes.

    Returns what was set.
    """
    fan, plugged = round(c.api.get_scalar(REFS["fan"])), c.api.get_scalar(t.MOD + "accessory_connected")
    lit = c.api.get_scalar(REFS["landing_sw"])
    c.send(*[FAN_DOWN] * fan)
    if plugged:
        c.send(t.MOD + "accessory")
    if lit:
        c.send(LANDING + "off")
    return fan, plugged, lit


def dressed(c, fan, plugged, lit):
    c.send(*[FAN_UP] * fan)
    if lit:
        c.send(LANDING + "on")
    if plugged and not c.api.get_scalar(t.MOD + "accessory_connected"):
        c.send(t.MOD + "accessory")


def cold(c):
    c.send(BAT + "1_off", BAT + "2_off", "sim/systems/avionics_off", "sim/lights/nav_lights_off")
    c.read("dark")
    c.send(BAT + "2_on")
    c.read("bat2")
    c.send(BAT + "1_on")
    c.read("both", 2)
    c.send("sim/systems/avionics_on", "sim/lights/nav_lights_on")
    c.read("nav_on", 2)
    c.send(t.MOD + "cb_nav")
    c.read("nav_open")
    shots(c, "nav_open")
    c.send(t.MOD + "cb_nav")
    c.read("nav_closed")
    c.send(t.MOD + "cb_avionics")
    c.read("avionics_open")
    c.send(t.MOD + "cb_avionics")
    c.read("avionics_closed")
    c.send("sim/lights/nav_lights_off", BAT + "2_off")
    before = bare(c)
    try:
        c.read("meter_test", 3)
        c.send("sim/systems/avionics_off")
        c.read("bat1_only")
    finally:
        dressed(c, *before)
    c.send(t.MOD + "cb_ess_power")
    c.read("ess_power_open")
    c.send(t.MOD + "cb_ess_power")
    c.read("ess_power_closed")
    c.send(BAT + "2_on", t.MOD + "ground_power")
    c.read("ground", 2.5)
    c.read("ground_later", 6)
    c.send(t.MOD + "ground_power")
    c.read("ground_off")
    c.send(t.MOD + "short_strobe")
    c.read("short", 2.5)
    c.send(t.MOD + "cb_reset")
    c.read("reset")
    c.send(BAT + "1_off")
    c.read("bat2_only")
    c.read("bat2_loaded", 8)


def engine(c):
    api = c.api
    c.send(BAT + "1_on", BAT + "2_on", GEN + "1_on", GEN + "2_on", "sim/systems/avionics_on")
    c.read("idle", 4)
    # The AMM runs its test at 1,700 RPM. Stop short if the aircraft creeps.
    lever = .1
    while lever <= .5:
        api.set_dataref(t.THROTTLE, lever)
        time.sleep(3)
        rpm, speed = api.get_scalar(t.MOD + "rpm"), api.get_scalar(t.POS + "groundspeed")
        if speed > .3:
            lever -= .04
            api.set_dataref(t.THROTTLE, lever)
            break
        if rpm >= 1700:
            break
        lever += .04
    c.log["lever"] = lever
    first = c.read("both_on", 6)
    c.log["rpm"] = first["rpm"]
    shots(c, "both_on")
    c.send(GEN + "2_off")
    c.read("alt1_only", 3)
    c.send(GEN + "2_on", GEN + "1_off")
    c.read("alt2_only", 3)
    c.send(GEN + "2_off")
    c.read("both_off", 3)
    c.send(GEN + "1_on", GEN + "2_on")
    c.read("both_back", 3)
    c.send(t.MOD + "cb_alt1")
    c.read("alt1_breaker", 2.5)
    c.send(t.MOD + "cb_alt1")
    c.read("alt1_breaker_in", 2.5)
    c.send(t.MOD + "fault_alt2_volts")
    c.read("overvoltage", 2.5)
    c.send(t.MOD + "cb_reset")
    c.read("overvoltage_reset", 3)
    c.send(BAT + "1_off")
    c.read("bat1_off", 2.5)
    c.send(GEN + "1_off")
    time.sleep(1.5)
    c.send(GEN + "1_on")
    c.read("alt1_no_field", 2.5)
    c.send(BAT + "1_on")
    c.read("bat1_on", 3)


def restore(c):
    """Leave the aircraft as the next card expects it, whatever failed."""
    errors = c.log["restore_errors"] = []
    after = [t.MOD + "cb_reset"]
    if c.args.engine:
        after += [BAT + "1_on", BAT + "2_on", GEN + "1_on", GEN + "2_on"]
    else:
        after += ["sim/systems/avionics_off", "sim/lights/nav_lights_off", BAT + "1_off", BAT + "2_off"]
    try:
        if c.args.engine:
            c.api.set_dataref(t.THROTTLE, 0.)
        if c.api.get_scalar(t.MOD + "ground_power"):
            after.insert(0, t.MOD + "ground_power")
        c.send(*after)
        if not c.args.engine:
            c.read("restored")
    except Exception as exc:
        errors.append(repr(exc))
    finally:
        t.pause(c.api, True, 10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--engine", action="store_true", help="Alternator checks with the engine running")
    parser.add_argument("--check-sensors", action="store_true", help="Check each ADAHRS in the cold drill")
    parser.add_argument("--shots", type=Path, help="X-Plane root, for pictures of the Systems and breaker windows")
    args = parser.parse_args()
    if args.check_sensors and (args.engine or args.version < 139):
        parser.error("--check-sensors needs the 1.39F or newer cold test")
    refs = REFS.copy()
    if args.check_sensors:
        for i, suffix in ((1, ""), (2, "_2")):
            refs["adc"+str(i)] = FAIL + "rel_adc_comp" + suffix
            refs["ahrs"+str(i)] = FAIL + "rel_g_arthorz" + suffix
            refs["sensor_amps"+str(i)] = t.MOD + f"cb_adahrs{i}_amps"
    args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, engine=args.engine, datarefs=refs,
               request=scene(args.acf, args.engine), errors=[])
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            card.refs = refs
            card.verify()
            api.require_datarefs(refs.values())
            if set(COMMANDS).difference(api.commands):
                raise RuntimeError(f"Missing commands {sorted(set(COMMANDS).difference(api.commands))}")
            if args.engine:
                api.set_dataref("sim/cockpit2/controls/parking_brake_ratio", 1.)
                api.set_dataref(t.THROTTLE, 0.)
            t.pause(api, False, 120)
            try:
                time.sleep(3)
                (engine if args.engine else cold)(card)
            finally:
                restore(card)
            table = ENGINE if args.engine else COLD
            log["errors"] = judge(table, card.samples) + trends(card.samples, args.engine) + log["restore_errors"]
            if args.check_sensors:
                log["errors"].extend(judge(sensor_limits(), card.samples))
            log["status"] = "fail" if log["errors"] else "pass"
            # Stretches the plugin sat out (a hitch over a second). The network must survive them.
            log["interruptions"] = max(s["electrics_interruptions"] for s in card.samples.values())
            print("interruptions", log["interruptions"], flush=True)
    except Exception as exc:
        log["exception"] = repr(exc)
        raise
    finally:
        (args.out / "electrical.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
        for line in log["errors"]:
            print("FAIL", line)
        print(log["status"], args.out)
    return 1 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
