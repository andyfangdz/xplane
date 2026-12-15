"""Pictures of the 3-D breaker panel on a paused Field Edition.

Moves the pilot's head to look at the left side of the centre console,
takes a picture at rest, one with X-Plane's click regions shown, and one
with three breakers pulled by their sr20g6/field/cb_<key> commands (the
commands a click on a cap runs; synthetic clicks never reach manipulators).
Pulling needs a running sim, so the card unpauses for it on the ground and
pauses for the picture, then resets the breakers, puts the head back and
leaves the simulator running.
"""
import argparse
import json
from pathlib import Path
import time

import capture
import lifecycle
import trial as t

VIEW = "sim/graphics/view/pilots_head_"
HEAD = [VIEW + k for k in ("x", "y", "z", "psi", "the", "phi")]
SPOTS = "sim/graphics/misc/show_panel_click_spots"
GROUND = "sim/flightmodel/failures/onground_any"
PULL = ("conv_lights", "pitot", "xpndr")
FT = .3048
# Pilot eye (acf/_pe_xyz) less the cockpit object's offset (_obja ref), in
# the object's metres; and a camera 26 cm outboard of the panel, slightly
# below it, looking right and up at the caps.
EYE = (-0.82 * FT, (2.05 + 3.937007904) * FT, (0.82 - 1.148293972) * FT)
CAMERA = (-0.33, 0.86, -0.79)
LOOK = dict(psi=88.0, the=22.0, phi=0.0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--acf", default=t.PATH)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = args.xplane / "Output" / "screenshots"
    log = dict(status="incomplete", captures={}, errors=[])
    try:
        with t.XPlaneApi(args.port, workers=8, timeout=45) as api:
            api.refresh_catalogs()
            lifecycle.verify_aircraft(api, args.acf)
            api.require_datarefs(HEAD + [SPOTS, t.PAUSED, GROUND])
            if api.get_scalar(t.PAUSED) != 1 or api.get_scalar(GROUND) != 1:
                raise RuntimeError("Needs a paused aircraft on the ground")
            before = log["head"] = {k: api.get_scalar(k) for k in HEAD}
            try:
                for i, axis in enumerate("xyz"):
                    api.set_dataref(VIEW + axis, before[VIEW + axis] + CAMERA[i] - EYE[i])
                for k, v in LOOK.items():
                    api.set_dataref(VIEW + k, v)
                time.sleep(1.5)
                capture.screenshot(api, folder, args.out, "panel_rest", log)
                api.set_dataref(SPOTS, 1)
                time.sleep(1)
                try:
                    capture.screenshot(api, folder, args.out, "panel_click_spots", log)
                finally:
                    api.set_dataref(SPOTS, 0)
                api.command("sim/operation/pause_off", .2)
                try:
                    time.sleep(.5)
                    for key in PULL:
                        api.command(t.MOD + "cb_" + key, .2)
                        time.sleep(.3)
                    time.sleep(1)
                    log["open"] = {k: api.get_scalar(t.MOD + f"cb_{k}_open") for k in PULL}
                finally:
                    api.command("sim/operation/pause_on", .2)
                    time.sleep(.8)
                capture.screenshot(api, folder, args.out, "panel_pulled", log)
                # Left running, as the shared session expects of a card.
                api.command("sim/operation/pause_off", .2)
                time.sleep(.5)
                api.command(t.MOD + "cb_reset", .2)
                time.sleep(1)
                log["after_reset"] = {k: api.get_scalar(t.MOD + f"cb_{k}_open") for k in PULL}
            finally:
                for k, v in before.items():
                    api.set_dataref(k, v)
            if any(v != 1 for v in log["open"].values()) or any(log["after_reset"].values()):
                log["errors"].append("breakers did not pull and reset")
            log["status"] = "failed" if log["errors"] else "captured"
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out / "results.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
        print(log["status"], args.out)
    return 1 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
