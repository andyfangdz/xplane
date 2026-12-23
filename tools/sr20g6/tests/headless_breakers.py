"""Circuit-breaker scenarios (electrics.md). See headless.py.

Every one of the 47 panel breakers is pulled and reset on its own, on the
ground with the engine stopped and both batteries and the avionics on (the
state breaker_card.py sets up in the simulator), and the failure flags and
plugin datarefs it changes are compared with TABLE, both ways: what should
change does, and nothing else does. Further scenarios cover two-feed units,
a whole bus, a failure the pilot set first, several breakers at once, a short
that trips again, pause, replay, enabled, another aircraft and a new flight.
The host does not answer a failure flag: these prove what the plugin writes.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import breaker_panel  # noqa: E402

FAIL = "sim/operation/failures/rel_"
FLAGS = ("adc_comp adc_comp_2 auto_servos batter0 batter1 clights com1 com2 dme ele_fuepmp0 esys esys2 esys3 "
         "FF_ind0 flap_act fuepmp0 g_arthorz g_arthorz_2 g_fuel g_gea g_gia1 g_gia2 g_mfd g_pfd genera0 genera1 "
         "HVAC ice_pitot_heat1 lites_ins lites_land lites_nav lites_strobe marker otto stall_warn "
         "startr0 trim_ail trim_elv xpndr ss_ahz ss_alt ss_asi").split()
EQUIPMENT = ("conv_lights cabin_fan mfd_fan pfd_fan evs usb ice_light keypads audio datalink "
             "traffic").split()
FIELD = ["pfd_fan_fail", "mfd_fan_fail", "standby_showing", "standby_failed"] + [f"{k}_powered" for k in EQUIPMENT]


def ref(name):
    return FAIL + name if name in FLAGS else "@" + name


# Parked, engine stopped, batteries and avionics on: the simulator card's state.
COLD = {
    "flightmodel/engine/ENGN_running": ("int_array", [0]),
    "flightmodel/engine/ENGN_tacrad": ("float_array", [0]),
    "flightmodel/engine/ENGN_FF_": ("float_array", [0]),
    "flightmodel/engine/ENGN_oil_press_psi": ("float_array", [0]),
    "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [60]),
    "cockpit2/engine/actuators/ignition_key": ("int_array", [0]),
    "flightmodel/failures/onground_any": ("int", 1),
    "flightmodel/position/true_airspeed": ("float", 0),
    "cockpit2/electrical/bus_volts": ("float_array", [24, 23.3, 24]),
    "cockpit2/electrical/generator_amps": ("float_array", [0, 0]),
    # A runway start in X-Plane turns the landing light on; the card ran there.
    "cockpit2/switches/landing_lights_on": ("int", 1),
}

# What pulling each breaker changes in that state: X-Plane failure flags at 6,
# plugin datarefs at the value shown. Everything not listed must stay put.
# Based on 47 pulls in 1.24 k124a, with independent ADAHRS in 1.39F.
DARK = {k: 0 for k in ("audio_powered", "datalink_powered", "traffic_powered")}
TABLE = {
    "ac_compr": {"HVAC": 6}, "ac_cond": {"HVAC": 6}, "cabin_air": {"HVAC": 6},
    "cabin_fan": {"HVAC": 6, "cabin_fan_powered": 0},
    "adahrs1": {"adc_comp": 6, "g_arthorz": 6},
    "adahrs2": {"adc_comp_2": 6, "g_arthorz_2": 6},
    "alt1": {}, "alt2": {}, "ess_power": {}, "starter": {},
    "mfd_a": {}, "mfd_b": {}, "pfd_a": {}, "pfd_b": {}, "stby_a": {}, "stby_b": {},
    "ap_servos": {"auto_servos": 6},
    "audio": {"marker": 6, "audio_powered": 0},
    "avionics": {"dme": 6, "marker": 6, "xpndr": 6, **DARK},
    "bat2": {"batter1": 6},
    "cabin_lights": {"clights": 6, "lites_ins": 6},
    "com1": {"com1": 6}, "com2": {"com2": 6}, "dme": {"dme": 6}, "xpndr": {"xpndr": 6},
    "conv_lights": {"conv_lights_powered": 0}, "datalink": {"datalink_powered": 0},
    "evs": {"evs_powered": 0}, "ice": {"ice_light_powered": 0}, "traffic": {"traffic_powered": 0},
    "usb": {"usb_powered": 0},
    "fan1": {"mfd_fan_fail": 1, "mfd_fan_powered": 0},
    "fan2": {"pfd_fan_fail": 1, "pfd_fan_powered": 0},
    "flaps": {"flap_act": 6}, "fuel_qty": {"g_fuel": 6}, "gea": {"g_gea": 6},
    "gia1": {"g_gia1": 6}, "gia2": {"g_gia2": 6},
    "keypads": {"otto": 6, "keypads_powered": 0},
    "landing": {"lites_land": 6}, "nav": {"lites_nav": 6}, "strobe": {"lites_strobe": 6},
    "pitch_trim": {"trim_elv": 6}, "roll_trim": {"trim_ail": 6},
    "pitot": {"ice_pitot_heat1": 6}, "pump": {"ele_fuepmp0": 6}, "stall": {"stall_warn": 6},
}
REST = {**{f: 0 for f in FLAGS}, "pfd_fan_fail": 0, "mfd_fan_fail": 0, "standby_showing": 1,
        "standby_failed": 0, **{f"{k}_powered": 1 for k in EQUIPMENT}}
SETTLE = """
wait 1
cmd sim/electrical/battery_1_on
cmd sim/electrical/battery_2_on
cmd sim/systems/avionics_on
wait 8
"""


def expect_all(want):
    return "".join(f"expect {ref(k)} {v} {v}\n" for k, v in want.items())


def state(changes):
    return {**REST, **changes}


def keys():
    return [k for k, *_ in breaker_panel.layout()]


def scenarios(host):
    one_at_a_time(host)
    two_feeds(host)
    split_sensors(host)
    whole_bus(host)
    pilot_failure(host)
    several(host)
    shorts(host)
    lifecycle(host)


def one_at_a_time(host):
    missing = sorted(set(keys()) ^ set(TABLE))
    script = SETTLE + "expect @electrics_ready 1 1\n" + expect_all(REST)
    for key in keys():
        script += f"echo pull {key}\ncmd @cb_{key}\nwait 1.2\nexpect @cb_{key}_open 1 1\n"
        script += f"dump pulled_{key}.tsv " + " ".join(ref(k) for k in REST) + "\n"
        script += expect_all(state(TABLE.get(key, {})))
        script += f"cmd @cb_reset\nwait 1.2\nexpect @breakers_open 0 0\n" + expect_all(REST)
        # The standby restarts after its own breakers (five-second test).
        script += "wait 6\n" if key.startswith("stby") else ""
    r = host.run("each_breaker_alone", script, seeds=COLD, timeout=120)
    r.need(not missing, f"TABLE and the panel differ: {missing}")


def two_feeds(host):
    # The displays and standby lose aircraft power only with both feeds out.
    script = SETTLE
    for a, b, flags in (("pfd_a", "pfd_b", {"g_pfd": 6}), ("mfd_a", "mfd_b", {"g_mfd": 6})):
        script += f"cmd @cb_{a}\nwait 1\n" + expect_all(REST)
        script += f"cmd @cb_{b}\nwait 1\n" + expect_all(state(flags))
        script += "cmd @cb_reset\nwait 1\n" + expect_all(REST)
    script += """cmd @cb_stby_a
cmd @cb_stby_b
wait 1
expect @standby_on_battery 1 1
expect @standby_showing 1 1
cmd @cb_reset
wait 7
expect @standby_on_battery 0 0
"""
    host.run("two_feed_units", script, seeds=COLD)


def split_sensors(host):
    first, second = TABLE["adahrs1"], TABLE["adahrs2"]
    script = SETTLE
    for cb, flags in (("adahrs1", first), ("adahrs2", {**first, **second}),
                      ("adahrs1", second), ("adahrs2", {})):
        script += f"cmd @cb_{cb}\nwait 1\n" + expect_all(state(flags))
    script += f"""set {FAIL}adc_comp 3
set {FAIL}g_arthorz_2 6
cmd @cb_adahrs1
cmd @cb_adahrs2
wait 1
""" + expect_all(state({**first, **second, "adc_comp": 3}))
    script += "cmd @cb_reset\nwait 1\n" + expect_all(state({"adc_comp": 3, "g_arthorz_2": 6}))
    host.run("independent_sensors", script, seeds=COLD)


def whole_bus(host):
    # ESSENTIAL POWER and AVIONICS feed whole buses: everything behind goes.
    host.run("avionics_bus", SETTLE + """cmd @cb_avionics
wait 1
expect @bus_avionics_volts 0 0
""" + expect_all(state(TABLE["avionics"])) + "cmd @cb_reset\nwait 1\n" + expect_all(REST), seeds=COLD)


def pilot_failure(host):
    # A failure the pilot set first is the pilot's: pulling and resetting the
    # breaker, and disabling the plugin, must leave it set.
    script = SETTLE + f"""set {FAIL}com1 6
wait 0.5
cmd @cb_com1
wait 1
expect {FAIL}com1 6 6
cmd @cb_reset
wait 1
expect {FAIL}com1 6 6
cmd @cb_com1
wait 1
set @enabled 0
wait 0.5
expect {FAIL}com1 6 6
set @enabled 1
wait 1
expect {FAIL}com1 6 6
cmd @cb_reset
wait 1
expect {FAIL}com1 6 6
set {FAIL}com1 0
wait 1
expect {FAIL}com1 0 0
set {FAIL}ss_ahz 6
wait 0.5
cmd @standby_fail
wait 1
cmd @cb_reset
wait 7
expect {FAIL}ss_ahz 6 6
"""
    host.run("pilot_failure_survives", script, seeds=COLD)


def several(host):
    pulled = ("nav", "com2", "fan1", "keypads", "stall")
    script = SETTLE + "".join(f"cmd @cb_{k}\n" for k in pulled) + "wait 1\n"
    want = {}
    for k in pulled:
        want.update(TABLE[k])
    script += expect_all(state(want)) + f"expect @breakers_open {len(pulled)} {len(pulled)}\n"
    # Reset one by one with its own command: each puts back only its own.
    script += "cmd @cb_nav\nwait 1\nexpect " + ref("lites_nav") + " 0 0\nexpect " + ref("com2") + " 6 6\n"
    script += "cmd @cb_reset\nwait 1\n" + expect_all(REST) + "expect @breakers_open 0 0\n"
    host.run("several_open", script, seeds=COLD)


def shorts(host):
    # A short behind a breaker trips it again as soon as it is reset.
    host.run("short_trips_again", SETTLE + """cmd @short_com1
wait 1
expect @short_com1 1 1
expect @cb_com1_open 2 2
expect sim/operation/failures/rel_com1 6 6
cmd @cb_com1
wait 1
expect @cb_com1_open 2 2
expect sim/operation/failures/rel_com1 6 6
cmd @cb_reset
wait 1
expect @short_com1 0 0
expect @breakers_open 0 0
""" + expect_all(REST), seeds=COLD)


def lifecycle(host):
    both = state({**TABLE["com1"], **TABLE["fan2"]})
    pull = "cmd @cb_com1\ncmd @cb_fan2\nwait 1\n" + expect_all(both)
    # Breakers stay out through a pause and act again after it.
    host.run("pause_keeps_breakers", SETTLE + pull + """set sim/time/paused 1
wait 5
expect @cb_com1_open 1 1
expect @cb_fan2_open 1 1
set sim/time/paused 0
wait 1
""" + expect_all(both) + "cmd @cb_reset\nwait 1\n" + expect_all(REST), seeds=COLD)
    # Replay and disabling hand every flag back and start the electrics afresh:
    # the breakers are in again when the plugin resumes.
    for name, off, on in (("replay_hands_back", "set sim/operation/prefs/replay_mode 1",
                           "set sim/operation/prefs/replay_mode 0"),
                          ("enabled_off_hands_back", "set @enabled 0", "set @enabled 1")):
        host.run(name, SETTLE + pull + off + "\nwait 1\n" + expect_all({f: 0 for f in FLAGS}) + on
                 + "\nwait 8\nexpect @breakers_open 0 0\n" + expect_all(REST)
                 + "cmd @cb_com1\nwait 1\n" + expect_all(state(TABLE["com1"]))
                 + "cmd @cb_reset\nwait 1\n" + expect_all(REST), seeds=COLD)
    host.run("new_flight_closes_breakers", SETTLE + pull + """cmd sim/operation/reset_flight
wait 1
expect @breakers_open 0 0
expect @cb_com1_open 0 0
""" + expect_all({f: 0 for f in FLAGS}), seeds=COLD)
    host.run("other_aircraft_untouched", SETTLE + "cmd @cb_com1\nwait 1\n"
             + expect_all({f: 0 for f in FLAGS}), seeds=COLD, acf="Cirrus SR22.acf")
    # The landing light fails only while its switch asks for light.
    host.run("landing_light_switch_off", SETTLE + "cmd @cb_landing\nwait 1\n"
             + expect_all(REST), seeds={**COLD, "cockpit2/switches/landing_lights_on": ("int", 0)})