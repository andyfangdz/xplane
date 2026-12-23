"""Compare the coupled AFCS with a manually selected second sensor.

Use only on a fresh, hidden offshore entry. Compare a healthy selection
with a secondary static-system error before and after returning to ADC 1.
Do not move a control axis, change baro, or select any new guidance mode.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
from afcs_esp import hidden
import air_sensors as air
from backup_card import require
import capture
import cas_card as cas
import sensor_labels as pixels
import sensor_split as split
import trial as t

EXTRA = {**split.EXTRA, **{k: v for k, v in cas.REFS.items() if k.startswith("line_")
                           or k in ("cas_chimes", "cas_cautions", "cas_unacked", "cas_practice")}}


def run(api, args, log):
    c = air.Flight(api, args, log)
    c.refs.update(EXTRA)
    api.require_datarefs(set(EXTRA.values()))
    start = c.before = log["initial"] = c.read("initial", paused=True)
    a.check_capture(api, args, start)
    require(a.heading_alt(start) and start["source"] == 2 and abs(start["bank"]) < 3
            and abs(start["pa_ft"]-6000) < 80 and abs(start["fpm"]) < 170
            and all(start[k] == 1 for k in air.SELECTED) and air.aligned(start)
            and not any(start[k] for k in (*air.CLEAN, *split.FAULTS, "ap_disc_cause", "disc_held",
                                           "cas_practice")), "Fresh HDG/ALT on the pilot side required")

    def shot(label, selection, split_air=False):
        before = c.wait(label+"_before", 2.7 if split_air else .95)
        capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, label, log, paused=False)
        after = c.read(label+"_after")
        image = pixels.frame_at(args.out, log, label)
        item = log["captures"][label]
        item.update(before=before, after=after, selected=selection, ap_pixels=air.ap_pixels(image))
        mask = split.differences(before)
        flags = [key for k, key in ((256, "IAS"), (512, "ALT")) if mask & k]
        issues = item["issues"] = pixels.check(image, selection, False, False, amber=flags)
        if pixels.highlights(image) != selection:
            issues.append("Source key highlight")
        for s in (before, after):
            require(s["static2_err"] == 6*split_air and not s["cop_asi"] and not s["cop_alt"]
                    and not any(s[k] for k in air.CLEAN) and s["secondary_baro"] == start["secondary_baro"]
                    and tuple(s[k] for k in air.SELECTED) == (*selection, 1, 1)
                    and a.heading_alt(s) and s["ap_disc_events"] == start["ap_disc_events"],
                    label+" unexpected source, equipment or AP change")
            if s["sensor_compare"] != mask or mask != split.differences(s):
                issues.append("Inconsistent comparison")
        print(label, "tapes 1/2, altitude 1/2, hold, fpm, compare",
              *(round(before[k], 2) for k in ("airspeed_kts_pilot", "airspeed_kts_copilot",
                "altitude_ft_pilot", "altitude_ft_copilot", "altitude_hold_ft", "fpm", "sensor_compare")),
              cas.lines(before), issues, flush=True)

    try:
        t.pause(api, False, 8)
        c.wait("ready", 16.)
        c.command(air.b.d.PFD, .75)
        try:
            c.key(3)
            try:
                shot("original", (1, 1))
                c.key(4)
                shot("alternate", (2, 1))
                with split.error(api, "static2_err"):
                    shot("disagree", (2, 1), True)
                    c.key(3)
                    shot("primary", (1, 1), True)
                c.wait("settle", 8., air.aligned)
                shot("matched", (1, 1))
                c.key(7)
                shot("attitude", (1, 2))
                c.key(4)
                shot("both", (2, 2))
                c.key(6)
                c.key(3)
                shot("restored", (1, 1))
            finally:
                if api.get_scalar(c.refs["adc_source"]) == 2:
                    c.key(3)
                if api.get_scalar(c.refs["ahrs_source"]) == 2:
                    c.key(6)
                c.key(11)
        finally:
            c.command(air.b.d.PFD)
    finally:
        t.pause(api, True, 8)
        end = log["after"] = c.read("paused", paused=True)
        require(all(end[k] == 1 for k in air.SELECTED) and a.heading_alt(end) and not any(end[k]
                for k in (*air.CLEAN, *split.FAULTS, "ap_disc_cause")), "Restoration")
    if args.check:
        log["result"] = verify(log)
    log["status"] = "passed" if args.check else "observations_only"


def verify(log):
    result = {}
    exposures = {"original": (1, 1, 0), "alternate": (2, 1, 1), "disagree": (2, 1, 1),
                 "primary": (1, 1, 1), "matched": (1, 1, 1), "attitude": (1, 2, 2),
                 "both": (2, 2, 3), "restored": (1, 1, 3)}
    require(log["captures"].keys() == exposures.keys(), "Incomplete sensor cycle")
    tone = log["captures"]["original"]["after"]["cas_chimes"]
    for name, (adc, ahrs, chimes) in exposures.items():
        item = log["captures"][name]
        expected = {k for k, n in (("AP/PFD DIF ADC", adc), ("AP/PFD DIF AHRS", ahrs)) if n == 2}
        require(not item["issues"] and item["ap_pixels"]["ap"] and not item["ap_pixels"]["fd"],
                name+" missing scale, label or selection")
        split_air = name in ("disagree", "primary")
        for row in (item["before"], item["after"]):
            shown = {k for k, level, acked in cas.lines(row) if level == cas.CAUTION and not acked
                     and k.startswith("AP/PFD")}
            require(shown == expected and row["cas_chimes"] == tone+chimes
                    and not any(k == "NO ADC MODES" or (k.startswith("AP/PFD") and k not in expected)
                                for k, _, _ in cas.lines(row)), name+" caution or unexpected tone")
            require((row["adc_source"], row["ahrs_source"]) == (adc, ahrs)
                    and row["sensor_compare"] == (768 if split_air else 0)
                    and row["altitude_hold_ft"] == 6000 and abs(row["altitude_ft_pilot"]-6000) < 5
                    and abs(row["fpm"]) < 40 and a.heading_alt(row), name+" lost HDG/ALT or wrong reference")
            if split_air:
                require(row["airspeed_kts_pilot"]-row["airspeed_kts_copilot"] > 8.
                        and row["altitude_ft_pilot"]-row["altitude_ft_copilot"] > 700.,
                        name+" insufficient sensor error")
        s = item["before"]
        result[name] = [s["altitude_ft_pilot"], s["altitude_ft_copilot"], s["fpm"], sorted(expected)]
    require(all(a.heading_alt(s) and not s["ap_disc_cause"] for s in log["trace"]), "AP interruption")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true", dest="check", help="Require source cues and HDG/ALT continuity")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, first="u"):
        p.error("Use a separate 1.39U or later systems trial")
    hidden(args)
    args.case, args.verify = "split", True
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, verify=args.check, status="incomplete",
               trace=[], commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"coupling.json").open("x", encoding="utf8") as out:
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
