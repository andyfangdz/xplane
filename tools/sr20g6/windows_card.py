"""Picture every plugin window on a paused Field Edition.

Opens each tab of the Systems window, the engine-log window and the circuit
breaker panel by its command, takes one screenshot of each and closes it
again. Nothing else is touched: the commands used here only show and hide
windows. Run it on the paused aircraft that idle.py leaves behind.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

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
