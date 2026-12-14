"""Single coarse-governor pulse, for the end of a disposable simulator session.

Run after a paused 6,000 ft, 2,500 RPM HDG/ALT cruise trial. The only writes
are pause commands and rel_prpcrs0, initially zero. No flight load, oil pump
or fine-pitch failure, lever write, pilot override or condition-file edit.
Normal elapsed hours, fuel and oil usage continue. Web API reads span frames.
No HTTP client can ensure recovery if the process dies or the server freezes.
On incomplete cleanup keep the test paused, verify rel_prpcrs0 is zero and
discard the test flight. Never use this card on an ordinary pilot session.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import threading
import time

import trial as t
from lifecycle import ACF, verify_aircraft
from release import VERSION


COARSE = "sim/operation/failures/rel_prpcrs0"
QUICK = {key: t.REFS[key] for key in
         ("time", "paused", "tach_rad_s", "pa_ft", "running", "blade_deg", "servos")}
QUICK.update(coarse=COARSE, agl_m=t.POS+"y_agl", fault=t.MOD+"governor_failure",
             command=t.MOD+"blade_deg", active=t.MOD+"active", wear=t.MOD+"wear")
READS = dict(QUICK)
READS.update({key: t.REFS[key] for key in (
    "heading_status", "vertical_mode", "alt_status", "flaps", "bank", "fpm", "kias",
    "rpm", "throttle", "mixture", "path_override", "prop_override", "throttle_override")})
READS.update({key: t.MOD + key for key in (
    "version", "enabled", "aircraft_match", "state_ok", "coupled", "power_loss",
    "governor_rpm", "oil_qt", "oil_f", "native_oil_psi", "starvation", "shaft_pct")})
READS.update(fine="sim/operation/failures/rel_prpfin0", pump="sim/operation/failures/rel_oilpmp0",
             maximum="sim/aircraft/prop/acf_max_pitch", speed="sim/time/sim_speed",
             replay="sim/operation/prefs/replay_mode", cht="sim/flightmodel2/engines/CHT_CYL_cel")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def sample(api, log, phase):
    refs = QUICK if phase == "pulse" else READS
    raw = api.get_batch(refs.values())
    s = {key: raw[name][0] if isinstance(raw[name], list) else raw[name]
         for key, name in refs.items()}
    if "cht" in refs:
        heads = raw[refs["cht"]][:4]
        require(len(heads) == 4 and all(0 < v < 220 for v in heads), "CHT guard")
        s["cht"] = max(heads)
    s["engine_rpm"] = s["tach_rad_s"] * 30 / math.pi
    require(all(math.isfinite(v) for v in s.values()), "Nonfinite readback")
    log["trace"].append(dict(phase=phase, **s))
    initial = log["trace"][0]
    paused = phase in ("entry", "exit")
    require(s["paused"] == int(paused) and s["running"] == s["servos"] == 1, "Flight state changed")
    require(5550 < s["pa_ft"] < 6450 and s["agl_m"] > 5000*.3048
            and abs(s["pa_ft"]-initial["pa_ft"]) < 75, "Altitude guard")
    require(2250 < s["engine_rpm"] < 2580, "RPM guard")
    require(s["wear"] == initial["wear"], "Condition wear changed. Isolate this test session.")
    if phase == "pulse":
        require(s["active"] == 1 and s["coarse"] == 6 and s["fault"] in (0, 1),
                "Unexpected governor state during pulse")
        return s
    require(s["version"] == log["version"] and s["enabled"] == s["aircraft_match"] == s["state_ok"] == 1,
            "Field aircraft, version or state mismatch")
    require(s["path_override"] == s["replay"] == s["coarse"] == s["fine"] == s["pump"] == 0,
            "Existing failure, replay or override")
    require(all(s[k] == int(not paused) for k in ("active", "prop_override", "throttle_override", "coupled")),
            "Unexpected plugin or control ownership")
    require(t.mode_ok(s, False) and abs(s["bank"]) < 3 and abs(s["fpm"]) < 300
            and 105 < s["kias"] < 155 and abs(s["flaps"]) < .01, "Requires stable clean HDG/ALT cruise")
    require(all(abs(s[k]-initial[k]) < .002 for k in ("throttle", "mixture")), "Levers moved")
    require(s["oil_qt"] > 6.1 and 105 < s["oil_f"] < 225 and s["native_oil_psi"] > 40
            and s["power_loss"] == s["starvation"] == 0, "Engine health guard")
    require(2250 < s["rpm"] < 2580, "Indicated RPM guard")
    require(s["speed"] == 1 or (paused and s["speed"] == 0), "Accelerated simulator")
    if not paused:
        require(s["governor_rpm"] == 2500 and 35 < s["shaft_pct"] < 80,
                "Requires 2500 RPM and moderate power")
    if phase != "recovery":
        require(s["fault"] == 0 and abs(s["engine_rpm"]-2500) < 20
                and s["maximum"]-s["blade_deg"] > 4, "Unstable governor or too little coarse travel")
    return s


def clear_fault(api, log):
    # A failed PATCH may have reached the simulator. Repeat the idempotent
    # clear even when the attempted injection raised before returning.
    for _ in range(3):
        try:
            api.set_dataref(COARSE, 0)
            if api.get_scalar(COARSE) == 0:
                log["clear_verified"] = True
                return
        except Exception as exc:
            log.setdefault("clear_errors", []).append(repr(exc))
    raise RuntimeError("Governor failure clear unverified. Keep simulator paused and inspect rel_prpcrs0.")


def pulse(api, log, baseline):
    # Thread-local HTTP connections let the watchdog clear the failure even
    # if the main sampler is blocked on a batch. Never retry an injection.
    def watchdog():
        log["watchdog"] = True
        try:
            api.set_dataref(COARSE, 0)
        except Exception as exc:
            log["watchdog_error"] = repr(exc)

    timer = threading.Timer(.18, watchdog)
    log["clear_verified"] = log["watchdog"] = False
    start = time.monotonic()
    timer.start()
    try:
        require(time.monotonic()-start < .03, "Excessive scheduler latency")
        api.set_dataref(COARSE, 6)
        while True:
            s = sample(api, log, "pulse")
            elapsed = s["time"]-baseline["time"]
            require(0 <= elapsed < .15 and time.monotonic()-start < .15, "Pulse timeout")
            if s["fault"] == 1 and s["command"] > baseline["command"] + .1:
                break
    finally:
        log["clear_requested_s"] = time.monotonic()-start
        try:
            clear_fault(api, log)
        finally:
            timer.cancel()
            timer.join()
    require(not log["watchdog"], "Pulse watchdog fired")


def run(api, log):
    api.refresh_catalogs()
    api.require_datarefs([ACF, *READS.values()])
    require(all("sim/operation/pause_"+name in api.commands for name in ("on", "off")),
            "Pause commands unavailable")
    verify_aircraft(api)
    initial = sample(api, log, "entry")
    try:
        t.pause(api, False, 3)
        sample(api, log, "resume")
        verify_aircraft(api)
        baseline = sample(api, log, "baseline")
        require(0 < baseline["time"]-initial["time"] < 2, "Stalled or accelerated simulator")
        require(abs(baseline["command"]-baseline["blade_deg"]) < .1, "Blade pitch not settled")
        pulse(api, log, baseline)
        deadline = time.monotonic()+4
        while True:
            s = sample(api, log, "recovery")
            elapsed = s["time"]-baseline["time"]
            require(0 <= elapsed < 4 and time.monotonic() < deadline, "Recovery timeout")
            if (elapsed > .5 and s["fault"] == 0 and abs(s["engine_rpm"]-2500) < 15
                    and abs(s["blade_deg"]-baseline["blade_deg"]) < .25):
                break
    finally:
        try:
            t.pause(api, True, 3)
            log["pause_verified"] = True
        finally:
            if "clear_verified" in log and (not log["clear_verified"] or api.get_scalar(COARSE) != 0):
                clear_fault(api, log)
    verify_aircraft(api)
    sample(api, log, "exit")
    rows = [s for s in log["trace"] if s["phase"] in ("pulse", "recovery")]
    delta = max(s["blade_deg"] for s in rows)-baseline["blade_deg"]
    drop = baseline["engine_rpm"]-min(s["engine_rpm"] for s in rows)
    log.update(peak_coarse_delta_deg=delta, peak_rpm_drop=drop)
    require(delta > .05 and drop > 1, "No resolved physical blade increase and RPM drop")
    log["status"] = "observations_only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(version=args.version, refs=READS, trace=[], status="incomplete", pause_verified=False)
    with (args.out/"engine_fault.json").open("x", encoding="utf-8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=1, workers=12) as api:
                run(api, log)
            print(log["status"], log["peak_coarse_delta_deg"], log["peak_rpm_drop"])
        except BaseException as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
