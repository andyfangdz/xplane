"""Check the 1.18 displays on the paused, stationary aircraft left by idle.py."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import time

import capture
import lifecycle
import trial as t
from release import VERSION

PFD = "sim/GPS/g1000n1_popup"
MFD = capture.MFD
BACKUP = "sim/GPS/G1000_display_reversion"
ENGINE = "sim/GPS/g1000n3_softkey1"
ENTER = "sim/GPS/g1000n3_ent"
COMPARE = t.MOD + "compare"
TOGGLE = t.MOD + "toggle_eis"
FAULTS = {k: "sim/operation/failures/rel_g_" + k for k in ("mfd", "pfd", "gea")}
REFS = dict(FAULTS, paused=t.PAUSED, running=t.REFS["running"], speed=t.POS+"groundspeed",
            contact="sim/flightmodel2/gear/on_ground", seconds=t.REFS["time"],
            avionics="sim/cockpit2/switches/avionics_power_on", bus="sim/cockpit2/electrical/bus_volts",
            backup="sim/cockpit2/EFIS/G1000_reversionary_mode", mode=capture.EIS,
            pilot_overlay="sim/cockpit/g1000/g1000_n1_overlay",
            overlay="sim/cockpit/g1000/g1000_n2_overlay")
REFS.update({name: t.MOD+name for name in (
    "version", "enabled", "eis_registered", "eis_selected", "eis_compact_draws", "eis_full_draws",
    "eis_pfd_draws", "eis_backup_draws", "eis_fuel_stage", "eis_assist", "eis_declutter")})


def run(api, args, log):
    api.refresh_catalogs()
    lifecycle.verify_aircraft(api, args.acf)
    api.require_datarefs(REFS.values())
    for name in (PFD, MFD, BACKUP, ENGINE, ENTER, COMPARE, TOGGLE, capture.SHOT):
        if name not in api.commands:
            raise RuntimeError(f"Missing command {name}")

    def observe(label):
        raw = api.get_batch(REFS.values())
        s = {k: raw[r][:3] if isinstance(raw[r], list) else raw[r] for k, r in REFS.items()}
        log["observations"].append(dict(label=label, **s))
        if (s["version"] != args.version or not s["enabled"] or not s["eis_registered"]
                or s["running"][0] != 1 or s["speed"] > .25 or s["contact"] != [1, 1, 1]):
            raise RuntimeError(f"{label} requires a stationary Field Edition with the engine running")
        return s

    def command(name, delay=.65):
        api.command(name, .2)
        time.sleep(delay)

    def ready():
        deadline = time.monotonic() + 45
        confirmed = False
        while time.monotonic() < deadline:
            s = observe("waiting")
            if any(s[k] for k in FAULTS):
                raise RuntimeError("A display failure is still active")
            if s["backup"] == [0, 0] and s["overlay"] == s["pilot_overlay"] == s["mode"] == 0:
                return s
            if s["overlay"] == -1 and not confirmed:
                command(ENTER)
                confirmed = True
            time.sleep(.6)
        raise TimeoutError("Normal PFD and MFD did not return")

    @contextmanager
    def temporary(command_name, key, value):
        before = api.get_raw(REFS[key])
        try:
            command(command_name, 1.)
            if api.get_raw(REFS[key]) != value:
                raise RuntimeError(f"Expected {key} = {value}")
            yield
        finally:
            if api.get_raw(REFS[key]) != before:
                command(command_name, 1.)
            if api.get_raw(REFS[key]) != before:
                raise RuntimeError(f"Could not restore {key}")

    @contextmanager
    def failure(key):
        ref = FAULTS[key]
        if api.get_scalar(ref) != 0:
            raise RuntimeError(f"Pre-existing failure for {key}")
        try:
            api.set_dataref(ref, 6)
            time.sleep(1.6 if key == "gea" else 3.1)
            s = observe(key+"_fault")
            if s[key] != 6 or (key != "gea" and s["backup"] != [1, 1]):
                raise RuntimeError(f"Missing {key} failure or reversion")
            yield
        finally:
            api.set_dataref(ref, 0)
            time.sleep(1.)
            if observe(key+"_cleared")[key] != 0:
                raise RuntimeError(f"Could not clear {key}")

    def shot(label, window, draws=None, stopped=()):
        before = observe(label+"_before")
        command(window)
        try:
            after = observe(label)
            capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, label, log, paused=False)
            if draws and after[draws] <= before[draws]:
                raise RuntimeError(f"{label} did not advance {draws}")
            for key in stopped:
                if after[key] != before[key]:
                    raise RuntimeError(f"Unexpected {key} during {label}")
        finally:
            command(window)

    initial = observe("initial")
    if (not initial["paused"] or not initial["eis_selected"] or initial["mode"] or
            any(initial[k] for k in (*FAULTS, "eis_fuel_stage", "eis_assist", "eis_declutter"))):
        raise RuntimeError("Begin paused after idle.py, with no faults or active EIS edit")
    try:
        t.pause(api, False, 10)
        ready()
        shot("normal", MFD, "eis_compact_draws")
        shot("normal_pfd", PFD, stopped=("eis_pfd_draws",))
        with temporary(TOGGLE, "eis_selected", 0):
            shot("stock", MFD, stopped=("eis_compact_draws",))
        shot("compare", COMPARE)
        with temporary(ENGINE, "mode", 3):
            shot("engine", MFD, "eis_full_draws")
            with failure("gea"):
                shot("gea_failed", MFD, "eis_full_draws")
            shot("gea_restored", MFD, "eis_full_draws")
        with failure("gea"):
            shot("gea_strip", MFD, "eis_compact_draws")
        with temporary(BACKUP, "backup", [1, 1]):
            shot("backup_mfd", MFD, "eis_backup_draws")
            shot("backup_pfd", PFD, "eis_pfd_draws")
        for failed, dead, live, draws, stopped in (
                ("mfd", MFD, PFD, "eis_pfd_draws", "eis_backup_draws"),
                ("pfd", PFD, MFD, "eis_backup_draws", "eis_pfd_draws")):
            with failure(failed):
                shot(failed+"_survivor", live, draws, (stopped,))
                shot(failed+"_failed", dead, stopped=(stopped,))
            ready()
        shot("restored_pfd", PFD, stopped=("eis_pfd_draws",))
        shot("restored_mfd", MFD, "eis_compact_draws")
    finally:
        t.pause(api, True, 10)
        final = observe("restored")
        for key in (*FAULTS, "paused", "avionics", "mode", "eis_selected", "eis_fuel_stage"):
            if final[key] != initial[key]:
                raise RuntimeError(f"Unexpected final {key}")
    if final["backup"] != [0, 0]:
        raise RuntimeError("Backup is still active")
    log["status"] = "captured"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", captures={}, observations=[], refs=REFS)
    with (args.out/"results.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=16, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
