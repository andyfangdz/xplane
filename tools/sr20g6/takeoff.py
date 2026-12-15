"""One simulator-only, KCDW runway 22 short-field takeoff in a dedicated Field session."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import time
from types import SimpleNamespace

import controls as c
import trial as t
from release import VERSION


BRAKE = "sim/cockpit2/controls/wheel_brake_ratio"
VALVE = "sim/cockpit2/controls/park_brake_valve"
PUMP = "laminar/sr22/switch/boost_pump"
FINE = "sim/aircraft/prop/acf_min_pitch"
ROLL = "sim/aircraft/overflow/acf_roll_co"
REFS = {k: t.REFS[k] for k in (
    "time", "kias", "pitch", "bank", "elevation_m", "pa_ft", "rpm", "fuel_kg_s",
    "map_inhg", "throttle", "mixture", "flaps", "paused", "servos", "path_override",
    "kg", "wind_mps", "oat_c", "running", "trim", "prop_override", "throttle_override")}
REFS.update({k: t.POS + k for k in (
    "local_x", "local_z", "y_agl", "P", "Q", "R", "psi", "groundspeed", "true_psi")})
REFS.update({k: t.MOD + k for k in ("active", "version", "aircraft_match", "power_loss")})
REFS.update({f"stick_{k}": v for k, v in c.YOKE.items()})
REFS.update(gear="sim/flightmodel2/gear/on_ground", lock=c.LOCK, brake=BRAKE, valve=VALVE,
            applied=BRAKE + "_applied", pump=t.ACT + "fuel_pump_on")
REFS.update({k: t.REFS[k] for k in ("thrust_n", "shaft_w", "blade_deg", "cg_offset_m")})
REFS.update(min_pitch_deg=FINE, rolling_co=ROLL, torque_nm="sim/flightmodel/engine/ENGN_TRQ",
            governor_rpm=t.MOD + "governor_rpm")
LOADING = {"stations": [400, 230, 0], "fuel": [168, 168]}
# Same stations as the trial.py cruise and climb cards at each handbook weight.
LOADINGS = {3150: LOADING, 2600: {"stations": [200, 0, 0], "fuel": [108, 108]}}
# POH 5-20/5-21 approximate liftoff and 50 ft speeds. The short-field rotation
# cue is 71 KIAS at 3,150 lb (POH 4-16); the 2,600 lb cue keeps the same
# 4 kt margin below the published liftoff speed.
# Rotation cues: the 3,150 lb cue is the handbook's; at 2,600 lb the scripted
# pilot's nose lift lags about 4 kt at the forward pilot-only CG (SR20FE_GA1
# b-to-2600), so it starts earlier to lift off at the handbook speed.
# feed: the pilot's fixed back-stick share during rotation. At 2,600 lb with
# only the pilot aboard (forward centre of gravity) 0.145 held the nose
# down until 73 KIAS (SR20FE_SQ2 air-p-to-2600-*).
# lift: more back stick until the climb attitude blends in.
# climb_pitch: the attitude flown to 50 ft. Since 1.26 the wing needs about 2
# degrees more nose-up at 50% flaps and its flaps raise the nose less. The
# earlier stick (0.145, 0.35) and attitude (5.15) held the nose down until 80
# KIAS (SR20FE_FL2 40-to-isa). At 2,600 lb the climb is about 2 degrees steeper.
SPEEDS = {3150: dict(liftoff=75, crossing=81, rotate=71., feed=.33, lift=.12, climb_pitch=7.3),
          2600: dict(liftoff=69, crossing=75, rotate=61., feed=.50, lift=.15, climb_pitch=9.)}
FEET = 1 / .3048
ROTATION = 71.
FIELD_FT = 171.
# Distance acceptance in percent: ground roll, then distance over 50 ft. See takeoff.md.
LIMITS = dict(roll_ft=5., total_ft=7.)


def pressure_altitude(qnh_hpa, field_ft=FIELD_FT):
    """Standard-atmosphere pressure altitude of the field for an altimeter setting."""
    station = qnh_hpa * (1 - 6.87535e-6 * field_ft) ** 5.2559
    return (1 - (station / 1013.25) ** (1 / 5.2559)) / 6.87535e-6


def request(acf=t.PATH, oat=None, qnh=1013.25):
    args = SimpleNamespace(alt=0, lead=0, offset=0, climbing=False, acf=acf)
    data = t.request(args, dict(ktas=0))["data"]
    del data["lle_air_start"]
    data.update(runway_start={"airport_id": "KCDW", "runway": "22"}, ai_aircraft=[])
    # A lower altimeter setting raises the field's pressure altitude, so one
    # runway covers the handbook's altitude rows at the right air density.
    data["weather"]["definition"].update(
        latitude_in_degrees=40.878303, longitude_in_degrees=-74.278445,
        elevation_in_meters=171/FEET, altimeter_setting_in_hpa=qnh,
        temperature_in_degrees_celsius=14.66 if oat is None else oat)
    return {"data": data}


def reference(pa, oat, weight=3150):
    with (t.HERE / "poh/ground.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = [r for r in csv.DictReader(file) if r["phase"] == "takeoff"
                and r["weight_lb"] == str(weight) and r["flaps_pct"] == "50"]

    def distance(key):
        levels = {}
        for row in rows:
            h = float(row["pa_ft"])
            temp = 15 - .00198*h if row["oat_c"] == "ISA" else float(row["oat_c"])
            levels.setdefault(h, []).append((temp, float(row[key])))
        return t.interpolate([(h, t.interpolate(points, oat)) for h, points in levels.items()], pa)

    speeds = SPEEDS[weight]
    # The placard schedule is for a standard day; full rich gives less in warm air.
    gph = t.max_flow(pa, oat) if oat > 15 - .00198*pa + 2 else t.max_flow(pa)
    return dict(pa_ft=pa, oat_c=oat, gph=gph, roll_ft=distance("roll_ft"),
                total_ft=distance("total_ft"), liftoff_kias=speeds["liftoff"],
                crossing_kias=speeds["crossing"], weight_lb=weight)


def relative(s, origin):
    dx, dz = s["local_x"] - origin["local_x"], s["local_z"] - origin["local_z"]
    heading = math.radians(origin["psi"])
    s.update(ft=(dx*math.sin(heading) - dz*math.cos(heading))*FEET,
             lateral_m=dx*math.cos(heading) + dz*math.sin(heading),
             error_deg=(s["psi"] - origin["psi"] + 180) % 360 - 180,
             height_ft=(s["y_agl"] - origin["y_agl"])*FEET)


def read(api, log, phase):
    values = api.get_batch(REFS.values())
    s = {k: values[r][0] if isinstance(values[r], list) else values[r] for k, r in REFS.items()}
    s["wheels"] = sum(values[REFS["gear"]][:3])
    s["gph"] = s["fuel_kg_s"] * 600 / t.KG
    if not all(math.isfinite(v) for v in s.values()):
        raise RuntimeError("Nonfinite telemetry")
    log[phase].append(s)
    if s["paused"] or s["servos"] or s["lock"] != 1 or s["path_override"]:
        raise RuntimeError("Control ownership lost")
    if phase != "settling" and not (s["active"] == s["aircraft_match"] == s["running"]
            == s["throttle_override"] == s["prop_override"] == 1 and s["version"] == log["version"]):
        raise RuntimeError("Unexpected engine or plugin state")
    if any(abs(s[key]-value) > .0001 for key, value in log.get("perturbations", {}).items()):
        raise RuntimeError("Diagnostic setting changed during measurement")
    if abs(s["pitch"]) > 18 or abs(s["bank"]) > 15 or s["kias"] > 110:
        raise RuntimeError("Attitude or speed guard")
    return s


def clamp(value, limit):
    return max(-limit, min(limit, value))


def smoothstep(u):
    u = max(0., min(1., u))
    return u*u*(3-2*u)


def pilot(s, rotating, climb_pitch, dt, crossing, feed, lift):
    # Positive yaw commands right rudder. Heading control alone cannot remove
    # displacement from the runway centerline, hence the small track intercept.
    yaw = .28 - .0024*min(85, s["kias"]) - .095*(s["error_deg"] +
            clamp(.65*s["lateral_m"], 4)) - .037*s["R"]
    roll = -.032*s["bank"] - .006*s["P"]
    pitch = 0.
    if rotating is not None:
        # Wheel contacts can flicker as the struts extend. Flight controls
        # follow a smooth pilot motion independent of the contact switches.
        elapsed = s["time"] - rotating
        rotation = 1.55 + 1.3*elapsed
        climb = climb_pitch + clamp(.48*(s["kias"] - crossing), 2)
        blend = smoothstep((elapsed-1.9)/1.5)
        goal = rotation + (climb-rotation)*blend
        desired = smoothstep((elapsed+.04)/.65)*(
            feed + lift*(1-blend) + .045*(goal - s["pitch"]) - (.025-.007*blend)*s["Q"])
        pitch = s["stick_pitch"] + clamp(desired - s["stick_pitch"], .54*max(0., min(.10, dt)))
    # Up to 0.9 of back stick: at 2,600 lb with only the pilot aboard (forward
    # centre of gravity) 0.40 did not lift the nose before 73 KIAS (SR20FE_SQ1
    # air-to-2600-isa).
    return dict(yaw=clamp(yaw, .9), roll=clamp(roll, .45), pitch=clamp(pitch, .90))


def set_pressure(api, qnh):
    """Move the sea-level pressure after the load: X-Plane 12.4 ignores the
    altimeter setting in a /flight request's weather definition."""
    if abs(qnh - 1013.25) < .01:
        return
    for ref, value in (("sealevel_pressure_pas", qnh*100.), ("qnh_pas", qnh*100.),
                       ("update_immediately", 1)):
        api.set_dataref("sim/weather/region/" + ref, value)


def prepare(api, args, log):
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    weight = log.setdefault("weight_lb", 3150)
    for key, weights in LOADINGS[weight].items():
        ref = t.WT + key
        target = [w*t.KG for w in weights] + [0.]*(len(api.get_raw(ref))-len(weights))
        api.set_dataref(ref, target)
        time.sleep(.4)
        actual = log[key + "_kg"] = api.get_raw(ref)
        if len(actual) != len(target) or any(abs(x-y) > .12 for x, y in zip(actual, target)):
            raise RuntimeError(f"{key} load mismatch")
    # X-Plane automatically closes the parking valve on a braked runway start.
    for ref, value in {BRAKE: 1., t.THROTTLE: .08, t.MIXTURE: 1., c.FLAPS: .5,
                       REFS["trim"]: 0., **dict.fromkeys(c.YOKE.values(), 0.)}.items():
        api.set_dataref(ref, value)
    set_pressure(api, log.get("qnh_hpa") or 1013.25)
    t.pause(api, False, 30)
    api.command(PUMP + "_boost", .2)
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        s = read(api, log, "settling")
        if s["time"] > 4 and s["wheels"] == 3 and s["groundspeed"] < .12 and s["pump"] and (
                s["applied"] > .97 and abs(s["flaps"]-.5) < .01 and s["running"]) and (
                abs(s["pa_ft"] - log.get("expected_pa_ft", FIELD_FT)) < 60):
            break
        if s["time"] > 16:
            raise RuntimeError("Runway or controls did not settle")
        time.sleep(.25)
    else:
        raise TimeoutError("Runway load stalled")
    if abs(s["true_psi"] - 209.6) > 3 or abs(s["pa_ft"] - log.get("expected_pa_ft", FIELD_FT)) > 60:
        raise RuntimeError("Unexpected runway heading or altitude")
    log["target"] = reference(s["pa_ft"], s["oat_c"], weight)
    api.set_dataref(t.THROTTLE, 1.)
    stable = 0
    start = s["time"]
    while time.monotonic() < deadline:
        time.sleep(.33)
        s = read(api, log, "runup")
        if s["groundspeed"] > .5 or s["wheels"] != 3 or abs(s["kg"] - weight*t.KG) > 1:
            raise RuntimeError("Brakes failed to hold or aircraft mass incorrect")
        if s["time"] - start > 16:
            break
        if s["time"] - start < 3:
            continue
        error = log["target"]["gph"] - s["gph"]
        if abs(error) > .18:
            mixture = min(1., max(.8, s["mixture"] + clamp(.012*error, .02)))
            if abs(mixture-s["mixture"]) > .001:
                api.set_dataref(t.MIXTURE, mixture)
                stable = 0
                continue
        stable += 1
        if stable >= 4 and s["rpm"] > 2000 and s["throttle"] > .995:
            return s
    raise RuntimeError("No stabilized full-throttle runup")


def fly(api, log, origin):
    log["release"] = origin
    print("Release", {k: origin[k] for k in ("rpm", "gph", "kg", "pa_ft", "oat_c", "true_psi")}, flush=True)
    api.set_dataref(c.YOKE["yaw"], .28)
    api.command("sim/flight_controls/park_brake_release", .2)
    api.set_dataref(BRAKE, 0.)
    api.set_dataref(VALVE, 0)
    deadline = time.monotonic() + 90
    rotating = None
    previous = origin["time"]
    while time.monotonic() < deadline:
        s = read(api, log, "trace")
        relative(s, origin)
        if abs(s["lateral_m"]) > 13 or abs(s["error_deg"]) > 15 or s["ft"] > 3600:
            raise RuntimeError("Runway excursion guard")
        if s["time"] - origin["time"] > 1 and (s["applied"] > .02 or s["valve"]):
            raise RuntimeError("Wheel brakes remain engaged")
        if s["time"] - origin["time"] > 52:
            break
        if rotating is None and s["kias"] >= log["pilot"]["rotate_kias"]:
            rotating = s["time"]
            log["rotation_kias"] = s["kias"]
        if s["height_ft"] >= 50:
            return
        speeds = SPEEDS[log.get("weight_lb", 3150)]
        inputs = s["commands"] = pilot(s, rotating, log["pilot"]["climb_pitch"], s["time"] - previous,
                                       speeds["crossing"], log["pilot"]["feed"], log["pilot"]["lift"])
        previous = s["time"]
        for axis, value in inputs.items():
            if abs(value - s["stick_" + axis]) > .004:
                api.set_dataref(c.YOKE[axis], value)
    raise TimeoutError("No 50 ft crossing")


def distance_at_speed(samples, kias):
    """Ground distance where the indicated airspeed first reaches kias,
    interpolated; None if it never does. Independent of the rotation."""
    for a, b in zip(samples, samples[1:]):
        if a["kias"] < kias <= b["kias"]:
            return a["ft"] + (kias - a["kias"])/(b["kias"] - a["kias"])*(b["ft"] - a["ft"])
    return None


def score(log):
    samples, start, target = log["trace"], log["release"], log["target"]
    lift = next(i for i, s in enumerate(samples) if s["wheels"] == 0)
    if not lift or len(samples) - lift < 3:
        raise RuntimeError("Missing liftoff bracket")
    a, b = samples[lift-1:lift+1]
    x, y = samples[-2:]
    fraction = (50 - x["height_ft"])/(y["height_ft"] - x["height_ft"])
    if not 0 <= fraction <= 1:
        raise RuntimeError("Missing 50 ft bracket")
    result = log["measured"] = dict(
        roll_ft=(a["ft"]+b["ft"])/2, liftoff_kias=(a["kias"]+b["kias"])/2,
        total_ft=x["ft"] + fraction*(y["ft"]-x["ft"]),
        crossing_kias=x["kias"] + fraction*(y["kias"]-x["kias"]),
        roll_bracket_ft=[a["ft"], b["ft"]], crossing_bracket_ft=[x["ft"], y["ft"]],
        slope_pct=100*(a["elevation_m"] - start["elevation_m"])*FEET/a["ft"])
    errors = log["error_pct"] = {k: 100*(result[k]-target[k])/target[k] for k in ("roll_ft", "total_ft")}
    # Not scored: distance to the handbook lift-off speed against the handbook
    # roll, a measure of acceleration that does not depend on the rotation.
    at_speed = result["ft_at_book_liftoff_kias"] = distance_at_speed(samples, target["liftoff_kias"])
    result["accel_error_pct"] = 100*(at_speed/target["roll_ft"] - 1) if at_speed else None
    reasons = log["rejections"] = []
    if any(p["wheels"] for p in samples[lift:]):
        reasons.append("wheel recontact")
    if (abs(result["liftoff_kias"] - target["liftoff_kias"]) > 3
            or abs(result["crossing_kias"] - target["crossing_kias"]) > 3):
        reasons.append("liftoff or obstacle speed")
    if abs(result["slope_pct"]) > .2:
        reasons.append("runway slope")
    if max(abs(p["lateral_m"]) for p in samples) > 6 or max(abs(p["bank"]) for p in samples) > 5:
        reasons.append("track or bank")
    if max(b["time"]-a["time"] for a, b in zip(samples, samples[1:])) > .35:
        reasons.append("sample gap")
    for name, check in {
        "configuration": lambda p: p["pump"] != 1 or abs(p["flaps"]-.5) > .01 or abs(p["trim"]) > .01,
        "weight": lambda p: abs(p["kg"]-target.get("weight_lb", 3150)*t.KG) > 1,
        "engine": lambda p: p["throttle"] < .995 or abs(p["rpm"]-2700) > 75 or p["power_loss"] > .001,
        "fuel flow": lambda p: abs(p["gph"]-target["gph"]) > 1,
        "weather": lambda p: p["wind_mps"] > .3 or abs(p["oat_c"] - log.get(
            "requested_oat_c", 15 - .00198*p["pa_ft"])) > 2,
    }.items():
        if any(check(p) for p in [start, *samples]):
            reasons.append(name)
    log["limits_pct"] = LIMITS
    log["status"] = ("rejected" if reasons else "diagnostic_only" if log.get("perturbations") or log.get("set") or log.get("pilot_variant")
                     else "out_of_tolerance" if any(abs(errors[k]) > v for k, v in LIMITS.items())
                     else "within_tolerance_pending_log_review")


def run(api, args, log):
    weight = log.setdefault("weight_lb", getattr(args, "weight", 3150))
    log.setdefault("expected_pa_ft", pressure_altitude(getattr(args, "qnh", 1013.25)))
    rotate = SPEEDS[weight]["rotate"]
    usual = dict(rotate_kias=rotate, **{k: SPEEDS[weight][k] for k in ("climb_pitch", "feed", "lift")})
    log["pilot"] = {k: v if getattr(args, k, None) is None else getattr(args, k) for k, v in usual.items()}
    log["pilot_variant"] = log["pilot"] != usual
    t.load(api, args, log)
    api.require_datarefs([*REFS.values(), *c.FOREIGN, c.FLAPS, PUMP])
    # Opening the valve drops line pressure, so restore the valve before the brake.
    before = log["before"] = api.get_batch([*c.YOKE.values(), *c.POWER, VALVE, BRAKE, c.LOCK])
    if before[c.LOCK] or any(api.get_batch(c.FOREIGN).values()) or api.get_scalar(REFS["path_override"]):
        raise RuntimeError("Conflicting control override")
    pump = log["initial_pump"] = api.get_scalar(REFS["pump"])
    settings = log["perturbations"] = {k: v for k, v in (
        ("min_pitch_deg", getattr(args, "fine_stop", None)), ("rolling_co", getattr(args, "rolling_co", None)))
        if v is not None}
    log["set"] = list(getattr(args, "set", None) or [])
    previous = log["settings_before"] = {}
    extra = log["trial_settings"] = {}
    try:
        api.set_dataref(c.LOCK, 1)
        if api.get_scalar(c.LOCK) != 1:
            raise RuntimeError("Could not obtain joystick")
        if log["set"]:
            t.apply_settings(api, args, extra)
        for key, value in settings.items():
            ref = REFS[key]
            old = previous[ref] = api.get_raw(ref)
            api.set_dataref(ref, [value, *old[1:]] if ref == FINE else value)
            observed = api.get_scalar(ref)
            log.setdefault("settings_readback", {})[ref] = observed
            if abs(observed - value) > .0001:
                raise RuntimeError(f"Diagnostic setting not acquired: {ref}")
        origin = prepare(api, args, log)
        fly(api, log, origin)
    finally:
        errors = log["restore_errors"] = []
        try:
            t.pause(api, True, 8)
        except Exception as exc:
            errors.append(repr(exc))
        try:
            t.restore(api, extra)
        except Exception as exc:
            errors.append(repr(exc))
        for ref, value in previous.items():
            try:
                api.set_dataref(ref, value)
                actual = api.get_raw(ref)
                log.setdefault("settings_after", {})[ref] = actual
                if actual != value:
                    errors.append(f"Failed to restore {ref}")
            except Exception as exc:
                errors.append(f"{ref}: {exc}")
        for ref, value in before.items():
            try:
                api.set_dataref(ref, value)
            except Exception as exc:
                errors.append(f"{ref}: {exc}")
        if api.get_scalar(REFS["pump"]) != pump:
            api.command(PUMP + ("_boost" if pump else "_off"), .2)
            time.sleep(.3)
        after = log["after"] = api.get_batch([*before, t.PAUSED])
        after[REFS["pump"]] = api.get_scalar(REFS["pump"])
        if errors or after[t.PAUSED] != 1 or after[REFS["pump"]] != pump or any(
                abs(after[r]-v) > .01 for r, v in before.items()):
            raise RuntimeError("Pilot control restoration failed")
    score(log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--version", default=VERSION, type=int)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--fine-stop", type=float, help="Temporary fine stop in degrees, diagnostics only")
    parser.add_argument("--rolling-co", type=float, help="Temporary rolling friction, diagnostics only")
    parser.add_argument("--set", action="append", metavar="DATAREF=VALUE",
                        help="Temporary tunable value as in trial.py, diagnostics only")
    parser.add_argument("--rotate-kias", type=float, help="Pilot rotation cue, diagnostic variants")
    parser.add_argument("--climb-pitch", type=float, help="Pilot pitch reference, diagnostic variants")
    parser.add_argument("--feed", type=float, help="Pilot's fixed back stick, diagnostic variants")
    parser.add_argument("--lift", type=float, help="Pilot's extra back stick during rotation, diagnostic variants")
    parser.add_argument("--weight", type=int, choices=sorted(LOADINGS), default=3150, help="Handbook table weight, lb")
    parser.add_argument("--qnh", type=float, default=1013.25,
                        help="Altimeter setting, hPa; lower values raise the field's pressure altitude")
    parser.add_argument("--oat", type=float, help="Field temperature, C (default ISA at the pressure altitude)")
    args = parser.parse_args()
    if args.fine_stop is not None and not 5 <= args.fine_stop <= 11:
        parser.error("Fine stop must be 5 to 11 degrees")
    if args.rolling_co is not None and not .01 <= args.rolling_co <= .08:
        parser.error("Rolling friction must be .01 to .08")
    rotate = SPEEDS[args.weight]["rotate"]
    if args.rotate_kias is not None and not rotate <= args.rotate_kias <= rotate + 4 or args.climb_pitch is not None and not 4 <= args.climb_pitch <= 10:
        parser.error("Pilot variants require rotation within 4 kt above the cue and a pitch reference of 4–10 degrees")
    if any(v is not None and not 0 <= v <= .75 for v in (args.feed, args.lift)):
        parser.error("Pilot's back stick must be 0 to .75")
    if not 800 <= args.qnh <= 1050:
        parser.error("Altimeter setting must be 800 to 1050 hPa")
    args.baseline = False
    args.out.mkdir(parents=True, exist_ok=True)
    expected = pressure_altitude(args.qnh)
    oat = 15 - .00198*expected if args.oat is None else args.oat
    log = dict(status="setup_failed", version=args.version, request=request(args.acf, oat, args.qnh), trace=[],
               settling=[], runup=[], trace_refs=REFS, weight_lb=args.weight, qnh_hpa=args.qnh,
               expected_pa_ft=expected, requested_oat_c=oat,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out / "takeoff.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=60, workers=24) as api:
                run(api, args, log)
            print(log["measured"], log["error_pct"], log["rejections"])
        except Exception as exc:
            log["error"] = repr(exc)
            if log["trace"]:
                log["status"] = "rejected"
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)
    return 0 if log["status"] in ("within_tolerance_pending_log_review", "diagnostic_only") else 2


if __name__ == "__main__":
    raise SystemExit(main())
