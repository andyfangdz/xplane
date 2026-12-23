"""Read the stock X1000 MFD page groups on a parked SR20 systems trial.

After idle.py, rotate the MFD FMS knob with the cursor off. Do not
activate any selections, alter the flight plan or edit the setup.
"""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import time

import backup_card as b
from backup_card import require
import lifecycle
import trial as t

KNOBS = {ring: b.key(3, "fms_"+ring) for ring in ("outer_up", "inner_up", "outer_down", "inner_down")}


def run(api, args, log):
    c = b.Displays(api, args, log)
    first = c.read("initial")
    require(first["paused"] and not first["mode"] and not first["eis_fuel_stage"]
            and not any(first[k] for k in b.FAULTS)
            and all(cmd in api.commands for cmd in KNOBS.values()), "Fresh parked trial required")

    def page(s):
        require(not (s["mode"] or s["eis_fuel_stage"] or s["pilot_overlay"])
                and not any(s["backup"]) and not any(s[k] for k in b.FAULTS), "Other MFD activity")
        return s["page2"]

    def turn(ring):
        c.command(KNOBS[ring], .28)
        return page(c.read(ring))

    def record(name):
        label = page(c.shot(name))
        log["pages"][name] = label
        return label

    try:
        t.pause(api, False, 10)
        original = page(c.normal())
        require(original == "NAV - DEFAULT NAV", "Begin on default navigation map")
        with c.window(b.MULTI):
            record("map")
            seen = {original}
            for group in range(1, 8):
                current = turn("outer_up")
                record(f"group{group}")
                if current in seen:
                    break
                seen.add(current)
                if current.startswith("AUX"):
                    for inner in range(1, 15):
                        current = turn("inner_up")
                        if current in seen or not current.startswith("AUX"):
                            break
                        record(f"aux{inner}")
                        seen.add(current)
                        if "STATUS" in current:
                            time.sleep(3.2)
                            record(f"status{inner}")
            for _ in range(9):
                if page(c.read("map_check")) == original:
                    break
                turn("outer_down")
            require(page(c.read("restored")) == original, "Map not restored")
    finally:
        t.pause(api, True, 10)
        lifecycle.verify_aircraft(api, args.acf)
        last = c.read("paused")
        require(last["paused"] and last["mode"] == last["eis_fuel_stage"] == 0
                and not any(last[k] for k in b.FAULTS), "Restore checks")
    log["status"] = "observed"


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    args = p.parse_args()
    args.messages = False
    if not t.field_trial(args.acf, 139, first="w") or args.version != 139:
        p.error("Use a separate 1.39W or later systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", observations=[], commands=[], pages={},
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"pages.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
