"""Capture a paused Field Edition trial via X-Plane's screenshot command."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import time

from trial import MOD, PATH, PAUSED, XPlaneApi


VIEW = "sim/graphics/view/"
MONITOR = MOD + "monitor"
MFD = "sim/GPS/g1000n3_popup"
SHOT = "sim/operation/screenshot"
EIS = "sim/cockpit/g1000/g1000_n2_eis"
COCKPIT = "sim/view/3d_cockpit_cmnd_look"
CIRCLE = "sim/view/circle"


def state(api):
    names = [PAUSED, VIEW + "view_type", VIEW + "view_is_external", EIS,
             "sim/cockpit/g1000/g1000_n2_overlay", "sim/time/total_flight_time_sec", MOD + "version"]
    return api.get_batch(name for name in names if name in api.datarefs)


def command(api, name):
    if api.get_scalar(PAUSED) != 1:
        raise RuntimeError("Paused aircraft required")
    api.command(name, .2)
    time.sleep(.9)


def screenshot(api, folder, output, label, log, paused=True):
    before = {p.name: p.stat().st_mtime_ns for p in folder.glob("*.png")}
    data = state(api)
    if paused:
        command(api, SHOT)
    else:
        # state() uses worker connections. After a long passive trace the
        # calling thread's connection may have expired. A synchronous read
        # can safely reconnect. A screenshot command cannot be retried.
        data[PAUSED] = api.get_scalar(PAUSED)
        api.command(SHOT, .2)
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        fresh = [p for p in folder.glob("*.png") if before.get(p.name) != p.stat().st_mtime_ns]
        if len(fresh) > 1:
            raise RuntimeError("Multiple screenshots appeared. Cannot verify capture identity")
        if fresh:
            path = fresh[0]
            try:
                image = path.read_bytes()
            except PermissionError:
                image = b""
            png_end = bytes.fromhex("0000000049454e44ae426082")
            if image.startswith(b"\x89PNG\r\n\x1a\n") and image.endswith(png_end):
                target = output / (label + ".png")
                with target.open("xb") as stream:
                    stream.write(image)
                log["captures"][label] = {"source": path.name, "readback": data,
                                          "sha256": hashlib.sha256(image).hexdigest()}
                print(target, flush=True)
                return
        time.sleep(.2)
    raise TimeoutError(f"X-Plane did not finish a new screenshot for {label}")


def capture(api, args, log):
    folder = args.xplane / "Output" / "screenshots"
    api.refresh_catalogs()
    raw = api.get_raw("sim/aircraft/view/acf_relative_path")
    name = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
    if name.split(b"\0")[0].decode().replace("\\", "/") != PATH:
        raise RuntimeError("Expected Field Edition")
    initial = log["before"] = state(api)
    if initial[PAUSED] != 1:
        raise RuntimeError("Run this only after a paused trial")
    if not args.baseline and (MOD + "version" not in initial or MONITOR not in api.commands):
        raise RuntimeError("No Field Edition monitor")
    try:
        screenshot(api, folder, args.out, "cockpit", log)
        views = [] if args.baseline else [("monitor", MONITOR)]
        if MFD in api.commands:
            views.append(("mfd", MFD))
        for label, toggle in views:
            command(api, toggle)
            try:
                screenshot(api, folder, args.out, label, log)
            finally:
                command(api, toggle)
        if getattr(args,"study",False) and not args.baseline:
            stage = MOD+"eis_fuel_stage"
            if api.get_scalar(stage):
                raise RuntimeError("Close the active fuel editor before capturing a comparison")
            command(api, MOD+"weight_balance")
            if api.get_scalar(stage)!=2:
                raise RuntimeError("Expected W&B from the normal MFD map")
            try:
                command(api, MOD+"compare")
                try:
                    screenshot(api, folder, args.out, "comparison", log)
                finally:
                    command(api, MOD+"compare")
            finally:
                command(api, MOD+"weight_balance")
            if api.get_scalar(stage):
                raise RuntimeError("W&B did not close")
        # Only leave a known 3-D cockpit view that can be restored. Avoid any
        # user head-pose or zoom writes. MFD and monitor start closed after load.
        if args.exterior and initial[VIEW + "view_type"] == 1026 and not initial[VIEW + "view_is_external"]:
            command(api, CIRCLE)
            try:
                if api.get_scalar(VIEW + "view_is_external") != 1:
                    raise RuntimeError("External camera was not acquired")
                screenshot(api, folder, args.out, "exterior", log)
            finally:
                command(api, COCKPIT)
    finally:
        log["after"] = state(api)
        if log["after"] != initial:
            raise RuntimeError("Readback changed while paused. Inspect capture.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--xplane", required=True, type=Path)
    parser.add_argument("--baseline", action="store_true", help="Skip absent plugin window")
    parser.add_argument("--study", action="store_true", help="Capture live simulator and W&B differences")
    parser.add_argument("--exterior", action="store_true", help="Visit circle view and return to 3-D cockpit")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(captures={})
    with (args.out / "capture.json").open("x", encoding="utf-8") as stream:
        try:
            with XPlaneApi(args.port) as api:
                capture(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2)


if __name__ == "__main__":
    main()
