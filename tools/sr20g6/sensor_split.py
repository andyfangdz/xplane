"""Check dual sensor comparisons against the actual X-Plane gauge readings.

Use the normal, paused offshore HDG/ALT fixture. This observes simulator
instrument errors on the other side. It does not model an independent
aircraft pitot installation or write a reading, barometer or control.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import afcs_card as a
import air_sensors as air
import backup_card as b
import capture
import sensor_labels as pixels
import trial as t


FAULTS = ("static2_err", "cop_asi", "cop_alt")
EXTRA = {k: "sim/operation/failures/rel_"+k for k in FAULTS}
EXTRA.update({"kcas_"+side: air.IND+"calibrated_airspeed_kts_"+side
              for side in ("pilot", "copilot", "stby")})
EXTRA.update(secondary_baro="sim/cockpit2/gauges/actuators/barometer_setting_in_hg_copilot")


@contextmanager
def error(api, selector):
    ref = EXTRA[selector]
    b.require(selector in FAULTS and api.get_scalar(ref) == 0, "Pre-existing instrument fault")
    try:
        api.set_dataref(ref, 6)
        b.require(api.get_scalar(ref) == 6, "Fault did not take effect")
        yield
    finally:
        if api.get_scalar(ref) == 6:
            api.set_dataref(ref, 0)
        b.require(api.get_scalar(ref) == 0, "External change to the fault selector")


def differences(s):
    def split(k):
        return abs(s[k+"_pilot"]-s[k+"_copilot"])
    speed = max(s["airspeed_kts_pilot"], s["airspeed_kts_copilot"])
    match = abs(s["secondary_baro"]-s["baro"]) < .005
    mask = 0
    if speed > 35 and split("airspeed_kts") > (7 if speed > 80 else 10):
        mask |= 1
    if match and split("altitude_ft") > 200:
        mask |= 2
    return mask << 8


def validate(log):
    frames = log["captures"]
    ordered = ["baseline"]+[step for f in FAULTS for step in (f, f+"_restored")]
    b.require(list(frames) == ordered, "Incomplete comparison sequence")
    reference = [(v["kcas"], v["kias"]) for v in t.rows("airspeed") if v["flaps_pct"] == 0]
    base = frames["baseline"]["before"]
    for label, item in frames.items():
        b.require(not item["issues"], f"{label} {item['issues']}")
        for s in (item["before"], item["after"]):
            b.require(s["ias_override"] == s["ias_active"] == 1, label+" released IAS")
            for side, gauge in (("pilot", "airspeed_kts_pilot"), ("stby", "standby_speed")):
                b.require(abs(s[gauge]-base[gauge]) < .65, label+" moved healthy "+side)
                expected = t.interpolate(reference, s["kcas_"+side])
                b.require(abs(expected-s[gauge]) < .65, label+" healthy calibration "+side)
            if label != "cop_asi":
                expected = t.interpolate(reference, s["kcas_copilot"])
                b.require(abs(expected-s["airspeed_kts_copilot"]) < .65,
                          label+" failed to follow secondary pressure")
            if label.endswith("_restored"):
                b.require(s["sensor_compare"] == 0 and differences(s) == 0, label+" stale comparison")
    hold = [s["airspeed_kts_copilot"] for s in log["trace"] if s["cop_asi"] == 6]
    b.require(len(hold) >= 3 and max(hold)-min(hold) < .06, "Secondary indication did not hold")
    b.require(differences(frames["static2_err"]["before"]) == 768,
              "Need a measured IAS and ALT disagreement in this fixture")
    b.require(all(s["servos"] and not s["ap_disc_cause"] for s in log["trace"]),
              "Unexpected disconnect during secondary instrument test")


def run(api, args, log):
    c = air.Flight(api, args, log)
    c.refs.update(EXTRA)
    api.require_datarefs(EXTRA.values())
    start = c.before = log["initial"] = c.read("initial", paused=True)
    a.check_capture(api, args, start)
    b.require(a.heading_alt(start) and start["source"] == 2 and
              abs(start["bank"]) < 3 and abs(start["pa_ft"]-6000) < 80
              and abs(start["fpm"]) < 200 and all(start[k] == 1 for k in air.SELECTED)
              and not any(start[k] for k in (*air.CLEAN, *FAULTS, "ap_disc_cause", "sensor_compare")),
              "Requires aligned offshore 6,000 ft trial")

    def shot(label, fault=None):
        before = c.wait(label+"_before", 2.75)
        capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, label, log, paused=False)
        after = c.read(label+"_after")
        image = pixels.frame_at(args.out, log, label)
        item = log["captures"][label]
        item.update(before=before, after=after, requested=fault)
        for s in (before, after):
            b.require(all(s[k] == (6 if fault == k else 0) for k in FAULTS), label+" other failure")
            b.require(a.heading_alt(s) and s["secondary_baro"] == start["secondary_baro"]
                      and not s["ap_disc_cause"] and s["ap_disc_events"] == start["ap_disc_events"]
                      and s["eis_power_pct"] > 0 and not s["eis_failed_inputs"],
                      label+" healthy primary display changed")
        mask = differences(before)
        flags = [key for k, key in ((256, "IAS"), (512, "ALT")) if mask & k]
        issues = item["issues"] = pixels.check(image, (1, 1), False, False, amber=flags)
        if mask != differences(after):
            issues.append("readings crossed a threshold during capture")
        if any(s["sensor_compare"] != mask for s in (before, after)):
            issues.append(f"expected {mask}, got {before['sensor_compare']} and {after['sensor_compare']}")
        print(label, "IAS1, IAS2, alt1, alt2, compare", *(before[k] for k in
            ("airspeed_kts_pilot", "airspeed_kts_copilot", "altitude_ft_pilot", "altitude_ft_copilot",
             "sensor_compare")), "KCAS", *(before[k] for k in ("kcas_pilot", "kcas_copilot", "kcas_stby")),
              issues, flush=True)
        return before

    try:
        t.pause(api, False, 8)
        c.wait("healthy", 12, air.aligned)
        c.command(b.d.PFD, .75)
        try:
            shot("baseline")
            for fault in FAULTS:
                with error(api, fault):
                    shot(fault, fault)
                shot(fault+"_restored")
        finally:
            c.command(b.d.PFD)
    finally:
        t.pause(api, True, 8)
        after = log["after"] = c.read("paused", paused=True)
        b.require(not any(after[k] for k in (*air.CLEAN, *FAULTS, "ap_disc_cause"))
                  and a.heading_alt(after), "Did not restore offshore case")
    if args.check:
        validate(log)
    log["status"] = "passed" if args.check else "observations_only"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true", help="Require an actual split and healthy calibration")
    p.add_argument("--acf", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.verify = True
    if not t.field_trial(args.acf, 139):
        p.error("Use a dedicated systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", trace=[], commands=[], captures={},
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"split.json").open("x", encoding="utf8") as out:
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
