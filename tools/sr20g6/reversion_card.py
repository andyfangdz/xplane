"""Observe the native ADC and AHRS reversion commands on a parked Field trial.

Begin on the ordinary PFD with popups closed. The sensor keys at the end
restore the trial's primary sources regardless of what a command toggled.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import adahrs_card as a
import backup_card as b
import trial as t


REVERT = {name: "sim/instruments/"+name+"_rev" for name in ("adc", "ahrs")}
PRIMARY = (3, 6)


def run(api, args, log):
    args.messages = False
    c = b.Displays(api, args, log)
    c.refs.update(a.EXTRA)
    c.refs.update({"gyro_flag": "sim/cockpit/gyros/gyr_flag",
                   "spin": "sim/cockpit/gyros/gyr_spin"})
    for side in ("pilot", "copilot"):
        for gauge in ("airspeed_kts", "altitude_ft", "pitch_AHARS_deg",
                      "roll_AHARS_deg", "heading_AHARS_deg_mag"):
            name = gauge+"_"+side
            c.refs[name] = "sim/cockpit2/gauges/indicators/"+name
        name = "barometer_setting_in_hg_"+side
        c.refs[name] = "sim/cockpit2/gauges/actuators/"+name
    for k in (*a.MONITORS, "ahrs_auto"):
        if t.MOD+k in api.datarefs:
            c.refs[k] = t.MOD+k
    api.require_datarefs(c.refs.values())
    b.require(set(REVERT.values()) <= set(api.commands), "No native reversion commands")
    first = c.read("initial")
    b.require(first["paused"] and not any(first[k] for k in a.PRISTINE)
              and not first["mode"] and not first["eis_fuel_stage"] and first["standby_showing"]
              and first["backup"] == [0, 0] and not first["pilot_overlay"],
              "Requires healthy paused idle")

    def press(*keys):
        for code in keys:
            c.command(b.key(b.PILOT, code), .35)

    def observe(label, lost=()):
        time.sleep(.55)
        s = c.shot(label)
        b.require(not s["breakers_open"] and s["standby_showing"] and not s["standby_failed"]
                  and not s["pilot_overlay"] and s["backup"] == [0, 0] and not s["paused"]
                  and all(s[k] == (6 if k in lost else 0) for pair in a.UNITS for k in pair),
                  "Sensor input state changed at "+label)

    try:
        t.pause(api, False, 10)
        c.normal()
        with c.window(b.PILOT):
            press(3)
            try:
                observe("before")
                press(*PRIMARY)
                observe("primary")
                for name, cmd in REVERT.items():
                    c.command(cmd)
                    try:
                        observe(name+"_once")
                    finally:
                        c.command(cmd)
                    observe(name+"_twice")
                    press(*PRIMARY)
                press(4, 7)
                observe("manual_two")
                press(*PRIMARY)
                for name, cmd in REVERT.items():
                    fault = name+"1"
                    with c.failure(fault):
                        observe(fault+"_lost", [fault])
                        c.command(cmd)
                        try:
                            observe(fault+"_once", [fault])
                        finally:
                            c.command(cmd)
                        observe(fault+"_twice", [fault])
                    observe(fault+"_back")
                    press(*PRIMARY)
                observe("recovered")
            finally:
                press(*PRIMARY, 11)
            observe("returned")

        def select(unit, label, keys=()):
            with c.window(unit):
                c.command(b.key(unit, 3))
                try:
                    for code in keys:
                        c.command(b.key(unit, code))
                    c.shot(label)
                finally:
                    c.command(b.key(unit, 11))

        # Does a source change on one combined display also move the
        # other's softkey highlight? Observe both before restoring each.
        with c.backup():
            try:
                select(b.PILOT, "backup_pilot_two", (4, 7))
                select(b.MULTI, "backup_multi_after_pilot")
                if "adc_source" in c.refs:
                    for side in ("adc1", "adc2"):
                        with c.failure(side):
                            select(b.PILOT, "backup_pilot_"+side)
                            select(b.MULTI, "backup_multi_"+side)
                select(b.MULTI, "backup_multi_mixed", (4, 6))
                select(b.PILOT, "backup_pilot_after_multi")
            finally:
                select(b.MULTI, "backup_multi_back", PRIMARY)
                select(b.PILOT, "backup_pilot_back", PRIMARY)
        select(b.PILOT, "normal_back", PRIMARY)
    finally:
        t.pause(api, True, 10)
        after = c.read("restored")
        b.require(all(after[k] == first[k] for k in (*a.PRISTINE, "mode", "avionics", "paused",
                  "eis_fuel_stage", "eis_selected", "overlay", "pilot_overlay", "backup", "initial")),
                  "Restoration incomplete")
    if "adc_source" in c.refs:
        for row in log["observations"]:
            name = row["label"]
            if name not in log["captures"]:
                continue
            multi_two = name in ("backup_multi_mixed", "backup_pilot_after_multi")
            pfd_two = name == "manual_two" or (name.startswith("backup_") and not name.endswith("pilot_back"))
            source = (2, 2) if pfd_two else (1, 1)
            targets = (*source, 2 if multi_two else 1, 1)
            actual = tuple(row[key] for key in a.MONITORS[:4])
            b.require(actual == targets, f"Tracked selection at {name} {actual} expected {targets}")
    log["status"] = "observations_only"


def exercise(action, filename, source, description):
    """Bounded harness entry point shared by the two native key drills."""
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    args = p.parse_args()
    if not t.field_trial(args.acf, args.version):
        p.error("Use a dedicated systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", observations=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest())
    with (args.out/filename).open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                action(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    exercise(run, "reversion.json", __file__, __doc__)
