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
import hashlib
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
ENTER = "sim/GPS/g1000n3_ent"
VIEW = dict(mode=capture.EIS, overlay="sim/cockpit/g1000/g1000_n2_overlay",
            backup="sim/cockpit2/EFIS/G1000_reversionary_mode",
            full=t.MOD+"eis_full_draws", strip=t.MOD+"eis_compact_draws",
            selected=t.MOD+"eis_selected", registered=t.MOD+"eis_registered",
            editor=t.MOD+"eis_fuel_stage", active=t.MOD+"active", enabled=ENABLED,
            running=t.REFS["running"], paused=t.PAUSED, speed=t.POS+"groundspeed")


def observe(api):
    raw = api.get_batch(VIEW.values())
    return {k: raw[v][:2] if isinstance(raw[v], list) else raw[v] for k, v in VIEW.items()}


def normal(s, on):
    return (s["backup"] == [0, 0] and s["overlay"] == s["editor"] == s["paused"] == 0
            and s["selected"] == s["registered"] == s["running"][0] == 1
            and s["active"] == s["enabled"] == int(on) and 0 <= s["speed"] <= .5
            and s["mode"] in (0, 3))


def painting(start, end, want):
    key = "full" if want else "strip"
    return start["mode"] == end["mode"] == want and end[key] > start[key]


def select_page(api, want, log):
    """Only press a page key after the current page has started drawing."""
    log["startup"] = []
    acknowledged = toggled = False
    previous = None
    for _ in range(90):
        time.sleep(.5)
        s = observe(api)
        log["startup"].append(s)
        if s["overlay"] == -1 and not acknowledged and not s["editor"]:
            api.command(ENTER, .2)
            acknowledged = True
            s["command"] = ENTER
        if not normal(s, True):
            previous = None
            continue
        if previous and painting(previous, s, s["mode"]):
            if s["mode"] == want:
                log["mfd_page"] = want
                return
            if not toggled:
                api.command(ENGINE, .2)
                toggled = True
                s["command"] = ENGINE
        previous = s
    raise RuntimeError(f"No stable MFD drawing in mode {want}")


def verify_block(start, end, on, want):
    if not all(normal(s, on) and s["mode"] == want for s in (start, end)):
        raise RuntimeError("Flight, plugin or MFD state changed during timing")
    if painting(start, end, want) != on:
        raise RuntimeError("MFD drawing did not follow plugin state")


def block(api, on, want):
    api.set_dataref(ENABLED, int(on))
    time.sleep(SETTLE)
    start = observe(api)
    frame, gpu = [], []
    until = time.monotonic() + SAMPLE
    while time.monotonic() < until:
        frame.append(api.get_scalar(PERIOD) * 1000)
        gpu.append(api.get_scalar(GPU) * 1000)
        time.sleep(.15)
    end = observe(api)
    verify_block(start, end, on, want)
    return dict(on=on, frame_ms=statistics.median(frame), gpu_ms=statistics.median(gpu),
                start=start, end=end, sample_count=len(frame))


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
    log = dict(status="incomplete", version=args.version, request=request, blocks=[],
               view_refs=VIEW, page=args.page, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=90) as api:
            t.load(api, args, log)
            api.require_datarefs([*VIEW.values(), PERIOD, GPU, t.MOD+"version"])
            if api.get_scalar(t.MOD + "version") != args.version:
                raise RuntimeError("Unexpected Field Edition version")
            api.set_dataref("sim/cockpit2/controls/parking_brake_ratio", 1.)
            api.set_dataref(t.THROTTLE, 0.)
            t.pause(api, False, 120)
            want = 3 if args.page == "engine" else 0
            select_page(api, want, log)
            time.sleep(20)  # textures of a fresh flight
            try:
                for i in range(args.pairs):
                    for on in ((False, True) if i % 2 else (True, False)):
                        log["blocks"].append(block(api, on, want))
            finally:
                api.set_dataref(ENABLED, 1)
                log["enabled_after"] = api.get_scalar(ENABLED)
                if log["enabled_after"] != 1:
                    raise RuntimeError("Failed to restore plugin after timing")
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
