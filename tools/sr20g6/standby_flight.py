"""Alternate the two MD302 feeds in HDG/ALT, including a battery-only interval."""
import time

import capture
from lifecycle import verify_aircraft
import standby_card as glass
import static_card as cruise
import trial as t

FEEDS = [t.MOD + "cb_stby_" + side for side in "ab"]
EXTRA = glass.REFS | glass.SCREEN | dict(
    a=FEEDS[0]+"_open", b=FEEDS[1]+"_open", breakers=t.MOD+"breakers_open", fuses=t.MOD+"fuses_open")
SEQUENCE = (("lit", 0, 0), ("b_only", 1, 0), ("keep", 1, 1),
            ("a_only", 0, 1), ("restored_power", 0, 0))


def valid(s, a, b):
    battery = bool(a and b)
    return ((s["a"], s["b"], s["breakers"], s["fuses"]) == (a, b, a+b, 0)
            and s["mode"] == (3 if battery else 2) and s["on_battery"] == int(battery)
            and s["device"] == s["showing"] == 1 and s["draws"] > 0
            and s["failed"] == s["knob_page"] == 0 and s["charge_pct"] > 20
            and abs(s["local"]-s["pilot"]) < .001 and abs(s["alt"]-s["primary"]) < 25
            and abs(s["standby"]-s["kias"]) < .65 and cruise.check(s, 0, False))


def exercise(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    log.update(acf=args.acf, trace=[], samples={}, sample_refs=cruise.REFS | EXTRA)
    api.require_datarefs([*log["sample_refs"].values(), *glass.HEAD])
    if any(name not in api.commands for name in FEEDS):
        raise RuntimeError("Missing standby breaker commands")
    first = cruise.read(api, log, "initial")
    cruise.guard(first, args.version, True)
    if (first["alternate"] or first["blockage"] or api.get_scalar(EXTRA["breakers"])
            or api.get_scalar(EXTRA["fuses"]) or api.get_scalar(EXTRA["failed"])):
        raise RuntimeError("Healthy static source, standby and electrical system required")
    before = log["before"] = api.get_batch(glass.HEAD)
    deadline = time.monotonic() + 45
    touched = set()
    try:
        t.pause(api, False, 5)
        if args.shots:
            glass.camera(api, log)
        for i, (label, a, b) in enumerate(SEQUENCE):
            if i:
                key = FEEDS[(i-1) % 2]
                touched.add(key)
                api.command(key, .15)
            start = None
            while True:
                s = cruise.read(api, log, label)
                cruise.guard(s, args.version)
                raw = api.get_batch(EXTRA.values())
                s.update({k: raw[r] for k, r in EXTRA.items()})
                if time.monotonic() > deadline or s["time"]-first["time"] > 45:
                    raise TimeoutError("Standby flight timed out")
                if start is None:
                    start = s
                dt = s["time"]-start["time"]
                if dt > .5 and not valid(s, a, b):
                    raise RuntimeError(f"Standby supply or instrument error in {label}")
                if dt >= (3. if a and b else 1.5):
                    break
            if s["draws"] <= start["draws"] or (a and b and s["charge_pct"] >= start["charge_pct"]):
                raise RuntimeError(f"No live draws or discharge in {label}")
            log["samples"][label] = s
            print(label, s["mode"], s["standby"], s["alt"], s["charge_pct"], flush=True)
            if args.shots and label in ("lit", "keep", "restored_power"):
                capture.screenshot(api, args.shots/"Output"/"screenshots", args.out, label, log, paused=False)
    finally:
        try:
            verify_aircraft(api, args.acf)
            for key in sorted(touched):
                if api.get_scalar(key+"_open") == 1:
                    api.command(key, .15)
            if args.shots:
                for key, value in before.items():
                    api.set_dataref(key, value)
            time.sleep(.6)
            if any(api.get_scalar(key+"_open") for key in FEEDS):
                log["errors"].append("Standby feed left open")
            after = log["after"] = api.get_batch(before)
            if args.shots and any(abs(after[k]-v) > .001 for k, v in before.items()):
                log["errors"].append("Camera restore")
        finally:
            t.pause(api, True, 5)
    cruise.guard(cruise.read(api, log, "paused"), args.version, True)
    if args.shots:
        glass.check_captures(args.out, log, air=True)
        errors, log["glass"] = glass.inspect_images(args.out, air=True, version=args.version)
        log["errors"] += errors
