"""Diagnostic: what X-Plane's own electrical network does on this aircraft and
which of its values a plugin can drive. Parked, in a dedicated Field session.

Records labelled samples to busprobe.json. Nothing here is a pass or a fail.
Run with --engine for a second flight with the engine idling on the runway.
"""
import argparse
import base64
import json
from pathlib import Path
import time

import trial as t

E2 = "sim/cockpit2/electrical/"
FAIL = "sim/operation/failures/"
REFS = {
    "paused": t.PAUSED, "seconds": t.REFS["time"], "running": t.REFS["running"],
    "speed": t.POS + "groundspeed", "rpm": t.MOD + "rpm",
    "bus_v": E2 + "bus_volts", "load_a": E2 + "bus_load_amps", "plugin_a": E2 + "plugin_bus_load_amps",
    "battery_on": E2 + "battery_on", "battery_a": E2 + "battery_amps",
    "battery_v": E2 + "battery_voltage_actual_volts",
    "charge_wh": "sim/cockpit/electrical/battery_charge_watt_hr",
    "generator_on": E2 + "generator_on", "generator_a": E2 + "generator_amps",
    "generator_v": E2 + "generator_volts", "cross_tie": E2 + "cross_tie",
    "gpu_on": E2 + "GPU_generator_on", "gpu_a": E2 + "GPU_generator_amps", "gpu_v": E2 + "GPU_generator_volts",
    "avionics": "sim/cockpit2/switches/avionics_power_on",
    "esys": FAIL + "rel_esys", "esys2": FAIL + "rel_esys2", "esys3": FAIL + "rel_esys3",
    "screens": E2 + "display_screen_brightness",
    "nav_lamp": "sim/flightmodel2/lights/nav_lights_brightness_ratio",
    "landing_lamp": "sim/flightmodel2/lights/landing_lights_brightness_ratio",
    "pitot_heat": "sim/cockpit2/ice/ice_pitot_heat_on_pilot",
    "com1_power": "sim/cockpit2/radios/actuators/com1_power", "com2_power": "sim/cockpit2/radios/actuators/com2_power",
    "version": t.MOD + "version", "active": t.MOD + "active",
    "pfd_draws": t.MOD + "eis_pfd_draws", "full_draws": t.MOD + "eis_full_draws",
    "compact_draws": t.MOD + "eis_compact_draws", "backup_draws": t.MOD + "eis_backup_draws",
    "m1": t.MOD + "m1_volts", "m2": t.MOD + "m2_volts", "ess": t.MOD + "ess_volts",
}
ACF = "sim/aircraft/view/acf_relative_path"
EXPECTED = [t.PATH]


def verify_aircraft(api):
    raw = api.get_raw(ACF)
    path = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
    if path.split(b"\0")[0].decode().replace("\\", "/") != EXPECTED[0]:
        raise RuntimeError("Wrong aircraft. No changes permitted")


WIDE = {"screens": 4, "nav_lamp": 2, "landing_lamp": 2}


def scene(acf, running):
    return {"data": {
        "aircraft": {"path": acf}, "runway_start": {"airport_id": "KCDW", "runway": "22"},
        "engine_status": {"all_engines": {"running": running}}, "ai_aircraft": [],
        "local_time": {"day_of_year": 150, "time_in_24_hours": 14},
        "weather": {"definition": "vfr_few_clouds", "vertical_speed_in_thermal_in_feet_per_minute": 0,
                    "wave_height_in_meters": 0, "wave_direction_in_degrees": 0,
                    "terrain_state": "dry", "variation_across_region_percentage": 0,
                    "evolution_over_time_enum": "static"}}}


class Probe:
    def __init__(self, api, log):
        self.api, self.log, self.start = api, log, time.monotonic()
        self.refs = {k: v for k, v in REFS.items() if v in api.datarefs}
        log["missing"] = sorted(set(REFS) - set(self.refs))

    def read(self, label, delay=1.0):
        time.sleep(delay)
        raw = self.api.get_batch(self.refs.values())
        row = {}
        for key, name in self.refs.items():
            value = raw[name]
            row[key] = value[:WIDE.get(key, 6)] if isinstance(value, list) else value
        self.log["samples"].append(dict(label=label, wall_s=round(time.monotonic() - self.start, 2), **row))
        print(label, "bus", [round(v, 2) for v in row["bus_v"][:4]], "load", [round(v, 1) for v in row["load_a"][:4]],
              "bat A", [round(v, 1) for v in row["battery_a"][:2]], "bat V", [round(v, 2) for v in row["battery_v"][:2]],
              "gen A", [round(v, 1) for v in row["generator_a"][:2]], flush=True)
        return row

    def put(self, key, value, index=None):
        """Write one value and note whether the simulator accepted the request."""
        ident = self.api.datarefs[REFS[key]]["id"]
        path = f"/datarefs/{ident}/value" + ("" if index is None else f"?index={index}")
        try:
            self.api.request("PATCH", path, {"data": value})
            note = "ok"
        except Exception as exc:  # the answer itself is the finding
            note = repr(exc)[:160]
        self.log["writes"].append(dict(key=key, index=index, value=value, result=note,
                                       wall_s=round(time.monotonic() - self.start, 2)))
        return note

    def command(self, name):
        verify_aircraft(self.api)
        self.api.command(name, .2)


def cold(p):
    api = p.api
    bat = "sim/electrical/battery_"
    p.read("dark")
    p.command(bat + "2_on")
    p.read("bat2_only")
    p.command(bat + "1_on")
    p.read("both", 1.5)
    p.command(bat + "2_off")
    p.read("bat1_only", 1.5)
    for tie in (1, 0):
        p.put("cross_tie", tie)
        p.read(f"bat1_only_tie{tie}")
    p.command(bat + "2_on")
    p.command("sim/systems/avionics_on")
    p.command("sim/lights/nav_lights_on")
    p.command("sim/lights/landing_01_light_on")
    p.read("both_avionics_lights", 2.5)
    # One native bus at a time: failure state 6, then back.
    for n, key in enumerate(("esys", "esys2", "esys3")):
        p.put(key, 6)
        p.read(f"bus{n}_failed_1s", 1.0)
        p.read(f"bus{n}_failed_3s", 2.0)
        p.put(key, 0)
        p.read(f"bus{n}_restored_1s", 1.0)
        p.read(f"bus{n}_restored_6s", 5.0)
    # Direct voltage writes.
    for index, volts in ((1, 0.0), (1, 31.0), (2, 12.0)):
        p.put("bus_v", volts, index)
        p.read(f"bus_v{index}_write_{volts:g}_now", 0.05)
        p.read(f"bus_v{index}_write_{volts:g}_1s", 1.0)
    # Battery 1 charge and terminal voltage.
    for wh in (120.0, 24.0, 6.0, 1.0, 240.0):
        p.put("charge_wh", wh, 0)
        p.read(f"bat1_charge_{wh:g}", 1.5)
    p.put("battery_v", 18.0, 0)
    p.read("bat1_volts_write_18_now", 0.05)
    p.read("bat1_volts_write_18_1s", 1.0)
    # A plugin load on each native bus.
    for index in (0, 1, 2):
        p.put("plugin_a", 20.0, index)
        p.read(f"plugin_load_bus{index}", 1.2)
        p.put("plugin_a", 0.0, index)
    p.read("plugin_load_cleared")
    # Ground power.
    p.command("sim/lights/landing_01_light_off")
    p.command("sim/lights/nav_lights_off")
    p.command("sim/systems/avionics_off")
    p.command(bat + "1_off")
    p.command(bat + "2_off")
    p.read("dark_again", 1.5)
    p.put("gpu_on", 1)
    p.read("gpu_only", 1.5)
    p.command(bat + "1_on")
    p.read("gpu_bat1", 1.5)
    p.put("gpu_v", 30.0)
    p.read("gpu_30v", 1.2)
    p.put("gpu_on", 0)
    p.command(bat + "1_off")
    p.read("end", 1.5)


def idling(p):
    """Engine already running on the runway with the parking brake set."""
    p.put("generator_on", 1, 0)
    p.put("generator_on", 1, 1)
    first = p.read("idle", 4.0)
    for lever in (0.15, 0.25, 0.35, 0.45):
        p.api.set_dataref(t.THROTTLE, lever)
        row = p.read(f"lever_{lever:g}", 6.0)
        if row["speed"] > 1.0:
            break
    p.api.set_dataref(t.THROTTLE, 0.0)
    p.read("idle_again", 5.0)
    for index in (0, 1):
        p.put("generator_on", 0, index)
        p.read(f"generator{index}_off", 2.5)
        p.put("generator_on", 1, index)
    p.read("generators_on", 2.5)
    p.command("sim/electrical/battery_1_off")
    p.read("bat1_off_engine_running", 2.5)
    p.command("sim/electrical/battery_2_off")
    p.read("both_off_engine_running", 2.5)
    p.command("sim/electrical/battery_1_on")
    p.command("sim/electrical/battery_2_on")
    p.read("restored", 2.5)
    return first


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", default=t.PATH)
    parser.add_argument("--engine", action="store_true", help="Engine idling instead of cold")
    args = parser.parse_args()
    args.baseline = False
    EXPECTED[0] = args.acf
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", samples=[], writes=[], request=scene(args.acf, args.engine))
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=8) as api:
            t.load(api, args, log)
            verify_aircraft(api)
            if args.engine:
                api.set_dataref("sim/cockpit2/controls/parking_brake_ratio", 1.0)
                api.set_dataref(t.THROTTLE, 0.0)
            probe = Probe(api, log)
            t.pause(api, False, 120)
            try:
                time.sleep(4.0)
                (idling if args.engine else cold)(probe)
                log["status"] = "diagnostic_only"
            finally:
                for key in ("esys", "esys2", "esys3"):
                    probe.put(key, 0)
                for index in (0, 1, 2):
                    probe.put("plugin_a", 0.0, index)
                probe.put("gpu_on", 0)
                if args.engine:
                    api.set_dataref(t.THROTTLE, 0.0)
                t.pause(api, True, 10)
    finally:
        (args.out / "busprobe.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
        print(log["status"], args.out)


if __name__ == "__main__":
    main()
