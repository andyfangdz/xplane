"""Picture every plugin window on a paused Field Edition.

Opens each tab of the Systems window, the engine-log window and the circuit
breaker panel by its command, takes one screenshot of each and closes it
again. Nothing else is touched: the commands used here only show and hide
windows. Run it on the paused aircraft that idle.py leaves behind.

With --pointer it also works the windows the way a pilot's mouse does,
through the plugin's test pointer (sr20g6/field/test_pointer_*), which
feeds a window's egui surface the same calls the SDK mouse, wheel and
resize callbacks make. Synthetic OS input never reaches X-Plane windows.
It switches a Systems tab, scrolls the Electrical tab, resizes the window
and puts it back, then pulls and resets CONV LIGHTS in the breaker window.
That press needs a running sim: the card unpauses for it on the ground,
cold, and pauses again, so CONV LIGHTS ends as it began.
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

# Label and command of each view. A second press of the same command hides
# the window again.
VIEWS = [
    ("systems_walkaround", t.MOD + "walkaround"),
    ("systems_electrical", t.MOD + "electrical"),
    ("systems_guidance", t.MOD + "guidance"),
    ("systems_engine", t.MOD + "start_log"),
    ("systems_braking", t.MOD + "braking"),
    ("systems_alerts", t.MOD + "alerts"),
    ("engine_log", t.MOD + "monitor"),
    ("breakers", t.MOD + "breakers"),
]
VERSION_REF = t.MOD + "version"

POINTER = t.MOD + "test_pointer_"
# Events of the test pointer (plugin.rs).
DOWN, DRAG, UP, WHEEL, RESIZE, HOVER, CONTROL, TAB = range(1, 9)
SYSTEMS, BREAKERS = 2, 3
# Systems tabs (study/mod.rs) and the first breaker (CONV LIGHTS).
ELECTRICAL_TAB, ENGINE_TAB = 1, 3
CONV_LIGHTS = 0
CONV_OPEN = t.MOD + "cb_conv_lights_open"
GROUND = "sim/flightmodel/failures/onground_any"
PAUSE_ON, PAUSE_OFF = "sim/operation/pause_on", "sim/operation/pause_off"


def run(api, args, log):
    api.refresh_catalogs()
    lifecycle.verify_aircraft(api, args.acf)
    api.require_datarefs([VERSION_REF, t.PAUSED])
    missing = [name for _, name in VIEWS if name not in api.commands]
    if missing or capture.SHOT not in api.commands:
        raise RuntimeError(f"Missing commands {missing}")
    if api.get_scalar(VERSION_REF) != args.version:
        raise RuntimeError("Unexpected Field Edition version")
    if api.get_scalar(t.PAUSED) != 1:
        raise RuntimeError("Requires a paused flight")
    folder = args.xplane / "Output" / "screenshots"
    for label, name in VIEWS:
        capture.command(api, name)
        try:
            capture.screenshot(api, folder, args.out, label, log)
        except Exception as exc:
            # One missing picture must not leave the other windows unseen.
            log["errors"].append(f"{label}: {exc!r}")
        finally:
            capture.command(api, name)
    if args.pointer:
        pointer(api, folder, args, log)
    log["status"] = "failed" if log["errors"] else "captured"


class Pointer:
    """Drive one window through the plugin's test pointer."""

    def __init__(self, api, window):
        self.api = api
        api.require_datarefs([POINTER + n for n in (
            "window", "x", "y", "value", "event", "done", "found_x", "found_y",
            "width", "height", "tab", "scroll")])
        api.set_dataref(POINTER + "window", window)
        time.sleep(.3)

    def send(self, event, x=0., y=0., value=0.):
        done = self.api.get_scalar(POINTER + "done")
        for name, number in (("x", x), ("y", y), ("value", value)):
            self.api.set_dataref(POINTER + name, number)
        self.api.set_dataref(POINTER + "event", event)
        deadline = time.monotonic() + 5
        while self.api.get_scalar(POINTER + "done") == done:
            if time.monotonic() > deadline:
                raise TimeoutError(f"Test pointer ignored event {event}")
            time.sleep(.05)
        # Let the window draw the frame that turns events into actions.
        time.sleep(.4)

    def find(self, event, value):
        self.send(event, value=value)
        x, y = (self.api.get_scalar(POINTER + k) for k in ("found_x", "found_y"))
        if x < 0 or y < 0:
            raise RuntimeError(f"Nothing drawn for {'tab' if event == TAB else 'control'} {value}")
        return x, y

    def click(self, x, y):
        self.send(HOVER, x, y)
        self.send(DOWN, x, y)
        self.send(UP, x, y)

    def read(self, name):
        return self.api.get_scalar(POINTER + name)


def pointer(api, folder, args, log):
    checks = log["pointer"] = {}

    def check(name, ok, **seen):
        checks[name] = dict(ok=bool(ok), **seen)
        if not ok:
            log["errors"].append(f"pointer {name}: {seen}")

    # Systems window: tab, scroll and resize work while paused.
    capture.command(api, t.MOD + "walkaround")
    try:
        p = Pointer(api, SYSTEMS)
        p.click(*p.find(TAB, ENGINE_TAB))
        check("tab_engine", p.read("tab") == ENGINE_TAB, tab=p.read("tab"))
        capture.screenshot(api, folder, args.out, "pointer_tab_engine", log)
        p.click(*p.find(TAB, ELECTRICAL_TAB))
        check("tab_electrical", p.read("tab") == ELECTRICAL_TAB, tab=p.read("tab"))

        # Shrink first so the Electrical tab is sure to overflow.
        width, height = p.read("width"), p.read("height")
        short = round(height * .6)
        p.send(RESIZE, width, short)
        check("resize", (p.read("width"), p.read("height")) == (width, short),
              size=[p.read("width"), p.read("height")])
        capture.screenshot(api, folder, args.out, "pointer_resized", log)
        p.send(WHEEL, width / 2, short / 2, -6)
        down = p.read("scroll")
        check("wheel_scrolls", down > 20, scroll=down)
        capture.screenshot(api, folder, args.out, "pointer_scrolled", log)
        p.send(WHEEL, width / 2, short / 2, 12)
        check("wheel_back", p.read("scroll") < 1, scroll=p.read("scroll"))
        p.send(RESIZE, width, height)
        check("resize_back", (p.read("width"), p.read("height")) == (width, height),
              size=[p.read("width"), p.read("height")])
    finally:
        capture.command(api, t.MOD + "walkaround")

    # Breaker window: a press needs a running sim. Only on the ground.
    if api.get_scalar(GROUND) != 1 or api.get_scalar(CONV_OPEN) != 0:
        log["errors"].append("pointer breaker: needs the aircraft on the ground, CONV LIGHTS in")
        return
    capture.command(api, t.MOD + "breakers")
    try:
        p = Pointer(api, BREAKERS)
        spot = p.find(CONTROL, CONV_LIGHTS)
        for want, label in ((1, "pointer_breaker_pulled"), (0, None)):
            api.command(PAUSE_OFF, .2)
            try:
                time.sleep(.5)
                p.click(*spot)
                time.sleep(.5)
            finally:
                api.command(PAUSE_ON, .2)
                time.sleep(.5)
            check(f"breaker_{'pull' if want else 'reset'}", api.get_scalar(CONV_OPEN) == want,
                  open=api.get_scalar(CONV_OPEN))
            if label:
                capture.screenshot(api, folder, args.out, label, log)
    finally:
        if api.get_scalar(t.PAUSED) != 1:
            api.command(PAUSE_ON, .2)
            time.sleep(.5)
        capture.command(api, t.MOD + "breakers")
        api.set_dataref(POINTER + "window", 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--pointer", action="store_true",
                        help="Also click, scroll and resize through the plugin's test pointer")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", captures={}, errors=[])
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
