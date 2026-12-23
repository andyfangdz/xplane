"""Capture a mixture sweep on a dedicated, stabilized SR20 G6 simulator test flight."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

import engine_check as e
import trial as t
from mixture_response import DEEP_LIMIT, steady_power
from lifecycle import field_path
from release import VERSION


SHAFT = t.MOD+"shaft_pct"
NATIVE = "sim/flightmodel2/engines/EGT_CYL_cel"
INDICATED = [t.MOD+f"egt{i}_f" for i in range(1, 5)]
WEIGHT = t.MOD+"egt_cruise_weight"


def temperatures(values):
    """Compare the values used for the bars and marks. Retain the raw probes."""
    raw = [v*1.8+32. for v in values[NATIVE][:4]]
    indicated = [values[key] for key in INDICATED]
    if len(raw) != 4 or not all(900. <= v <= 1690. for v in raw+indicated):
        raise RuntimeError("Missing or out-of-range temperature")
    data = dict(native_f=raw, egt_f=indicated)
    if WEIGHT in values:
        if not 0. <= values[WEIGHT] <= 1.:
            raise RuntimeError("Invalid correction weight")
        data["weight"] = values[WEIGHT]
    return data


def verify_samples(rows):
    if any(not r["assist"] or len(r["egt_f"]) != 4
           or not all(map(math.isfinite, (r["time"], r["gph"], r["mixture"], *r["egt_f"])))
           or r["gph"] < 8 for r in rows):
        raise RuntimeError("Missing EGT, assist or flow during mixture sweep")
    if any(not 0 < b["time"]-a["time"] < 1 for a, b in zip(rows, rows[1:])):
        raise RuntimeError("Missing mixture sweep samples")


def confirmed_window(rows):
    """Verify a continuous post-sweep hold before looking for the cyan marks."""
    if len(rows) < 2:
        return None
    verify_samples(rows)
    first = rows[0]
    peaks = [max(r["egt_f"][i] for r in rows) for i in range(4)]
    start = None
    for r in reversed(rows):
        if (abs(r["mixture"]-rows[-1]["mixture"]) > .001
                or first["mixture"]-r["mixture"] < .005 or first["gph"]-r["gph"] < .05
                or any(p-v < 5 for p, v in zip(peaks, r["egt_f"]))):
            break
        start = r["time"]
    if start is None or rows[-1]["time"]-start < 2.25:
        return None
    return dict(seconds=rows[-1]["time"]-start, peaks_f=peaks,
                delta_f=[v-p for p, v in zip(peaks, rows[-1]["egt_f"])])


def partial_window(rows):
    """Rapid sweep control. Three bars confirm, one has not cooled by 5 F.

    Require measured temperatures and a stable final setting first.
    The detector readback cannot supply a missing temperature peak.
    """
    if len(rows) < 2:
        return None
    verify_samples(rows)
    peaks = [max(r["egt_f"][i] for r in rows) for i in range(4)]
    last = rows[-1]
    residual = [p-v for p, v in zip(peaks, last["egt_f"])]
    rising = [i for i, value in enumerate(residual) if value < 5.]
    if len(rising) != 1:
        return None
    index = rising[0]
    start = None
    for r in reversed(rows):
        if (abs(r["mixture"]-last["mixture"]) > .001
                or rows[0]["mixture"]-r["mixture"] < .005 or rows[0]["gph"]-r["gph"] < .05
                or any((p-v < 5.) != (i == index) for i, (p, v) in enumerate(zip(peaks, r["egt_f"])))):
            break
        start = r["time"]
    if start is None or last["time"]-start < 2.25:
        return None
    return dict(seconds=last["time"]-start, peaks_f=peaks,
                delta_f=[-v for v in residual], unconfirmed=index+1)


def marks(rows, window):
    """Check the result after reconstructing the final hold from the temperatures."""
    incomplete = window.get("unconfirmed")
    for row in rows:
        count, first, last = row["detector"]
        if (count not in range(5) or first not in range(5) or last not in range(5)
                or (last and (count < 4 or last == first)) or (first and count == 0)
                or (incomplete and (count == 4 or last or first == incomplete))):
            raise RuntimeError(f"Invalid lean order {count}, {first}, {last}")
    if count != (3 if incomplete else 4):
        raise RuntimeError(f"Unexpected number of marks {count}")


def run(api, args, log):
    api.refresh_catalogs()
    e.verify_aircraft(api, field_path(args.acf, args.version))
    override = t.REFS["mixture_override"]
    refs = [*e.GUARD, e.ASSIST_ON, e.DECLUTTER_ON, e.STAGE, t.MIXTURE, override,
            t.REFS["pa_ft"], t.REFS["map_inhg"], t.REFS["fuel_kg_s"], NATIVE, SHAFT, *INDICATED]
    if WEIGHT in api.datarefs:
        refs.append(WEIGHT)
    peaks_refs = [t.MOD+"eis_"+k for k in ("peak_count", "first_peak", "last_peak")]
    if not args.require_marks and not args.expect_three and not all(k in api.datarefs for k in peaks_refs):
        peaks_refs.clear()
    refs.extend(peaks_refs)
    clock = ("sim/time/sim_speed", "sim/time/ground_speed")
    controls = ("sim/operation/prefs/replay_mode", "sim/operation/override/override_joystick",
                "sim/operation/override/override_autopilot")
    refs.extend((*clock, *controls))
    api.require_datarefs(refs)
    initial = log["initial"] = api.get_batch(refs)
    # trial.py starts cruise at .55 and can settle there without moving
    # the lever. Include that exact setting with single-precision readback.
    if (initial[t.MOD+"version"] != args.version or e.check(initial, True) != "cruise" or not initial[e.SELECTED]
            or any(initial[k] for k in (e.EIS, e.STAGE, e.ASSIST_ON, e.DECLUTTER_ON, override))
            or not steady_power(initial[SHAFT], initial[SHAFT])
            or initial[clock[0]] not in (0, 1) or initial[clock[1]] != 1 or any(initial[k] for k in controls)
            or abs(initial[t.REFS["pa_ft"]]-6000) > 100
            or abs(initial[t.REFS["map_inhg"]][0]-22.3) > .15 or not .47 < initial[t.MIXTURE] <= .550001):
        raise RuntimeError("Use the paused 6000 ft, 22.3 inHg cruise card on the map")

    def key(cmd):
        api.command(cmd, .2)
        time.sleep(.6)

    def sample():
        s = api.get_batch(refs)
        if (e.check(s, False) != "cruise" or s[override] or not s[e.SELECTED]
                or s[e.EIS] != 3 or s[e.STAGE]
                or any(s[k] != 1 for k in clock) or any(s[k] for k in controls)):
            raise RuntimeError("Lost stable cruise or ENGINE selection")
        rpm = s[t.REFS["rpm"]]
        if isinstance(rpm, list):
            rpm = rpm[0]
        if not steady_power(initial[SHAFT], s[SHAFT]) or not 2435. <= rpm <= 2565.:
            raise RuntimeError("Cruise torque or RPM lost during Assist check")
        row = dict(rpm=rpm, shaft_pct=s[SHAFT], time=s[t.REFS["time"]], mixture=s[t.MIXTURE], assist=s[e.ASSIST_ON],
                   **temperatures(s),
                   gph=s[t.REFS["fuel_kg_s"]][0]*600/t.KG)
        if peaks_refs:
            row["detector"] = [s[r] for r in peaks_refs]
        log["trace"].append(row)
        return row

    popup = False
    try:
        t.pause(api, False, 8)
        time.sleep(.8)
        key(e.KEY)
        sample()
        key(e.MFD)
        popup = True
        api.set_dataref(t.MIXTURE, .62)
        # Keep the same control limits for both schedules. The slower
        # sweep lets the displays settle first and samples through each
        # input. All verification uses simulated timestamps.
        for _ in range(48 if args.slow else 15):
            time.sleep(.4)
            sample()
        key(e.ASSIST)
        if not sample()["assist"]:
            raise RuntimeError("ASSIST did not engage")
        for step in range(1, round((.62-DEEP_LIMIT)/.005)+1):
            setting = max(DEEP_LIMIT, .62-.005*step)
            api.set_dataref(t.MIXTURE, setting)
            for _ in range(3 if args.slow else 1):
                time.sleep(.4)
                row = sample()
                if not row["assist"] or row["gph"] < 8 or abs(row["mixture"]-setting) > .002:
                    raise RuntimeError("Assist or mixture guard during the sweep")
            if step >= 20:
                peaks = [max(r["egt_f"][i] for r in log["trace"] if r["assist"]) for i in range(4)]
                if min(a-b for a, b in zip(peaks, row["egt_f"])) > 15:
                    break
        # A sweep can finish before the detector's two continuous seconds.
        # Hold the last setting. An exact tie leaves the first-cylinder
        # delta blank even after all four peak marks have appeared.
        end = time.monotonic()+(16 if args.slow else 7)
        sweep = [r for r in log["trace"] if r["assist"]]
        if not row["assist"] or not sweep:
            raise RuntimeError("Assist dropped out of the sweep")
        check_window = partial_window if args.expect_three else confirmed_window
        while not (window := check_window(sweep)):
            if time.monotonic() > end:
                raise RuntimeError("Unconfirmed lean assist window")
            time.sleep(.12)
            sweep.append(sample())
        log["post_sweep"] = window
        if peaks_refs:
            marks(sweep, window)
        e.screenshot(api, args.xplane/"Output/screenshots", args.out, "peaks", log, paused=False)
    finally:
        api.set_dataref(t.MIXTURE, initial[t.MIXTURE])
        try:
            if api.get_scalar(e.ASSIST_ON):
                key(e.ASSIST)
            if popup:
                key(e.MFD)
            if api.get_scalar(e.EIS) == 3:
                key(e.KEY)
        finally:
            t.pause(api, True, 8)
            after = log["restored"] = api.get_batch(refs)
            for r in (*e.RESTORE, e.ASSIST_ON, e.STAGE, t.MIXTURE, *peaks_refs):
                if abs(after[r]-initial[r]) > .001:
                    raise RuntimeError(f"Unexpected final state {r}")
    log["status"] = "captured"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--slow", action="store_true", help="Longer entry, ramp and post-sweep hold")
    parser.add_argument("--expect-three", action="store_true", help="Require three rapid-sweep marks and no Last")
    parser.add_argument("--require-marks", action="store_true", help="Require four detected peaks")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--acf", default=t.PATH)
    parser.add_argument("--version", type=int, default=VERSION)
    args = parser.parse_args()
    if args.expect_three and (args.slow or args.require_marks):
        parser.error("The three-mark check uses the rapid sweep alone")
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", trace=[], captures={}, slow=args.slow, expect_three=args.expect_three,
               acf=args.acf, version=args.version,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"lean.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=16) as api:
                run(api, args, log)
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
