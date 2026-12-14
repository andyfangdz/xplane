"""Record the operating native X1000, including the live cylinder indications."""
import argparse
from pathlib import Path
import json
import time

from capture import EIS, MFD, MOD, MONITOR, PAUSED, VIEW, XPlaneApi, screenshot
from lifecycle import verify_aircraft

HEAD = VIEW + "pilots_head_the"
KEY = "sim/GPS/g1000n3_softkey1"
ASSIST = "sim/GPS/g1000n3_softkey6"
GAUGES = MOD + "toggle_eis"
SENSORS = ["sim/cockpit2/engine/indicators/" + name + "_CYL_deg_cel" for name in ("CHT", "EGT")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gauges", action="store_true", help="Check the custom EIS, ASSIST and MFD pop-up")
    args = parser.parse_args()
    folder = args.xplane / "Output/screenshots"
    args.out.mkdir(parents=True)
    log = {"captures": {}}
    with XPlaneApi(args.port) as api:
        api.refresh_catalogs()
        verify_aircraft(api)
        if api.get_scalar(PAUSED) or api.get_scalar(EIS) != 0 or api.get_scalar("sr20g6/field/active") != 1:
            raise RuntimeError("Requires live Field Edition on the map page")
        angle = api.get_scalar(HEAD)
        refs = [MOD + key for key in ("eis_registered", "eis_selected", "eis_compact_draws", "eis_full_draws")]
        if args.gauges:
            log["initial"] = api.get_batch(refs)
            if any(log["initial"][k] != 1 for k in refs[:2]):
                raise RuntimeError("Expected new flight with custom gauges selected")
        try:
            api.set_dataref(HEAD, -15.)
            time.sleep(.6)
            log["cylinders"] = {n: api.get_raw(n)[:6] for n in SENSORS}
            screenshot(api, folder, args.out, "map", log, paused=False)
            api.command(KEY, .2)
            time.sleep(1.)
            try:
                screenshot(api, folder, args.out, "engine", log, paused=False)
                if args.gauges:
                    for label, cmd in (("native", GAUGES), ("assist", ASSIST), ("popup", MFD)):
                        api.command(cmd, .2)
                        try:
                            time.sleep(.7)
                            log[label] = api.get_batch(refs)
                            if log[label][refs[1]] != int(cmd != GAUGES):
                                raise RuntimeError(f"Incorrect EIS selection for {label}")
                            screenshot(api, folder, args.out, label, log, paused=False)
                        finally:
                            api.command(cmd, .2)
                            time.sleep(.7)
                    if any(log["popup"][k] <= log["initial"][k] for k in refs[2:]):
                        raise RuntimeError("Missing custom draw callback")
                api.command(MONITOR, .2)
                time.sleep(.7)
                try:
                    screenshot(api, folder, args.out, "log", log, paused=False)
                finally:
                    api.command(MONITOR, .2)
            finally:
                api.command(KEY, .2)
                time.sleep(.8)
        finally:
            api.set_dataref(HEAD, angle)
            log["restored"] = api.get_batch([EIS, HEAD, PAUSED])
            (args.out / "evidence.json").write_text(json.dumps(log, indent=2))
        if api.get_scalar(EIS) != 0:
            raise RuntimeError("EIS did not return to map")


if __name__ == "__main__":
    main()
