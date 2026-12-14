"""Simulator-only wings-level stall cards. Use only in a dedicated Field session."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import time

import controls
import trial
from release import VERSION


FS = {"fwd": 141.1, "aft": 148.1, "loaded": 145.656}
STATIONS = {"fwd": [400., 230.], "aft": [230., 400.], "loaded": [440., 190.]}
EMPTY_FS = 141.68
ELEMENT = "sim/flightmodel2/wing/elements/element_"
AREA = ELEMENT + "surface_area_mtr_sq"
REFS = {k: trial.REFS[k] for k in ("time", "paused", "servos", "path_override", "running", "rpm",
    "map_inhg", "throttle", "thro_use", "tas_mps", "fpm", "pa_ft", "oat_c", "wind_mps",
    "blade_deg", "shaft_w", "thrust_n", "prop_override", "throttle_override",
    "kg", "cg_offset_m", "flaps", "bank", "alpha", "pitch", "beta", "trim")}
REFS.update(g="sim/flightmodel/forces/g_nrml", P=trial.POS + "P", Q=trial.POS + "Q", R=trial.POS + "R",
            warning="sim/cockpit2/annunciators/stall_warning", pressure=trial.WX + "barometer_current_pas",
            cockpit_kcas="sim/cockpit2/gauges/indicators/calibrated_airspeed_kts_pilot",
            cockpit_kias="sim/cockpit2/gauges/indicators/airspeed_kts_pilot",
            raw_kias=trial.POS + "indicated_airspeed",
            sound=trial.WX + "speed_sound_ms", stalled=ELEMENT + "is_stalled", aoa=ELEMENT + "AOA_deg",
            lock=controls.LOCK, active=trial.MOD + "active", version=trial.MOD + "version",
            coupled=trial.MOD + "coupled", throttle_cmd=trial.MOD + "throttle_cmd",
            surfaces=controls.REFS["elevator"],
            elevator=controls.YOKE["pitch"], aileron=controls.YOKE["roll"], rudder=controls.YOKE["yaw"])
INSTRUMENT_REFS = dict(ias_override="sim/operation/override/override_ias", ias_active=trial.MOD + "ias_active",
                       field_kias=trial.MOD + "kias", field_kcas=trial.MOD + "kcas")


def bounded(x, limit):
    return min(limit, max(-limit, x))


def target(cg, flaps):
    if cg == "loaded":
        return dict(cg=cg, fs=FS[cg], flaps=flaps, kias=None, kcas=None)
    with (trial.HERE / "poh/stall.csv").open(encoding="utf-8-sig", newline="") as stream:
        row = next(r for r in csv.DictReader(stream) if r["cg"] == cg
                   and int(r["flaps_pct"]) == flaps and r["bank_deg"] == "0")
    return dict(cg=cg, fs=FS[cg], flaps=flaps, kias=float(row["kias"]), kcas=float(row["kcas"]))


def kcas(tas, pressure, sound):
    # Subsonic pitot impact pressure converted back to speed at standard sea level.
    qc = pressure * ((1 + .2 * (tas / sound)**2)**3.5 - 1)
    return 340.294 * math.sqrt(5 * ((1 + qc / 101325.)**(2/7) - 1)) / trial.MPS


def main_wing(area):
    # The ACF panels are 2..7. Some XP builds compress the empty first pair.
    expected = [10.7 * 4.3, 5.6 * 3.3, 2.85 * 2.175]
    sums = [sum(area[i:i + 10]) for i in range(0, 80, 10)]
    for start in (0, 2):
        if all(abs(sums[start + i] / (expected[i // 2] * .092903) - 1) < .3 for i in range(6)):
            return [i for i in range(10 * start, 10 * (start + 6)) if area[i] > .0001]
    raise ValueError(f"Unknown wing panel areas m2: {sums}")


def tail_elements(area, wing):
    # The two horizontal panels follow the six main panels. Validate their
    # measured areas before interpreting the element telemetry as tail data.
    start = (min(wing) // 10 + 6) * 10
    expected = 6.4 * (2.6 + 1.7) / 2 * .092903
    for i in (start, start + 10):
        if abs(sum(area[i:i+10]) / expected - 1) > .05:
            raise ValueError("Unexpected horizontal stabilizer mapping")
    return [i for i in range(start, start+20) if area[i] > .0001]


def trim_setting(value):
    trim = float(value)
    if not 0 <= trim <= .50:
        raise argparse.ArgumentTypeError("Use a fixed entry trim in [0, .50]")
    return trim


def read(api, log, phase):
    refs = log["sample_refs"]
    raw = api.get_batch(list(dict.fromkeys(refs.values())))
    s = {k: raw[v] for k, v in refs.items()}
    flags, aoa = s.pop("stalled"), s.pop("aoa")
    # 'elevator' is pilot demand. The actual travel at each hinge can
    # differ from that input due to reversible trim and aerodynamic loading.
    s["elevator_l_deg"], s["elevator_r_deg"] = s.pop("surfaces")[8:10]
    if not all(-25.05 <= s[key] <= 15.05 for key in ("elevator_l_deg", "elevator_r_deg")):
        raise RuntimeError("Elevator outside physical travel")
    for k, v in s.items():
        if isinstance(v, list):
            s[k] = v[0]
    s["fs"] = EMPTY_FS + s["cg_offset_m"] / .0254
    s["kias"] = s["cockpit_kias"]
    s["kcas"] = kcas(s["tas_mps"], s["pressure"], s["sound"]) if s["sound"] > 0 else 0
    if "indices" not in log and s["time"] > .5:
        log["areas"] = api.get_raw(AREA)
        log["indices"] = main_wing(log["areas"])
        log["tail_indices"] = tail_elements(log["areas"], log["indices"])
    if "indices" in log:
        indices, area = log["indices"], log["areas"]
        total = sum(area[i] for i in indices)
        s["stalled"] = sum(area[i] for i in indices if flags[i] > .5) / total
        s["wing_alpha"] = sum(area[i] * aoa[i] for i in indices) / total
        s["max_alpha"] = max(aoa[i] for i in indices)
        tail = log["tail_indices"]
        tail_area = sum(area[i] for i in tail)
        s["tail_alpha"] = sum(area[i] * aoa[i] for i in tail) / tail_area
        s["tail_stalled"] = sum(area[i] for i in tail if flags[i] > .5) / tail_area
    s["phase"] = phase
    log["trace"].append(s)
    if s["lock"] != 1 or s["servos"] or s["path_override"] or s["paused"]:
        raise RuntimeError("Unexpected control ownership")
    if abs(s["bank"]) > 25 or abs(s["pitch"]) > 30 or abs(s["fpm"]) > 4200:
        raise RuntimeError("Flight envelope guard")
    return s


def configured(s, t, version):
    return (s["active"] == 1 and s["version"] == version and s["running"] and
            (version < 112 or (s["ias_override"] == s["ias_active"] == 1 and
             abs(s["kias"] - s["field_kias"]) < 1. and abs(s["kcas"] - s["field_kcas"]) < 1.)) and
            s["coupled"] == s["prop_override"] == s["throttle_override"] == 1 and
            abs(s["kg"] - 3150 * trial.KG) < 1.5 and abs(s["fs"] - t["fs"]) < .15
            and abs(s["flaps"] * 100 - t["flaps"]) < 1 and s["wind_mps"] < .3)


def entry(s, t, version):
    return (configured(s, t, version) and abs(s["bank"]) < 3 and abs(s["Q"]) < 2
            and abs(s["g"] - 1) < .05 and abs(s["fpm"]) < 400
            and (t["kias"] or 71) + 13 <= s["kias"] < 110 and s["stalled"] < .03 and not s["warning"])


def broken(s):
    return s["stalled"] >= .12 and (s["g"] < .88 or s["fpm"] < s.get("aim_fpm", 0.) - 500)


def aim_fpm(tas_mps, idle_sec):
    # A ~2.2 degree glide adds ~0.73 kt/s through gravity at idle,
    # reducing the observed 1.7-1.8 kt/s free deceleration toward 1 kt/s.
    return -tas_mps * .038 / .00508 * min(1., max(0., idle_sec / 2.))


def measure(api, log):
    t = log["target"]
    gate = idle = event = previous = None
    stick, report = 0., 0.
    deadline = time.monotonic() + 110
    while time.monotonic() < deadline:
        time.sleep(.025)
        s = read(api, log, "setup" if idle is None else "idle")
        now = s["time"]
        if now < .6 or previous is None:
            previous = now
            continue
        dt = min(.15, now - previous)
        if dt <= 0:
            continue
        previous = now
        s["aim_fpm"] = aim_fpm(s["tas_mps"], now - idle["time"]) if idle else 0.
        if now > report:
            print(*(f"{k}={s[k]:.3f}" for k in ("time","fs","flaps","bank","kias","g","fpm",
                  "Q","alpha","stalled","warning","elevator","throttle")), flush=True)
            report = now + 2
        if now > 3 and (s["kias"] < 42 or s["kias"] > 135 or s["pa_ft"] < 3500):
            raise RuntimeError("Speed or altitude guard")
        if now > 2 and abs(s["fs"] - t["fs"]) >= .15:
            raise RuntimeError(f"CG readback FS {s['fs']:.3f} outside requested FS {t['fs']:.3f}")
        if idle is None:
            if now > 35:
                raise RuntimeError("No sustained entry")
            if now > 2 and entry(s, t, log["version"]):
                if gate is None:
                    gate = now
                if now - gate >= 2:
                    log["entry"] = idle = s
                    api.set_dataref(trial.THROTTLE, 0.)
            else:
                gate = None
        elif event is None:
            if now - idle["time"] > 50:
                raise RuntimeError("No aerodynamic break")
            if broken(s):
                log["break"] = event = s
        elif now - event["time"] >= .6:
            return
        # Pilot-axis commands only. Keep the wings level and seek one g
        # with a bounded adjustment for sink. Stop pulling after the break.
        roll = bounded(-.060*s["bank"] - .021*s["P"], .35)
        demand = 1 - bounded(.00032*(s["fpm"] - s["aim_fpm"]), .12)
        # Forward-CG tests may need the full physical pitch-axis travel.
        # Keep the same control rate, aerodynamic event and safety checks.
        stick = bounded(stick + dt * bounded(1.15*(demand-s["g"]) - .028*s["Q"], .45),
                        log.get("stick_limit", .92))
        if event is None:
            api.set_dataref(controls.YOKE["pitch"], stick)
        api.set_dataref(controls.YOKE["roll"], roll)
    raise TimeoutError("Simulator clock stalled")


def analyze(log):
    t, start, end = log["target"], log["entry"], log["break"]
    trace = [s for s in log["trace"] if start["time"] <= s["time"] <= end["time"]]
    near = [s for s in trace if end["time"] - s["time"] <= 3]
    warning = next((s for s in trace if s["warning"]), None)
    onset = next(s for s in trace if s["stalled"] >= .03)
    decel = (start["kias"] - end["kias"]) / (end["time"] - start["time"])
    reasons = []
    if any(not configured(s, t, log["version"]) for s in trace):
        reasons.append("Configuration or mass/CG changed")
    if max(abs(s["bank"]) for s in near) > 3:
        reasons.append("Pre-break bank exceeded 3 degrees")
    if not .10 <= decel <= 1.50:
        reasons.append("Entry-to-break deceleration outside 0.10–1.50 kt/s")
    if any(max(abs(s[k]) for k in ("throttle", "throttle_cmd", "thro_use")) > .01
           for s in trace if s["time"] > start["time"] + .5):
        reasons.append("Power above idle")
    if end["time"] - start["time"] < 3 or len(near) < 10:
        reasons.append("Insufficient pre-break observations")
    log["summary"] = dict(status="rejected" if reasons else "measured_pending_log_review", reasons=reasons,
        cg=t["cg"], flaps=t["flaps"], onset_kias=onset["kias"], kias=end["kias"], kcas=end["kcas"],
        error_kias=end["kias"]-t["kias"] if t["kias"] is not None else None,
        error_kcas=end["kcas"]-t["kcas"] if t["kcas"] is not None else None,
        decel_kt_s=decel, onset_kcas=onset["kcas"], cockpit_kcas=end["cockpit_kcas"],
        cockpit_kias=end["cockpit_kias"], raw_kias=end["raw_kias"],
        warning_kias=warning["kias"] if warning else None,
        lead_kias=warning["kias"]-end["kias"] if warning else None,
        lead_s=end["time"]-warning["time"] if warning else None,
        break_time=end["time"], entry_time=start["time"], entry_kias=start["kias"],
        break_fs=end["fs"], break_lb=end["kg"] / trial.KG, break_g=end["g"],
        break_fpm=end["fpm"], break_fraction=end["stalled"],
        max_bank=max(abs(s["bank"]) for s in near))
    print(log["summary"], flush=True)


def report(folder, results):
    columns = sorted({key for row in results for key in row})
    with (folder / "cards.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(results)
    groups = {}
    for row in results:
        if row["status"] == "measured_pending_log_review":
            groups.setdefault(f"{row['cg']}-{row['flaps']}", []).append(row)
    summary = {}
    for key, records in groups.items():
        summary[key] = {"cards": [r["card"] for r in records]}
        for field in ("kias", "kcas", "raw_kias", "cockpit_kcas", "error_kias", "error_kcas", "lead_kias", "decel_kt_s"):
            values = [r[field] for r in records if r[field] is not None]
            if values:
                summary[key][field] = dict(n=len(values), mean=fmean(values), low=min(values), high=max(values))
    (folder / "pending-review.json").write_text(json.dumps(summary, indent=2), encoding="utf8")


def card(api, args, log):
    trial.load(api, args, log)
    t = log["target"]
    if args.version >= 112:
        log["sample_refs"].update(INSTRUMENT_REFS)
    for ref in api.datarefs:
        if ref.startswith(trial.MOD) and any(x in ref for x in ("stall", "force", "warning")):
            log["sample_refs"][ref] = ref
    api.require_datarefs([*log["sample_refs"].values(), AREA, *controls.FOREIGN])
    settings = {trial.THROTTLE: .54 + .0019*t["flaps"], trial.MIXTURE: .8,
                trial.REFS["trim"]: args.trim, controls.FLAPS: t["flaps"] / 100}
    before = log["before"] = api.get_batch([controls.LOCK, *controls.FOREIGN, *controls.YOKE.values(), *settings])
    if any(before[k] for k in [controls.LOCK, *controls.FOREIGN]) or api.get_scalar(trial.REFS["path_override"]):
        raise RuntimeError("Existing control override")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    masses_lb = STATIONS[t["cg"]]
    for name, masses in (("stations", masses_lb), ("fuel", [168., 168.])):
        ref = trial.WT + name
        api.set_dataref(ref, [w * trial.KG for w in masses] + [0.] * (len(api.get_raw(ref))-2))
        time.sleep(.4)
        log[name] = api.get_raw(ref)
    cg = trial.REFS["cg_offset_m"]
    log["unadjusted"] = api.get_batch([cg])
    if api.get_scalar(trial.PAUSED) != 1:
        raise RuntimeError("Pause lost")
    try:
        api.set_dataref(controls.LOCK, 1)
        for key in controls.YOKE.values():
            api.set_dataref(key, 0.)
        for ref, value in settings.items():
            api.set_dataref(ref, value)
        trial.pause(api, False, 15)
        measure(api, log)
        analyze(log)
    finally:
        errors = log["restore_errors"] = []
        try:
            trial.pause(api, True, 5)
        except Exception as exc:
            errors.append(repr(exc))
        for ref in (*controls.YOKE.values(), *settings, controls.LOCK):
            try:
                api.set_dataref(ref, before[ref])
            except Exception as exc:
                errors.append(repr(exc))
        log["after"] = api.get_batch([trial.PAUSED, *before])
        if abs(log["after"][trial.REFS["trim"]] - before[trial.REFS["trim"]]) > .001:
            errors.append("Trim restoration mismatch")
        if errors or log["after"][trial.PAUSED] != 1 or log["after"][controls.LOCK]:
            raise RuntimeError("Failed to restore controls or pause")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--acf", default=trial.PATH, help="Aircraft file relative to the simulator root")
    p.add_argument("--flaps", choices=["0","50","100","all"], default="0")
    p.add_argument("--cg", choices=["fwd","aft","both","loaded"], default="aft")
    p.add_argument("--repeat", type=int, choices=[1,2,3], default=1)
    p.add_argument("--full-throw", action="store_true", help="Allow full pilot pitch input at the stall")
    p.add_argument("--trim", type=trim_setting, default=.16,
                   help="Fixed pitch trim for the entire card, 0 to .50 (default .16)")
    p.add_argument("--offset", type=float, default=790.)
    args = p.parse_args()
    args.alt, args.lead, args.climbing, args.baseline = 6000, 0, False, False
    args.out.mkdir(parents=True, exist_ok=False)
    failed = False
    results = []
    for cg in (["fwd","aft"] if args.cg == "both" else [args.cg]):
        for flap in ([0,50,100] if args.flaps == "all" else [int(args.flaps)]):
            for n in range(args.repeat):
                name = f"{cg}-{flap}-{n+1}"
                request = trial.request(args, {"ktas": 107.})
                request["data"]["lle_air_start"]["pitch_in_degrees"] = 4.
                log = dict(trace=[], request=request, target=target(cg, flap), version=args.version,
                           stick_limit=1. if args.full_throw else .92, trim_setting=args.trim,
                           sample_refs=dict(REFS), script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
                try:
                    with trial.XPlaneApi(args.port, timeout=15, workers=8) as api:
                        card(api, args, log)
                    failed |= log["summary"]["status"] == "rejected"
                except Exception as exc:
                    log["error"] = repr(exc)
                    log["summary"] = dict(status="rejected" if "entry" in log else "setup-failure")
                    raise
                finally:
                    suffix = ".setup-failure" if "entry" not in log else ""
                    (args.out / f"{name}{suffix}.json").write_text(json.dumps(log, indent=2), encoding="utf8")
                    results.append({"card":name, "cg":cg, "flaps":flap, "error":log.get("error"),
                                    **log.get("summary", {"status":"interrupted"})})
                    report(args.out, results)
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
