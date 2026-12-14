"""Check a paused Field Edition AP flight. Never write override or flight controls."""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import time

from trial import MOD, PATH, PAUSED, REFS, XPlaneApi, mode_ok, pause
from release import VERSION


READS = {key: REFS[key] for key in (
    "paused", "time", "running", "servos", "heading_status", "vertical_mode", "alt_status",
    "speed_status", "bank", "kias", "fpm", "throttle", "mixture", "prop_override",
    "throttle_override", "thro_use", "rpm",
)}
READS.update({key: MOD + key for key in (
    "version", "enabled", "aircraft_match", "active", "coupled", "state_ok", "power_loss",
    "governor_rpm", "throttle_cmd", "hours", "bsfc_ratio", "ias_active",
)})
READS["ias_override"] = "sim/operation/override/override_ias"
MAP_POINTS = [f"SFC_best_{curve}_{height}_recip" for curve in ("pwr", "eco") for height in ("lo", "hi")]
READS.update({key: "sim/aircraft/overflow/" + key for key in MAP_POINTS})
ACF = "sim/aircraft/view/acf_relative_path"


def verify_aircraft(api, expected=PATH):
    raw = api.get_raw(ACF)
    path = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
    if path.split(b"\0")[0].decode().replace("\\", "/") != expected:
        raise RuntimeError("Wrong aircraft. No changes permitted")


def check(api, result, phase, paused, enabled):
    expected = int(enabled and not paused)
    deadline = time.monotonic() + 4
    readings = result["trace"][phase] = []
    while True:
        raw = api.get_batch(READS.values())
        s = {k: raw[r][0] if isinstance(raw[r], list) else raw[r] for k, r in READS.items()}
        readings.append(s)
        if s["version"] != result["version"] or s["aircraft_match"] != 1 or s["state_ok"] != 1:
            raise RuntimeError(f"{phase}: plugin identity or condition state invalid")
        if phase == "start" and "initial" not in result:
            result["initial"] = s
        first = result["initial"]
        if not mode_ok(s, first["vertical_mode"] == 5) or not s["running"]:
            raise RuntimeError(f"{phase}: requires a running engine and active HDG with ALT or FLC")
        if abs(s["bank"]) > 3 or abs(s["fpm"]) > 1800 or not 75 < s["kias"] < 185:
            raise RuntimeError(f"{phase}: aircraft not stable")
        if any(abs(s[key] - first[key]) > .002 for key in ("throttle", "mixture")):
            raise RuntimeError(f"{phase}: pilot levers moved")
        matches = (s["paused"] == paused and s["enabled"] == enabled
                   and all(s[k] == expected for k in ("prop_override", "throttle_override", "active", "coupled",
                                                      "ias_override", "ias_active")))
        fuel_ratio = s["bsfc_ratio"] if expected else 1
        fuel_ok = (1 <= fuel_ratio <= 1.4 and s["bsfc_ratio"] == fuel_ratio
                   and (not expected or s["mixture"] <= .62 or fuel_ratio > 1)
                   and all(first[k] > 0 and abs(s[k] - first[k]*fuel_ratio) < 1.e-11 for k in MAP_POINTS))
        if matches and fuel_ok and (expected or s["power_loss"] == s["governor_rpm"] == s["throttle_cmd"] == 0):
            if paused or s["time"] > readings[0]["time"]:
                print(phase, "enabled", s["enabled"], "active", s["active"],
                      "throttle override", s["throttle_override"], "prop override", s["prop_override"], flush=True)
                return
        if time.monotonic() > deadline:
            raise RuntimeError(f"{phase}: state failed to converge")
        time.sleep(.15)


def run(api, result, acf=PATH):
    api.refresh_catalogs()
    api.require_datarefs([ACF, *READS.values()])
    verify_aircraft(api, acf)
    if api.get_scalar(PAUSED) != 1 or api.get_scalar(MOD + "enabled") != 1:
        raise RuntimeError("Run after a paused trial with Field functionality enabled")
    check(api, result, "start", 1, 1)
    attempted_disable = False
    try:
        pause(api, False, 5)
        check(api, result, "resumed", 0, 1)
        verify_aircraft(api, acf)
        attempted_disable = True
        api.set_dataref(MOD + "enabled", 0.)
        check(api, result, "disabled", 0, 0)
        api.set_dataref(MOD + "enabled", 1.)
        check(api, result, "re_enabled", 0, 1)
        attempted_disable = False
    finally:
        try:
            pause(api, True, 5)
        finally:
            if attempted_disable:
                verify_aircraft(api, acf)
                api.set_dataref(MOD + "enabled", 1.)
    check(api, result, "paused", 1, 1)
    result["status"] = "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=PATH, help="Aircraft file relative to the simulator root")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = dict(status="failed", version=args.version, refs=READS, trace={})
    with (args.out / "lifecycle.json").open("x", encoding="utf-8") as stream:
        try:
            with XPlaneApi(args.port, timeout=5) as api:
                run(api, result, args.acf)
        except Exception as exc:
            result["error"] = repr(exc)
            raise
        finally:
            json.dump(result, stream, indent=2)


if __name__ == "__main__":
    main()
