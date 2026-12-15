"""Frame time with the Field Edition's plugin on and off, in one flight.

Loads its own flight on KCDW runway 22 with the engine idling and opens the
ENGINE page, the plugin's largest drawing (`--page strip` leaves the MFD on its
engine strip). It then switches
`sr20g6/field/enabled` off and on in alternating blocks and compares
X-Plane's smoothed frame time. Alternation cancels slow drift (textures still
loading, other programs); nothing else may run on the machine. The result is
the whole effect on the frame, logic and painting. The logic alone is
measured faster and more exactly on the headless host.
"""
import argparse
import json
from pathlib import Path
import statistics
import time

import capture
import takeoff as ground
import trial as t
from release import VERSION

ENABLED = t.MOD + "enabled"
PERIOD = "sim/time/framerate_period"
GPU = "sim/time/gpu_time_per_frame_sec_approx"
ENGINE = "sim/GPS/g1000n3_softkey1"
SETTLE, SAMPLE = 3.0, 6.0


def block(api, on):
    api.set_dataref(ENABLED, int(on))
    time.sleep(SETTLE)
    if bool(api.get_scalar(t.MOD + "active")) != on:
        raise RuntimeError(f"plugin {'not active' if on else 'still active'}")
    frame, gpu = [], []
    until = time.monotonic() + SAMPLE
    while time.monotonic() < until:
        frame.append(api.get_scalar(PERIOD) * 1000)
        gpu.append(api.get_scalar(GPU) * 1000)
        time.sleep(.15)
    return dict(on=on, frame_ms=statistics.median(frame), gpu_ms=statistics.median(gpu))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--page", choices=("engine", "strip"), default="engine", help="what the MFD shows")
    parser.add_argument("--pairs", type=int, default=8, help="off/on pairs")
    args = parser.parse_args()
    args.baseline = False
    args.out.mkdir(parents=True)
    request = ground.request(args.acf)
    request["data"]["engine_status"]["all_engines"]["running"] = True
    log = dict(status="incomplete", version=args.version, request=request, blocks=[])
    try:
        with t.XPlaneApi(args.port, timeout=90) as api:
            t.load(api, args, log)
            api.require_datarefs([ENABLED, PERIOD, GPU, capture.EIS, t.MOD + "version", t.MOD + "active"])
            if api.get_scalar(t.MOD + "version") != args.version:
                raise RuntimeError("Unexpected Field Edition version")
            api.set_dataref("sim/cockpit2/controls/parking_brake_ratio", 1.)
            api.set_dataref(t.THROTTLE, 0.)
            t.pause(api, False, 120)
            want = 3 if args.page == "engine" else 0
            if (api.get_scalar(capture.EIS) == 0) != (want == 0):
                api.command(ENGINE, .2)
                time.sleep(1)
            log["mfd_page"] = api.get_scalar(capture.EIS)
            if log["mfd_page"] != want:
                raise RuntimeError(f"The MFD does not show its {args.page} page")
            time.sleep(20)  # textures of a fresh flight
            try:
                for i in range(args.pairs):
                    for on in ((False, True) if i % 2 else (True, False)):
                        log["blocks"].append(block(api, on))
            finally:
                api.set_dataref(ENABLED, 1)
            pairs = [log["blocks"][i:i + 2] for i in range(0, len(log["blocks"]), 2)]
            delta = [sum(b["frame_ms"] * (1 if b["on"] else -1) for b in p) for p in pairs]
            log["frame_ms"] = {s: statistics.median(b["frame_ms"] for b in log["blocks"] if b["on"] == on)
                               for s, on in (("on", True), ("off", False))}
            log["delta_ms"] = dict(median=statistics.median(delta), low=min(delta), high=max(delta))
            log["status"] = "measured"
            print({k: round(v, 3) for k, v in log["frame_ms"].items()}, {k: round(v, 3) for k, v in log["delta_ms"].items()})
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out / "results.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
        print(log["status"], args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
