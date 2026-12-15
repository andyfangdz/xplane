"""The ground checklists from cold and dark to shut down (POH 4-10 to 4-14, 4-22, 4-23). See headless.py.

`checklist_card.py` flies the same order in X-Plane. Here the engine and the
switches are played by writing what X-Plane would read back, so the scenarios
prove the alerts, the electrical network and the fuel and oil logic stage by
stage: which crew alerting messages stand, and that none is left at the
takeoff check but the parking brake. The last scenarios raise the bus voltage
messages from the network itself.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cas_card as cas  # noqa: E402

RAD = 3.14159265 / 30
KEY = "sim/cockpit2/engine/actuators/ignition_key[0]"
STARTER = "sim/cockpit2/engine/actuators/starter_hit[0]"
RUNNING = "sim/flightmodel/engine/ENGN_running[0]"
TACH = "sim/flightmodel/engine/ENGN_tacrad[0]"
OIL = "sim/cockpit2/engine/indicators/oil_pressure_psi[0]"
OIL_RAW = "sim/flightmodel/engine/ENGN_oil_press_psi[0]"
FLOW = "sim/flightmodel/engine/ENGN_FF_[0]"
FLAPS = "sim/cockpit2/controls/flap_system_deploy_ratio"
PARK = "sim/flightmodel/controls/parkbrake"
PITOT = "sim/cockpit2/ice/ice_pitot_heat_on_pilot"
BATTERY = "sim/cockpit2/electrical/battery_on"
GENERATOR = "sim/cockpit2/electrical/generator_on"
AVIONICS = "sim/cockpit2/switches/avionics_power_on"
VOLTS = "@m1_volts @m2_volts @ess_volts"
LINE_REFS = " ".join(f"@cas_line_{i}" for i in range(cas.LINES))

COLD = {
    "flightmodel/engine/ENGN_running": ("int_array", [0]),
    "flightmodel/engine/ENGN_tacrad": ("float_array", [0]),
    "flightmodel/engine/ENGN_FF_": ("float_array", [0]),
    "flightmodel/engine/ENGN_oil_press_psi": ("float_array", [0]),
    "cockpit2/engine/indicators/oil_pressure_psi": ("float_array", [0]),
    "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [59]),
    "cockpit2/engine/actuators/ignition_key": ("int_array", [0]),
    "cockpit2/electrical/battery_on": ("int_array", [0, 0]),
    "cockpit2/electrical/generator_on": ("int_array", [0, 0]),
    "cockpit2/electrical/generator_amps": ("float_array", [0, 0]),
    "cockpit2/switches/avionics_power_on": ("int", 0),
    "flightmodel/failures/onground_any": ("int", 1),
    "flightmodel/position/true_airspeed": ("float", 0),
    "flightmodel/controls/parkbrake": ("float", 1),
    "cockpit2/controls/flap_system_deploy_ratio": ("float", 0),
    "weather/aircraft/temperature_ambient_deg_c": ("float", 15),
    "flightmodel/weight/m_fuel": ("float_array", [49, 49]),
}


def both(ref, on):
    """The host's switch commands move nothing, so the switches are set."""
    return f"set {ref}[0] {on}\nset {ref}[1] {on}\n"


def engine(rpm, psi, flow=.0015):
    return f"""set {RUNNING} {int(rpm > 0)}
set {TACH} {rpm * RAD}
set {OIL} {psi}
set {OIL_RAW} {psi}
set {FLOW} {flow if rpm else 0}
"""


# Stage, what the pilot does, seconds until the stage is read, messages that
# must stand (exactly).
STAGES = [
    ("dark", "", 3, None),
    ("batteries on", both(BATTERY, 1), 25,
     {"OIL PRESS", "AVIONICS OFF", "PARK BRAKE"}),
    ("engine running, alternators off", f"set {KEY} 3\n" + engine(1000, 62), 25,
     {"AVIONICS OFF", "PARK BRAKE"}),
    ("alternators and avionics on", both(GENERATOR, 1) + f"set {AVIONICS} 1", 25, {"PARK BRAKE"}),
    ("run-up, flaps 50", f"set {FLAPS} .5\nset {PITOT} 1\n" + engine(2200, 75, .003), 8, {"PARK BRAKE"}),
    ("takeoff check", f"set {PITOT} 0\n" + engine(730, 58), 8, {"PARK BRAKE"}),
    ("takeoff power, brakes released", f"set {PARK} 0\n" + engine(2690, 78, .0138), 8, set()),
    ("after landing", f"set {FLAPS} 0\n" + engine(1000, 60), 8, set()),
    ("engine stopped, switches on", f"set {PARK} 1\n" + engine(0, 0) + f"set {KEY} 0", 8, {"OIL PRESS", "PARK BRAKE"}),
    ("all switches off", f"set {AVIONICS} 0\n" + both(GENERATOR, 0) + both(BATTERY, 0), 5, None),
]
# Bus messages with the alternators off or dead depend on the batteries'
# charge, so they are named here and checked in their own scenarios.
BUS = {"M BUS 1", "M BUS 2", "ESS BUS", "ALT 1", "ALT 2", "BATT 1"}


def decode(row):
    """Messages in a trace row: {name: level}."""
    out = {}
    for value in row:
        n = int(value or 0)
        if n:
            out[cas.NAMES[n % 100 - 1]] = n % 1000 // 100
    return out


def at(rows, when):
    return decode(min(rows, key=lambda r: abs(r[0] - when))[1:])


def scenarios(host):
    ground_checklists(host)
    bus_messages(host)


def ground_checklists(host):
    script, marks, now = f"trace lines.tsv 0.25 {LINE_REFS} {VOLTS}\n", [], 0.0
    for name, actions, seconds, want in STAGES:
        script += f"{actions}\nwait {seconds}\n"
        now += seconds
        marks.append((name, now - .3, want))
    r = host.run("cold_dark_to_shutdown", script + "trace_off\n", seeds=COLD)
    rows = [[0.0 if v is None else v for v in row] for row in r.trace("lines.tsv")]
    for name, when, want in marks:
        row = min(rows, key=lambda x: abs(x[0] - when))
        shown = decode(row[1:1 + cas.LINES])
        print(f"    {name:34} {row[-3]:5.1f} {row[-2]:5.1f} {row[-1]:5.1f} V  {', '.join(shown) or '-'}")
        if want is None:
            r.need(not shown, f"{name}: {sorted(shown)} with the displays dark")
        else:
            r.need(set(shown) - BUS == want, f"{name}: {sorted(shown)}, want {sorted(want)}")
        if want is not None and name.startswith(("alternators", "run-up", "takeoff", "after")):
            r.need(not set(shown) & BUS, f"{name}: {sorted(set(shown) & BUS)} with both alternators on")


def bus_messages(host):
    """M BUS and ESS BUS from the electrical network (POH 2-11: green 24.5 to 32 V)."""
    flying = {**COLD, "flightmodel/failures/onground_any": ("int", 0), "flightmodel/position/true_airspeed": ("float", 70),
              "flightmodel/controls/parkbrake": ("float", 0), "cockpit2/electrical/battery_on": ("int_array", [1, 1]),
              "cockpit2/electrical/generator_on": ("int_array", [1, 1]), "cockpit2/switches/avionics_power_on": ("int", 1),
              "cockpit2/engine/actuators/ignition_key": ("int_array", [3])}
    refs = f"{LINE_REFS} {VOLTS} @m1_alert @m2_alert @ess_alert"
    buses = ("M BUS 1", "M BUS 2", "ESS BUS")

    def look(r, name, when):
        rows = [[0.0 if v is None else v for v in row] for row in r.trace(name)]
        row = min(rows, key=lambda x: abs(x[0] - when))
        shown, volts, alert = decode(row[1:1 + cas.LINES]), row[-6:-3], row[-3:]
        print(f"    {r.folder.name:34} t={row[0]:6.1f} {volts[0]:5.1f} {volts[1]:5.1f} {volts[2]:5.1f} V  "
              + (", ".join(f"{k}:{v}" for k, v in shown.items()) or "-"))
        for bus, v, level in zip(buses, volts, alert):
            low, high = v < 24.5, v > 32
            want = 3 if high or (low and bus == "ESS BUS") else 2 if low else 0
            r.need(level == want, f"{bus} at {v:.1f} V: level {level:.0f}, want {want}")
            r.need(shown.get(bus, 0) == want, f"{bus} at {v:.1f} V: shows {shown.get(bus, 0)}, want {want}")
        return shown, volts

    setup = engine(2500, 75, .0138) + "wait 25\n"
    r = host.run("both_alternators_lost", f"trace bus.tsv 0.5 {refs}\n" + setup + both(GENERATOR, 0) + "wait 840\n"
                 + both(GENERATOR, 1) + "wait 60\ntrace_off\n", seeds=flying)
    shown, _ = look(r, "bus.tsv", 24)
    r.need(not shown, f"cruise: {sorted(shown)}")
    _, volts = look(r, "bus.tsv", 862)
    r.need(min(volts) < 24.5, f"both alternators off for 14 minutes: {volts}")
    shown, _ = look(r, "bus.tsv", 924)
    r.need(not set(shown) & set(buses), f"alternators back: {sorted(shown)}")
    r = host.run("overvoltage_without_trip", f"trace bus.tsv 0.5 {refs}\n" + setup
                 + "cmd @fault_no_trip\ncmd @fault_alt1_volts\nwait 30\ntrace_off\n", seeds=flying)
    _, volts = look(r, "bus.tsv", 54)
    r.need(max(volts) > 32, f"overvoltage fault: {volts}")
