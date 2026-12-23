"""Brief static-source check after a paused offshore 6000 ft --wb-route.

Dedicated simulator session only. Observe all three gauges, compare flaps-up
indications to POH 5-11/12 and verify handoff during native static blockage.
Level flight tests ownership, not the response to changing static pressure.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import trial as t
from lifecycle import owner, verify_aircraft
from release import VERSION

SWITCH = "sim/cockpit2/switches/alternate_static_air_ratio"
FAIL = "sim/operation/failures/rel_static"
TOGGLE = "sim/ice/alternate_static_port"
OVERRIDES = ("autopilot", "joystick", "flightcontrol", "control_surfaces")
REFS = {k: t.REFS[k] for k in (
    "time", "paused", "pa_ft", "kias", "tas_mps", "bank", "pitch", "fpm", "flaps",
    "running", "avionics", "servos", "heading_status", "vertical_mode", "alt_status",
    "path_override", "throttle", "mixture", "trim")}
REFS.update({k: t.MOD+k for k in ("enabled", "active", "aircraft_match", "version", "ias_active")})
REFS.update({"override_"+k: "sim/operation/override/override_"+k for k in OVERRIDES})
REFS.update(alternate=SWITCH, blockage=FAIL, ias_override="sim/operation/override/override_ias",
            field_kias=t.MOD+"kias", field_kcas=t.MOD+"kcas",
            copilot="sim/cockpit2/gauges/indicators/airspeed_kts_copilot",
            standby="sim/cockpit2/gauges/indicators/airspeed_kts_stby",
            indicated_ft="sim/cockpit2/gauges/indicators/altitude_ft_pilot",
            latitude=t.POS+"latitude", longitude=t.POS+"longitude",
            sound=t.WX+"speed_sound_ms", pressure=t.WX+"barometer_current_pas",
            replay="sim/operation/prefs/replay_mode", ground="sim/flightmodel/failures/onground_any")
CHARTS = [[(r["kcas"], r["kias"]) for r in t.rows(name) if r["flaps_pct"] == 0]
          for name in ("airspeed", "airspeed_alternate")]


def read(api, log, phase):
    raw = api.get_batch(REFS.values())
    s = {k: raw[r][0] if isinstance(raw[r], list) else raw[r] for k, r in REFS.items()}
    s["phase"] = phase
    log["trace"].append(s)
    return s


def guard(s, version, paused=False):
    if (s["version"] != version or not s["aircraft_match"] or not s["enabled"]
            or s["paused"] != paused or (not paused and not s["active"])
            or s["replay"] or s["ground"] or not s["avionics"] or not s["running"]
            or s["path_override"] or any(s["override_"+k] for k in OVERRIDES)
            or not t.mode_ok(s, False)):
        raise RuntimeError("Aircraft, controls, pause or HDG/ALT changed")
    if not (abs(s["latitude"]-32) < 1 and abs(s["longitude"]+121) < 1
            and abs(s["pa_ft"]-6000) < 100 and abs(s["bank"]) < 5
            and abs(s["pitch"]) < 8 and abs(s["flaps"]) < .01
            and abs(s["fpm"]) < 500 and 100 < s["kias"] < 172):
        raise RuntimeError("Outside stable offshore cruise envelope")


def check(s, alternate, blocked, *, calibrated_alternate=False):
    """The fully selected alternate bypasses a sole primary blockage on L."""
    owned = int(not blocked or (calibrated_alternate and alternate == 1))
    if (s["blockage"] != 6*blocked or abs(s["alternate"]-alternate) > .01
            or s["ias_override"] != owned or s["ias_active"] != owned):
        return False
    if not owned:
        return True
    # Independent linear check against the handbook. The plugin uses a
    # shape-preserving cubic and Web API reads can straddle frames.
    qc = s["pressure"]*((1+.2*(s["tas_mps"]/s["sound"])**2)**3.5-1)
    cas = 340.294/t.MPS*(5*((1+qc/101325.)**(2/7)-1))**.5
    s["computed_kcas"] = cas
    expected = s["chart_kias"] = t.interpolate(CHARTS[alternate], cas)
    return abs(cas-s["field_kcas"]) < .6 and all(
        abs(s[key]-expected) < .65 for key in ("kias", "copilot", "standby", "field_kias"))


def paused_primary(s, version):
    """An established, enabled flight holds the IAS pair on pause since 1.24."""
    expected = owner(version, True, True)
    return (s["paused"] == s["enabled"] == 1
            and s["alternate"] == s["blockage"] == 0
            and s["active"] == s["ias_override"] == s["ias_active"] == expected)


def run(api, log):
    api.refresh_catalogs()
    verify_aircraft(api, log.setdefault("acf", t.PATH))
    api.require_datarefs(REFS.values())
    first = log["initial"] = read(api, log, "initial")
    guard(first, log["version"], True)
    if (not paused_primary(first, log["version"])
            or abs(first["fpm"]) > 180 or abs(first["bank"]) > 3):
        raise RuntimeError("Requires paused stable cruise with healthy primary static and expected IAS ownership")
    deadline = time.monotonic()+18

    def observe(phase, alternate=0, blocked=False):
        end = min(deadline, time.monotonic()+3)
        start = None
        consecutive = 0
        while time.monotonic() < end:
            s = read(api, log, phase)
            guard(s, log["version"])
            if start is None:
                start = s["time"]
            if s["time"]-first["time"] > 18:
                raise TimeoutError("Observation time exceeded")
            consecutive = consecutive+1 if check(s, alternate, blocked) else 0
            if consecutive >= 3 and s["time"]-start >= .65:
                log["observations"][phase] = {k: s.get(k) for k in (
                    "kias", "copilot", "standby", "field_kcas", "chart_kias", "indicated_ft",
                    "alternate", "blockage", "ias_active", "ias_override")}
                print(phase, log["observations"][phase], flush=True)
                return
            time.sleep(.08)
        raise RuntimeError(f"Unconfirmed static state or indications at {phase}")

    # Record pending repairs before sending each request. A timeout need
    # not mean the switch or failure command was never applied.
    pending = {}
    try:
        t.pause(api, False, 4)
        observe("primary")
        pending[SWITCH] = first["alternate"]
        api.command(TOGGLE, .12)
        observe("alternate", 1)
        api.command(TOGGLE, .12)
        observe("primary_return")
        del pending[SWITCH]
        if api.get_scalar(FAIL) != 0:
            raise RuntimeError("Pre-existing static failure")
        pending[FAIL] = first["blockage"]
        api.set_dataref(FAIL, 6)
        observe("blocked", blocked=True)
        api.set_dataref(FAIL, first["blockage"])
        observe("repaired")
        del pending[FAIL]
    finally:
        errors = log["cleanup_errors"] = []
        for ref, value in pending.items():
            try:
                api.set_dataref(ref, value)
            except Exception as exc:
                errors.append(f"{ref}: {exc}")
        t.pause(api, True, 5)
        s = log["after"] = read(api, log, "paused")
        guard(s, log["version"], True)
        if not paused_primary(s, log["version"]):
            errors.append("Static source, failure or paused IAS ownership mismatch")
        if errors:
            raise RuntimeError(f"Cleanup failed: {errors}")
    log["status"] = "observations_only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Expected relative aircraft path")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(status="incomplete", version=args.version, acf=args.acf, trace=[], observations={}, refs=REFS,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"static.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=20) as api:
                run(api, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
