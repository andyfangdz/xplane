"""Picture the percent power on both displays of a paused flight.

Records the engine state the plugin holds, then pictures the PFD, the MFD
strip and the MFD engine page so the digits on each can be read against it.
Only display pop-ups and the ENGINE softkey are used, and each is put back.
The PFD is also pictured with the simulator running, and the softkey needs
it running, so the flight advances about four seconds in all. Run it on the
paused cruise or climb that a matrix card leaves behind, with its autopilot
still engaged.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import capture
import lifecycle
import trial as t
from release import VERSION

PFD = "sim/GPS/g1000n1_popup"
MFD = capture.MFD
ENGINE = "sim/GPS/g1000n3_softkey1"
# The MFD's engine-page selection: 0 is the strip, 3 the full engine page.
MODE = capture.EIS
VERSION_REF = t.MOD + "version"
# What the plugin shows and why: shaft power over rated power, the engine
# deck's target for the present state, and the handbook cruise row.
STATE = {name: t.MOD + name for name in (
    "shaft_pct", "deck", "deck_pct", "power_trim", "mixture_relative", "cruise_pct")}
STATE.update(map_inhg=t.REFS["map_inhg"], rpm=t.REFS["rpm"], shaft_w=t.REFS["shaft_w"],
             rated_w=t.REFS["rated_w"], limit_w="sim/aircraft2/engine/max_power_limited_watts")


def first(value):
    return value[0] if isinstance(value, list) else value


def run(api, args, log):
    api.refresh_catalogs()
    lifecycle.verify_aircraft(api, args.acf)
    api.require_datarefs([VERSION_REF, t.PAUSED, MODE, *STATE.values()])
    missing = [name for name in (PFD, MFD, ENGINE, capture.SHOT) if name not in api.commands]
    if missing:
        raise RuntimeError(f"Missing commands {missing}")
    if api.get_scalar(VERSION_REF) != args.version:
        raise RuntimeError("Unexpected Field Edition version")
    if api.get_scalar(t.PAUSED) != 1:
        raise RuntimeError("Requires a paused flight")
    # The MFD may already be on the engine page; it is left on the normal one.
    if api.get_scalar(MODE) not in (0, 3):
        raise RuntimeError("Requires the MFD on its normal or engine page")

    def state(key):
        raw = api.get_batch(STATE.values())
        log[key] = {name: first(raw[ref]) for name, ref in STATE.items()}

    state("state")
    folder = args.xplane / "Output" / "screenshots"

    def picture(label, paused=True):
        try:
            capture.screenshot(api, folder, args.out, label, log, paused=paused)
        except Exception as exc:
            # One missing picture must not leave the other display unseen.
            log["errors"].append(f"{label}: {exc!r}")

    capture.command(api, PFD)
    try:
        picture("pfd")
        # The simulator draws the PFD's own percent power. The plugin puts the
        # simulator's power limit back while paused, so picture it running
        # too, with the power trim in force.
        t.pause(api, False, 10)
        try:
            time.sleep(2.)
            state("state_running")
            picture("pfd_running", paused=False)
        finally:
            t.pause(api, True, 10)
    finally:
        capture.command(api, PFD)

    def softkey():
        # The display ignores its softkeys while the simulator is paused.
        t.pause(api, False, 10)
        try:
            api.command(ENGINE, .2)
            time.sleep(1.)
        finally:
            t.pause(api, True, 10)

    capture.command(api, MFD)
    try:
        done = set()
        for attempt in range(2):
            page = "engine" if api.get_scalar(MODE) == 3 else "strip"
            if page in done:
                break
            # Each press moves the flight on a second: read the state again.
            state("state_" + page)
            picture("mfd_" + page)
            done.add(page)
            if attempt == 0:
                softkey()
        for page in ("strip", "engine"):
            if page not in done:
                log["errors"].append(f"mfd_{page}: the page did not open")
    finally:
        try:
            if api.get_scalar(MODE) == 3:
                softkey()
        finally:
            capture.command(api, MFD)
    if api.get_scalar(MODE) != 0:
        log["errors"].append("The MFD did not return to its normal page")
    log["status"] = "failed" if log["errors"] else "captured"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", state={}, captures={}, errors=[])
    with (args.out / "results.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=8, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)
    if log["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
