"""Measure the change of indicated altitude on alternate static in level flight.

Dedicated simulator trial only. The pilot follows independent KCAS and
vertical velocity. Cabin controls and all three barometers are read-only.
The reference is conditional on the POH ventilation setup. This diagnostic
cannot qualify the native instruments or be used for flight planning.
"""
import argparse
import hashlib
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
from statistics import median
import sys

import attitude_card as ac
import flight_clock
from maneuver_checks import check_setup, offset_m
import maneuvers as m
import static_card as sc
import static_motion as sm
import trial as t


# P/N 11934-005 Reissue A, 5-13 through 5-16. Feet to add to desired
# altitude. Clean, 100/120/140 KIAS, at sea level and 5000 ft density
# altitude. The clean row starts at 70, not the first (60 kt) column.
CHART = {
    (0, "pfd"): ((0, 0, 0), (0, 0, 0)),
    (0, "standby"): ((0, -11, -24), (0, -13, -28)),
    (1, "pfd"): ((52, 92, 131), (61, 107, 152)),
    (1, "standby"): ((53, 81, 107), (61, 94, 124)),
}
GAUGES = {"pfd": ("indicated_ft", "kias"), "right": ("copilot_ft", "copilot"),
          "standby": ("standby_ft", "standby")}
BARO = {"baro_"+k: "sim/cockpit2/gauges/actuators/barometer_setting_in_hg_"+k
        for k in ("pilot", "copilot", "stby")}
CABIN = {k: t.MOD+k for k in ("cabin_blower", "cabin_outlet", "hot_air_ratio", "cabin_ac")}
REFS = sm.REFS | BARO | CABIN | {"rho": "sim/weather/rho"}
PHASES = {"primary": (9., 0), "alternate": (12., 1), "restored": (9., 0),
          "repeat": (12., 1), "final": (9., 0)}


def correction(gauge, alternate, kias, density_ft):
    """Bilinear within the diagnostic subset only. Never clamp or extrapolate."""
    if not 100 <= kias <= 140 or not 0 <= density_ft <= 5000 or (alternate, gauge) not in CHART:
        raise ValueError("Outside clean altitude comparison")
    i = int(kias > 120)
    x = (kias-100)/20-i
    lo, hi = (p[i]*(1-x)+p[i+1]*x for p in CHART[alternate, gauge])
    return lo+(hi-lo)*density_ft/5000


def density_altitude(r):
    def standard(kg_m3):
        return (1-(kg_m3/1.225)**(1/4.2561))/6.87535e-6

    if not (0 < r["rho"] < 1.5 and 70000 < r["pressure"] < 105000 and -30 < r["oat_c"] < 40):
        raise ValueError("Invalid atmosphere")
    da = standard(r["rho"])
    if not abs(da-standard(r["pressure"]/(287.05*(r["oat_c"]+273.15)))) < 200:
        raise ValueError("Density inconsistent with local pressure and temperature")
    return da


def fly(api, log, args):
    if sc.TOGGLE not in api.commands:
        raise RuntimeError("Alternate static command unavailable")
    loop, pilot = ac.Segment(api, log, 200.), m.Pilot()
    ready = start = None
    while True:
        r = sm.guide(api, loop, pilot, "settle", 0.)
        start = start or r["time"]
        if r["blockage"] or r["alternate"]:
            raise RuntimeError("Existing blockage or alternate static selection")
        ok = abs(r["kcas"]-sm.SPEED) < .65 and abs(r["local_vy"]/.00508) < 45 and abs(r["bank"]) < 1
        ready = (ready or r["time"]) if ok else None
        if ready and r["time"]-ready >= 5:
            break
        if r["time"]-start > 95:
            raise RuntimeError("No steady level entry")
    log["source_before"] = api.get_batch(list(sm.ORIGINAL))
    if log["source_before"] != sm.ORIGINAL:
        raise RuntimeError("Static source changed before comparison")
    try:
        for name, (duration, alternate) in PHASES.items():
            origin = r["time"]
            if name != "primary":
                api.command(sc.TOGGLE, .12)
            while r["time"]-origin < duration:
                r = sm.guide(api, loop, pilot, name, 0.)
                if r["blockage"] or (r["time"]-origin > .7 and abs(r["alternate"]-alternate) > .01):
                    raise RuntimeError("Unexpected source in "+name)
    finally:
        sm.restore(api, log)
        log["source_after"] = api.get_batch(list(sm.ORIGINAL))
        if log["source_after"] != sm.ORIGINAL:
            raise RuntimeError("Static source not restored")


def measure(name, rows):
    duration, alt = PHASES[name]
    start, end = rows[0]["time"], rows[-1]["time"]
    late = [r for r in rows if end-r["time"] <= 4.]
    if (not duration-.21 <= end-start <= duration+.21 or len(late) < 25
            or end-late[0]["time"] < 3.79):
        raise ValueError("Short or extended phase "+name)
    for r in rows:
        if (not all(math.isfinite(r[k]) for k in (*sm.STATIC, "pa_ft", "alt_ft", "local_vy", "kias"))
                or not r["sound"] > 0 or not 70000 < r["pressure"] < 105000
                or not abs(r["kcas"]-m.stalls.kcas(r["tas_mps"], r["pressure"], r["sound"])) < .001
                or not abs(r["elevation_m"]/.3048-r["alt_ft"]) < .01
                or not abs(r["pa_ft"]-r["alt_ft"]) < 15
                or abs(r["local_vy"]/.00508) > 70 or abs(r["kcas"]-sm.SPEED) > 2.
                or not (abs(r["bank"]) < 2 and abs(r["Q"]) < 1 and abs(r["g"]-1.) < .05)):
            raise ValueError("Unstable or invalid level flight in "+name)
        if r["time"]-start >= .7 and not sc.check(dict(r), alt, False):
            raise ValueError("Unexpected source, airspeed or ownership in "+name)
    if max(r["alt_ft"] for r in rows)-min(r["alt_ft"] for r in rows) > 6:
        raise ValueError("Excessive height change in "+name)
    obs = {k: median(r[k] for r in late) for k in (
        "time", "kcas", "pa_ft", "alt_ft", "pressure", "oat_c", "rho", "vsi", "vsi_right",
        "map_inhg", "rpm", "kg", "cg_offset_m", "kias", "copilot", "standby",
        "indicated_ft", "copilot_ft", "standby_ft")}
    obs["density_ft"] = median(density_altitude(r) for r in late)
    obs["alt_minus_pa_ft"] = {k: median(r[h]-r["pa_ft"] for r in late) for k, (h, _) in GAUGES.items()}
    obs["conditional_chart_ft"] = {
        k: median(correction(k, alt, r[v], density_altitude(r)) for r in late)
        for k, (_, v) in GAUGES.items() if k != "right"}
    obs["vsi_peak_abs_fpm"] = {k: max(abs(r[k]) for r in rows) for k in ("vsi", "vsi_right")}
    return dict(obs, samples=len(rows), late_samples=len(late))


def compare_windows(left, alt, right):
    """Cancel fixed instrument offsets against the two adjacent primary holds."""
    def step(metric):
        return {k: v-(left[metric][k]+right[metric][k])/2 for k, v in alt[metric].items()}

    actual = step("alt_minus_pa_ft")
    target = step("conditional_chart_ft")
    return dict(measured_ft=actual, conditional_chart_ft=target,
                difference_ft={k: actual[k]-v for k, v in target.items()},
                return_change_ft={k: right["alt_minus_pa_ft"][k]-left["alt_minus_pa_ft"][k] for k in actual})


def sources():
    return {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in
            (__file__, m.__file__, sm.__file__, sc.__file__, ac.__file__, t.__file__,
             flight_clock.__file__, Path(t.HERE)/"poh/airspeed.csv", Path(t.HERE)/"poh/airspeed_alternate.csv")}


def score(log):
    a = log["args"]
    check_setup(log)
    if (log["status"] != "observation_pending_log_review" or log.get("error") or log["source_errors"]
            or log["source_before"] != sm.ORIGINAL or log["source_after"] != sm.ORIGINAL
            or not ac.valid_trial(log["version"], log["acf"]) or a["acf"] != log["acf"]
            or a["version"] != log["version"] or a.get("wb_route") or a["weight"] not in (2600, 3150)
            or a["cg"] not in ("fwd", "aft") or a.get("isa", 0) != 0
            or any(a[k] != v for k, v in ac.FIXED.items()) or log["mode"] != a["mode"]
            or log["request"] != sm.request(argparse.Namespace(**a)) or log["sources"] != sources()
            or any(log["sample_refs"].get(k) != v for k, v in REFS.items())):
        raise ValueError("Unexpected altitude comparison trial")
    parts = [(name, list(rows)) for name, rows in groupby(log["trace"], lambda r: r["phase"])]
    if ([k for k, _ in parts] != ["settle", *PHASES]
            or any(r["blockage"] or r["alternate"] for r in parts[0][1])):
        raise ValueError("Missing or repeated phase")
    sequence = [r for _, rows in parts[1:] for r in rows]
    arm = offset_m(a["weight"], a["cg"])
    controls = {k: sequence[0][k] for k in (*BARO, *CABIN)}
    for r in sequence:
        if (any(r[k] != 1 for k in ("lock", "running", "prop_override", "throttle_override", "active", "coupled"))
                or any(r[k] for k in ("blockage", "replay", "ground", "servos", "paused", "warning",
                                      "conflict", "path_override"))
                or r["version"] != a["version"] or not abs(r["flaps"]) < .005 or not abs(r["trim"]) < .003
                or not abs(r["kg"]/t.KG-a["weight"]) < 10 or not abs(r["cg_offset_m"]-arm) < .005
                or not 0 <= r["wind_mps"] < .3 or not 2150 < r["alt_ft"] < 4950):
            raise ValueError("Unexpected aircraft or controls")
        if (any(not abs(r[k]-v) < .001 for k, v in controls.items())
                or any(not 27 < r[k] < 32 for k in BARO)):
            raise ValueError("Invalid or changed barometer or cabin controls")
    timing = flight_clock.compare(sequence)
    if not timing["verified"] or any(not 0 < r["time"]-q["time"] <= .21 for q, r in pairwise(sequence)):
        raise ValueError("Unverified timing")
    phases = {k: measure(k, rows) for k, rows in parts[1:]}
    return dict(clock=timing, weight_lb=a["weight"], cg=a["cg"], controls=controls, phases=phases,
                nominal_book_weight=a["weight"] == 3150, ventilation_verified=False,
                cycles=[compare_windows(*[phases[k] for k in names]) for names in (
                    ("primary", "alternate", "restored"), ("restored", "repeat", "final"))])


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "review":
        for path in sys.argv[2:]:
            data = json.loads(Path(path).read_bytes())
            result = score(data)
            if result != data["result"]:
                raise ValueError("Score changed on replay")
            print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--weight", type=int, choices=(2600, 3150), required=True)
    p.add_argument("--cg", choices=("fwd", "aft"), required=True)
    a = p.parse_args()
    if not ac.valid_trial(a.version, a.acf):
        p.error("Use a separate Field trial")
    vars(a).update(ac.FIXED)
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], sample_refs=REFS,
               request=sm.request(a), status="incomplete", sources=sources())
    a.out.mkdir(parents=True)
    with (a.out/"altitude-source.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=15, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["result"] = score(log)
            print("Level altitude source response observed", flush=True)
            return 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    raise SystemExit(main())
