"""Dedicated SR20 G6 simulated 3-degree final at KCDW 22. See landing.md."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
from itertools import combinations
import json
import math
from pathlib import Path
import time

import controls as c
import landing_conditions as lc
import takeoff
import trial as t
from airframe import EMPTY_FS
from wheel_log import landing_contact
from wheel_log import check as check_recorder
from flight_test.geometry import FEET_PER_METER as FT, KCDW_RUNWAY_22 as RW, limit, wrap_180
from release import VERSION
from runway_limits import LIMITS, outside

TOES = c.OVERRIDE + "toe_brakes"
VALVE = "sim/cockpit2/controls/park_brake_valve"
BRAKE = "sim/cockpit2/controls/wheel_brake_ratio"
LEFT, RIGHT = ["sim/cockpit2/controls/" + side + "_brake_ratio" for side in ("left", "right")]
POWER = {t.THROTTLE: .39, t.MIXTURE: 1., t.REFS["trim"]: 0., c.FLAPS: 1.}
PUMP = "laminar/sr22/switch/boost_pump"
SLOPE = math.tan(math.radians(3))
START = -8900.
BRAKE_LIMIT = .13
SQUEEZE_SEC = 2.
TIRE = "sim/flightmodel2/gear/tire_"
REFS = {k: t.REFS[k] for k in ("time", "paused", "pa_ft", "oat_c", "wind_mps", "kias", "pitch",
        "bank", "beta", "flaps", "kg", "throttle", "mixture", "servos", "running", "path_override",
        "elevation_m", "fuel_kg_s", "prop_override", "throttle_override")}
REFS.update({key: t.POS + key for key in ("latitude", "longitude", "true_psi", "y_agl", "groundspeed",
                                          "local_x", "local_z", "local_vx", "local_vy", "local_vz",
                                          "P", "Q", "R")})
REFS.update(active=t.MOD+"active", version=t.MOD+"version", lock=c.LOCK, toes=TOES, left=LEFT, right=RIGHT,
            g="sim/flightmodel/forces/g_nrml", gear="sim/flightmodel2/gear/on_ground",
            aero_y_n="sim/flightmodel/forces/fnrml_aero", gear_y_n="sim/flightmodel/forces/fnrml_gear",
            tire_vertical=TIRE+"vertical_force_n_mtr",
            skid="sim/flightmodel2/gear/tire_skid_ratio", pitch_in=c.YOKE["pitch"],
            roll_in=c.YOKE["roll"], yaw_in=c.YOKE["yaw"], pump=t.ACT+"fuel_pump_on",
            cg=t.REFS["cg_offset_m"], match=t.MOD+"aircraft_match",
            loss=t.MOD+"power_loss", valve=VALVE, overall_brake=BRAKE,
            min_pitch_deg="sim/aircraft/prop/acf_min_pitch",
            rolling_co="sim/aircraft/overflow/acf_roll_co", flap_cd=t.REFS["flap_cd"],
            flap_cm=t.REFS["flap_cm"], brake_co=t.REFS["brake_co"])
WHEELS = dict(tire_brake=TIRE+"part_brake", skid_mps=TIRE+"skid_speed_mtr_sec",
              omega=TIRE+"rotation_speed_rad_sec", radius=TIRE+"radius_mtrs")
REFS.update(WHEELS)


# POH 5-38..40: speed over the 50 ft obstacle by flap setting.
APPROACH = {100: 78., 50: 82., 0: 87.}


def roundout_height(profile, flaps):
    """Simulator pilot cue only. Power reduction and brake timing stay fixed."""
    return 36. if profile in ("revised", "later") and flaps == 50 else 50.


def targets(pa, oat, flaps=100):
    with (t.HERE / "poh/ground.csv").open(newline="") as src:
        table = [r for r in csv.DictReader(src) if r["phase"] == "landing"
                 and r["flaps_pct"] == str(flaps) and r["weight_lb"] == "3150"]
    standard = 15 - .00198 * pa

    def field(k):
        def at(temp):
            return t.interpolate([(float(r["pa_ft"]), float(r[k])) for r in table
                                  if r["oat_c"] == str(temp)], pa)
        return t.interpolate([(temp, at(temp)) for temp in range(0, 51, 10) if temp != standard]
                             + [(standard, at("ISA"))], oat)
    return dict(pa_ft=pa, oat_c=oat, roll_ft=field("roll_ft"), total_ft=field("total_ft"))


def request(args):
    speed = APPROACH[getattr(args, "flaps", 100)]
    payload = t.request(argparse.Namespace(alt=700, offset=0, lead=0, climbing=False, acf=getattr(args, "acf", t.PATH)),
                        {"ktas": speed + 8})
    data = payload["data"]
    rw = lc.RUNWAYS[getattr(args, "field", "KCDW")]
    lat, lon = rw.point(START)
    crosswind = getattr(args, "crosswind_kt", 0.)
    crab = lc.crab_deg(crosswind, data["lle_air_start"]["speed_in_meters_per_second"])
    data["lle_air_start"].update(latitude=lat, longitude=lon, heading_true=rw.heading_true_deg+crab,
                                 elevation_in_meters=(args.runway_ft + 54 - START*SLOPE + args.offset)/FT,
                                 pitch_in_degrees=2.)
    data["weather"]["definition"].update(latitude_in_degrees=lat, longitude_in_degrees=lon)
    if crosswind:
        data["weather"]["definition"]["wind"] = lc.wind_layers(rw, crosswind)
    # As in takeoff.py: the altimeter setting moves the field's pressure altitude.
    # The temperature is defined at sea level, so add the standard lapse to the field.
    qnh = getattr(args, "qnh", None)
    if qnh is not None:
        data["weather"]["definition"]["altimeter_setting_in_hpa"] = qnh
    if getattr(args, "oat", None) is not None:
        data["weather"]["definition"]["temperature_in_degrees_celsius"] = args.oat + .00198*args.runway_ft
    data["ai_aircraft"] = []
    return payload


def telemetry(version):
    if version < 135:
        return REFS
    refs = REFS | {key: t.MOD + key for key in ("brake_main_n", "brake_factor", "mains_off", "brake_phase")}
    if version >= 138:
        # Read only. Preserve the engine response on final and through power reduction.
        refs.update({k: t.REFS[k] for k in ("rpm", "map_inhg", "shaft_w", "blade_deg")})
    return refs


def read(api, log, phase="trace"):
    refs = log.get("telemetry", REFS)
    raw = api.get_batch(refs.values())
    s = {}
    for k, ref in refs.items():
        v = raw[ref]
        if k in ("gear", "skid", "tire_vertical") or k in WHEELS:
            s[k] = v[:3]
        else:
            s[k] = v[0] if isinstance(v, list) else v
    if not all(math.isfinite(x) for v in s.values() for x in (v if isinstance(v, list) else [v])):
        raise ValueError("Nonfinite telemetry")
    rw = lc.RUNWAYS[log.get("field", "KCDW")]
    s["along"], s["cross"] = rw.position(s["latitude"], s["longitude"])
    s["agl"] = FT * s["y_agl"]
    s["height"] = FT * s["elevation_m"] - log["runway_ft"] - 4
    s["heading_error"] = wrap_180(rw.heading_true_deg - s["true_psi"])
    if log.get("envelope"):
        lc.measure(rw, s)
    # The local OpenGL vertical is tangent at the scenery origin. At KCDW
    # it differs from the local up vector by ~0.23 degrees on final.
    vertical = s["local_vy"] + (s["local_x"]*s["local_vx"] + s["local_z"]*s["local_vz"])/6371000
    s["gamma"] = math.degrees(math.atan2(vertical, max(1., s["groundspeed"])))
    s["fpm"] = 60 * FT * vertical
    log[phase].append(s)
    return s


def pressure_rate(flaps, profile):
    """Fixed test-pilot pedal ramp in fractions of full travel per second."""
    if profile not in ("standard", "gradual"):
        raise ValueError(f"Unknown brake profile {profile}")
    return .8 if profile == "gradual" and flaps == 100 else 1.5


class Pilot:
    def __init__(self, brake_limit=BRAKE_LIMIT, progressive=False, speed=78., maximum=False,
                 roundout_ft=50., pressure_rate=1.5, crosswind=False):
        self.wind = lc.Crosswind() if crosswind else None
        self.brake_limit = brake_limit
        self.pressure_rate = pressure_rate
        self.progressive = progressive
        self.speed = speed
        self.roundout_ft = roundout_ft
        # POH 4-22 maximum brake effectiveness: flaps up, yoke full aft,
        # maximum braking without skidding.
        self.maximum = maximum
        self.nose = None
        self.squeeze = None
        self.elevator = .07
        self.power = .39
        self.roll_bias = 0.
        self.reduce = None
        self.brake = 0.
        self.contact = None

    def step(self, s, dt):
        # Fly a line through 50 ft over the displaced threshold, initially
        # using runway elevation to avoid chasing irregular approach terrain.
        h = s["height"]
        if s["along"] > -350:
            mix = limit(1+s["along"]/350, 0, 1)
            h += mix * (s["agl"] - h)
        if h <= 50 and s["along"] > -550 and self.reduce is None:
            self.reduce = s["throttle"]
            self.roundout = s["time"]
        if any(s["gear"][1:]) and self.contact is None:
            self.contact = s["time"]
        heading = s["heading_error"] - limit(.085*s["cross"], -9, 9)
        if self.wind and self.contact is None:
            bank_cmd, yaw = self.wind.approach(s, dt, h, heading)
        else:
            bank_cmd = limit(1.65 * heading, -12, 12)
            yaw = limit(-.026*s["beta"] - .012*s["R"] + .009*heading, -.25, .25)
        bank_error = bank_cmd - s["bank"]
        self.roll_bias = limit(self.roll_bias + .006*bank_error*dt, -.15, .15)
        roll = limit(self.roll_bias + .033*bank_error - .008*s["P"], -.35, .35)
        if self.contact is None:
            err = 50 - s["along"]*SLOPE - h
            gamma = limit(-3 + .065*err, -7, 1.5)
            if self.reduce is None:
                speed_err = self.speed - (s["kias"] if s["time"] > 4 else s["groundspeed"]/t.MPS)
                self.power = limit(self.power + .009*speed_err*dt, .1, .75)
                throttle = limit(self.power + .048*speed_err, .08, .8)
            else:
                throttle = self.reduce * limit(1 - (s["time"]-self.roundout)/7, 0., 1.)
                # Power always starts coming out at 50 ft. Scale only the
                # pitch cue, retaining the original profile at 50 ft.
                gamma = -limit(.05 + .056*h*(50./self.roundout_ft), .15, 3.)
            gamma_err = gamma - s["gamma"]
            gain = .042 if self.reduce is None else .078
            self.elevator = limit(self.elevator + gain*gamma_err*dt, -.35, .5)
            pitch = self.elevator + .063*gamma_err - .016*s["Q"]
            if self.reduce is not None:
                # Anticipate diminishing propwash and the associated nose-down
                # tendency. Keep the stick aft as airspeed decays in the flare.
                pitch += .13*(1-throttle/max(.01, self.reduce)) + .013*max(0, self.speed-s["kias"])
                if h < 9:
                    pitch += .04*max(0., 2-s["pitch"])*limit((9-h)/7, 0., 1.)
            pitch = limit(pitch, -.45, .9)
            if s["pitch"] > 8:
                pitch -= .1*(s["pitch"]-8)
            s["target_gamma"] = gamma
            return (limit(pitch, -.5, .9), roll, yaw, throttle, 0., 0.)
        elapsed = s["time"] - self.contact
        pitch = limit((self.elevator+.18)*max(0, 1-elapsed/2.5) - .012*s["Q"], -.15, .45)
        yaw = limit(.042*heading - .026*s["R"], -.5, .5)
        if self.maximum:
            # Lower the nose, then hold the yoke aft and brake as hard as the
            # tires allow. Release at 1.8/s while either main tire skids.
            if self.nose is None and all(s["gear"]) and elapsed > .25:
                self.nose = s["time"]
            if self.nose is not None:
                pitch = limit((s["time"]-self.nose)/1.5, 0., 1.)
                rate = -1.8 if max(s["skid"][1:]) > .18 else self.pressure_rate
                self.brake = limit(self.brake + dt*rate, 0., self.brake_limit)
        elif self.progressive:
            # Time-based squeeze only. Steering uses differential pressure
            # within the available pedal demand. Ease off if the tires skid.
            if not all(s["gear"]) or elapsed <= .25:
                self.squeeze, self.brake = None, 0.
            else:
                if self.squeeze is None:
                    self.squeeze = s["time"]
                u = limit((s["time"]-self.squeeze)/SQUEEZE_SEC, 0., 1.)
                target = self.brake_limit*u*u*(3-2*u)
                rate = -1.8 if max(s["skid"][1:]) > .18 else .7
                self.brake = limit(self.brake + dt*rate, 0., target)
        elif all(s["gear"]) and elapsed > .25:
            ramp = -1.8 if max(s["skid"][1:]) > .18 else .35
            self.brake = limit(self.brake + dt*ramp, .0, self.brake_limit)
        diff = limit(.012*heading - .01*s["R"], -.12, .12)
        if self.progressive:
            diff = limit(diff, -self.brake, self.brake)
        roll = self.wind.rollout(s) if self.wind else 0.
        return pitch, roll, yaw, 0., limit(self.brake-diff, 0, 1), limit(self.brake+diff, 0, 1)


def crossing(a, b, key, value):
    fraction = (value - a[key]) / (b[key] - a[key])
    if not 0 <= fraction <= 1:
        raise RuntimeError("Event not bracketed")
    return {k: v + fraction*(b[k]-v) for k, v in a.items()
            if isinstance(v, (int, float)) and k in b}


def brake_report(log):
    """Common ground-speed intervals for old and current traces. No POH lookup."""
    td = log["touchdown"]
    rows = []
    for p in log["trace"]:
        if p["time"] < td["time"] or (rows and p["time"] <= rows[-1]["time"]):
            continue
        s = dict(time=p["time"], along=p["along"], groundspeed=p["groundspeed"],
                 pedal=(p["left"]+p["right"])/2, skid=max(p["skid"][1:3]))
        if "command" in p:
            s["command"] = sum(p["command"][-2:])/2
        if all(k in p for k in WHEELS):
            s["tire_brake"] = sum(p["tire_brake"][1:3])/2
            s["skid_mps"] = max(p["skid_mps"][1:3])
            if s["groundspeed"] > 1 and min(p["radius"][1:3]) > 0:
                s["slip"] = 1 - sum(p["omega"][i]*p["radius"][i] for i in (1,2))/(2*s["groundspeed"])
        rows.append(s)

    def at(knots):
        speed = knots*t.MPS
        return next((crossing(a, b, "groundspeed", speed) for a,b in zip(rows,rows[1:])
                     if a["groundspeed"] >= speed > b["groundspeed"]), None)

    def window(hi, lo):
        a, b = at(hi), at(lo)
        if a is None or b is None or b["time"] <= a["time"]:
            return None
        span = [a] + [s for s in rows if a["time"] < s["time"] < b["time"]] + [b]
        if len(span) < 4:
            return None
        dt = b["time"] - a["time"]
        def mean(k):
            if any(k not in s for s in span):
                return None
            return sum((x[k]+y[k])*.5*(y["time"]-x["time"]) for x,y in zip(span,span[1:]))/dt
        return dict(seconds=dt, distance_ft=b["along"]-a["along"], decel_mps2=(hi-lo)*t.MPS/dt,
                    pedal_mean=mean("pedal"), command_mean=mean("command"),
                    tire_brake_mean=mean("tire_brake"), skid_peak=max(p["skid"] for p in span),
                    skid_mps_mean=mean("skid_mps"), wheel_slip_mean=mean("slip"),
                    observations=len(span)-2)

    onset = next((p for p in rows if p["pedal"] >= .95*log["brake_limit"]), None)
    bands = {(str(hi)+"-"+str(lo)): window(hi, lo) for hi, lo in
             ((50,40), (40,30), (30,20), (20,10), (10,5), (50,10))}
    return dict(technique=log.get("technique","standard"), brake_limit=log["brake_limit"],
                touchdown_mps=td["groundspeed"], time_to_95pct_s=onset["time"]-td["time"] if onset else None,
                distance_to_95pct_ft=onset["along"]-td["along"] if onset else None, bands_kt=bands)


def compare(paths):
    """Read saved evidence only. Never pool versions or different pilot techniques."""
    cards, pairs = [], []
    for path in paths:
        data = (path/"landing.json" if path.is_dir() else path).read_bytes()
        log = json.loads(data)
        if log["status"] not in ("within_tolerance_pending_log_review","out_of_tolerance") or (
                log.get("measurement_rejections") or log.get("restore_errors") or log.get("perturbations")
                or log.get("pilot_variant") or log.get("set")):
            raise ValueError(f"Unusable measurement {path}")
        td = log["touchdown"]
        cards.append(dict(path=str(path), sha256=hashlib.sha256(data).hexdigest(),
                          version=log["version"], status=log["status"], comparison=log["comparison"],
                          flaps_pct=log.get("flaps_pct", 100), roundout_ft=log.get("roundout_ft", 50.),
                          pilot_profile=log.get("pilot_profile", "original"),
                          brake_profile=log.get("brake_profile", "standard"),
                          rolling_co=td.get("rolling_co"), min_pitch_deg=td.get("min_pitch_deg"),
                          **brake_report(log)))
    for a,b in combinations(sorted(cards, key=lambda c:c["brake_limit"]), 2):
        step = b["brake_limit"] - a["brake_limit"]
        if (step <= 0 or abs(a["touchdown_mps"]-b["touchdown_mps"]) > .5
                or any(a[k] != b[k] for k in ("version", "technique", "rolling_co", "min_pitch_deg",
                                              "flaps_pct", "roundout_ft", "pilot_profile", "brake_profile"))):
            continue
        changes = {k: b["bands_kt"][k]["decel_mps2"]-v["decel_mps2"] for k,v in a["bands_kt"].items()
                   if v and b["bands_kt"][k]}
        if "50-10" in changes:
            pairs.append(dict(low=a["path"], high=b["path"], pedal_step=step,
                              roll_delta_ft=b["comparison"]["observed"]["roll_ft"]-a["comparison"]["observed"]["roll_ft"],
                              decel_delta_mps2=changes))
    return dict(cards=cards, pairs=pairs)


def score(log):
    trace = log["trace"]
    faults = log["measurement_rejections"] = []
    def event(key, value):
        for i, (a, b) in enumerate(zip(trace, trace[1:])):
            if b["along"] > -600 and min(a[key], b[key]) <= value <= max(a[key], b[key]) and a[key] != b[key]:
                return i, crossing(a, b, key, value)
        raise RuntimeError(f"Missing {key} crossing")
    i, gate = event("agl", 50.)
    _, threshold = event("along", 0.)
    idx = next(j for j, s in enumerate(trace) if any(s["gear"]))
    td, stop = trace[idx], trace[-1]
    log.update(gate=gate, threshold=threshold, touchdown=td, stop=stop)
    if idx <= i or td["gear"][0] and not any(td["gear"][1:]):
        faults.append("Invalid main-wheel arrival")
    flaps = log.get("flaps_pct", 100)
    speed = APPROACH[flaps]
    if abs(gate["kias"]-speed) > 2 or abs(threshold["agl"]-50) > 8 or abs(gate["gamma"]+3) > .55:
        faults.append("50 ft crossing outside speed, path or height tolerance")
    stable = [s for s in trace[:i+1] if gate["time"] - s["time"] <= 8]
    if len(stable) < 25 or gate["time"]-stable[0]["time"] < 7.5 or any(
            abs(s["kias"]-speed) > 3 or abs(s["bank"]) > 4 or abs(s["gamma"]+3) > .8
            or abs(s["cross"]) > 18 or s["throttle"] < .05 for s in stable):
        faults.append("Unstable final")
    if any(not any(s["gear"][1:]) for s in trace[idx:]):
        faults.append("Bounce")
    if td["along"] <= 0 or td["throttle"] > .03 or not 1 <= td["pitch"] <= 9 or trace[idx-1]["fpm"] < -300:
        faults.append("Touchdown energy or attitude")
    if any(abs(s["cross"]) > 30 or s["g"] > 2.2 for s in trace[i:]):
        faults.append("Runway alignment or load")
    if any(s["left"] > .01 or s["right"] > .01 or s["overall_brake"] > .01 or s["valve"]
           for s in trace[i:idx]):
        faults.append("Premature braking")
    if log.get("technique") == "maximum":
        # Maximum braking is limited by tire skid, not by a pedal plateau.
        plateau = [s for s in trace[idx:] if s["groundspeed"] > 5 and (
            (s["left"]+s["right"])/2 >= .95*log["brake_limit"] or max(s["skid"][1:]) > .15)]
    else:
        plateau = [s for s in trace[idx:] if s["groundspeed"] > 5 and
                   abs((s["left"]+s["right"])/2 - log["brake_limit"]) < .01]
    if len(plateau) < 5:
        faults.append("No sustained brake input readback")
    runway = lc.RUNWAYS[log.get("field", "KCDW")]
    if stop["along"] > runway.length_ft or stop["groundspeed"] > .25 or not all(stop["gear"]):
        faults.append("Stop not proven within runway")
    window = trace[max(i-1, 0):]
    log["max_event_interval_s"] = max(b["time"]-a["time"] for a,b in zip(window, window[1:]))
    if log["max_event_interval_s"] > .18:
        faults.append("Insufficient event resolution")
    obs = {"roll_ft": stop["along"]-td["along"], "total_ft": stop["along"]-gate["along"]}
    slope = 100*FT*(stop["elevation_m"]-td["elevation_m"])/max(1., obs["roll_ft"])
    if log.get("envelope"):
        log["comparison"] = dict(observed=obs, slope_pct=slope)
        log["braking"] = brake_report(log)
        log["handling"] = lc.review(log, i, idx, faults)
        log["status"] = "rejected" if faults else "envelope_pending_frame_review"
        print(log["handling"], faults, flush=True)
        return
    expected = targets(td["pa_ft"], td["oat_c"], flaps)
    if abs(slope) > .2:
        faults.append("Runway slope")
    adjustment = expected["roll_ft"] * (-.27 if slope < 0 else -.09) * slope
    adjusted = {k: expected[k] + adjustment for k in ("roll_ft", "total_ft")}
    errors = {k: 100*(v/expected[k]-1) for k,v in obs.items()}
    log["comparison"] = dict(observed=obs, expected=expected, error_pct=errors, limit_pct=LIMITS,
                             contact_resolution_ft=td["along"]-trace[idx-1]["along"], slope_pct=slope,
                             slope_adjusted_ft=adjusted)
    log["braking"] = brake_report(log)
    log["status"] = ("rejected" if faults else "diagnostic_only" if log.get("perturbations")
                     or log.get("set") or log.get("pilot_variant")
                     else "out_of_tolerance" if any(outside(errors[k], v) for k, v in LIMITS.items())
                     else "within_tolerance_pending_log_review")
    print(log["comparison"], faults, flush=True)


def fly(api, log):
    # Independent control writes for one pilot decision can share a frame.
    # Wait for every request before reading again or restoring ownership.
    with ThreadPoolExecutor(max_workers=6) as writes:
        fly_loop(api, log, writes)


def wait_for_load(api, log):
    """Separate the simulator's cached first frame from the flight measurement."""
    startup = log["startup"] = []
    until = time.monotonic() + 8
    while time.monotonic() < until:
        s = read(api, log, "startup")
        if s["paused"] or s["path_override"] or s["servos"] or s["lock"] != 1 or s["toes"] != 1:
            raise RuntimeError("Unexpected control ownership at load")
        if s["time"] > startup[0]["time"]:
            if (abs(s["kg"]-log.get("weight_lb", 3150)*t.KG) > 1.4
                    or not s["match"] or s["version"] != log["version"]):
                raise RuntimeError("Aircraft or mass mismatch after first frame")
            return
        time.sleep(.01)
    raise TimeoutError("No new flight frame after landing load")


def fly_loop(api, log, writes):
    wait_for_load(api, log)
    flaps = log.get("flaps_pct", 100)
    pilot = Pilot(log["brake_limit"], log.get("technique") == "progressive", APPROACH[flaps],
                  log.get("technique") == "maximum", log.get("roundout_ft", 50.),
                  log.get("pedal_rate", 1.5), bool(log.get("crosswind_kt")))
    runway = lc.RUNWAYS[log.get("field", "KCDW")]
    weight = log.get("weight_lb", 3150)
    station = log.get("load", {}).get("fs_in", 146.12)
    max_wind = abs(log.get("crosswind_kt", 0.))*t.MPS*1.3 + .3
    dev = log.get("isa_dev_c", 0.)
    retracted = False
    last, stopped = 0., None
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        s = read(api, log)
        dt = s["time"]-last
        if dt <= 0:
            time.sleep(.01)
            continue
        if int(s["time"]/3) != int(last/3) or not last:
            print(" ".join(f"{k}={s[k]:.2f}" for k in ("time","along","cross","height","agl","kias",
                  "gamma","bank","pitch","pitch_in","throttle","groundspeed")), flush=True)
        if s["paused"] or s["path_override"] or s["servos"] or s["lock"] != 1 or s["toes"] != 1:
            raise RuntimeError("Unexpected control ownership")
        for key, value in log["perturbations"].items():
            if abs(s[key]-value) > .0001:
                raise RuntimeError(f"Lost diagnostic setting {key}")
        if last > 3 and (not s["running"] or not s["active"] or s["version"] != log["version"]
                or not s["match"] or not s["pump"] or s["loss"] > .001
                or abs(EMPTY_FS+s["cg"]/.0254-station) > .2
                or not s["prop_override"] or not s["throttle_override"] or abs(s["kg"]-weight*t.KG) > 1.4
                or s["wind_mps"] > max_wind or abs(s["oat_c"]-(15-.00198*s["pa_ft"])-dev) > 1.5):
            raise RuntimeError("Aircraft, mass or weather mismatch")
        if last > 7 and pilot.contact is None and (abs(s["flaps"]-flaps/100) > .005 or s["mixture"] < .99):
            raise RuntimeError("Flaps or mixture mismatch")
        if abs(s["cross"]) > 150 or abs(s["bank"]) > 20 or abs(s["pitch"]) > 15 or s["along"] > runway.length_ft:
            raise RuntimeError("Outside course or attitude envelope")
        if pilot.contact is None and last > 5 and not 52 < s["kias"] < 105:
            raise RuntimeError("Outside airspeed envelope")
        command = pilot.step(s, min(dt, .15))
        s["command"] = command
        refs = (*c.YOKE.values(), t.THROTTLE, LEFT, RIGHT)
        if pilot.maximum and pilot.nose is not None and not retracted:
            # Write through the warm pool: X-Plane retires the main thread's idle
            # keep-alive connection during the approach and writes are not retried.
            refs, command, retracted = (*refs, c.FLAPS), (*command, 0.), True
        list(writes.map(api.set_dataref, refs, command))
        if all(s["gear"]) and s["groundspeed"] < .25:
            if stopped is None:
                stopped = s["time"]
            elif s["time"]-stopped >= 1.25:
                return
        else:
            stopped = None
        last = s["time"]
        time.sleep(.01)
    raise TimeoutError("Landing or stop timed out")


def run(api, args, log):
    t.load(api, args, log)
    names = [c.LOCK, TOES, *c.FOREIGN, *c.YOKE.values(), *POWER, VALVE, BRAKE, LEFT, RIGHT]
    api.require_datarefs([*log.get("telemetry", telemetry(args.version)).values(), *names])
    before = log["before"] = api.get_batch(names)
    log["pump_before"] = api.get_scalar(REFS["pump"])
    if any(before[k] for k in (c.LOCK, TOES, *c.FOREIGN)) or api.get_scalar(t.REFS["path_override"]):
        raise RuntimeError("Control conflict")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    load = log.get("load", lc.loading(3150, "fwd"))
    for key in ("stations", "fuel"):
        lbs = load[key]
        ref = t.WT + key
        expected = [x*t.KG for x in lbs] + [0.]*(len(api.get_raw(ref))-len(lbs))
        api.set_dataref(ref, expected)
        time.sleep(.5)
        actual = log[key] = api.get_raw(ref)
        if any(abs(a-b) > .1 for a,b in zip(expected, actual, strict=True)):
            raise RuntimeError("Loading readback failed")
    if not api.get_scalar(t.PAUSED):
        raise RuntimeError("Lost load pause")
    settings = log["perturbations"] = {key: value for key, value in (
        ("min_pitch_deg", getattr(args, "fine_stop", None)),
        ("rolling_co", getattr(args, "rolling_co", None))) if value is not None}
    previous = log["settings_before"] = {}
    extra = log["trial_settings"] = {}
    log["set"] = list(getattr(args, "set", None) or [])
    try:
        if log["set"]:
            t.apply_settings(api, args, extra)
        for key, value in settings.items():
            ref = REFS[key]
            old = previous[ref] = api.get_raw(ref)
            api.set_dataref(ref, [value, *old[1:]] if isinstance(old, list) else value)
            observed = api.get_scalar(ref)
            log.setdefault("settings_readback", {})[ref] = observed
            if abs(observed-value) > .0001:
                raise RuntimeError(f"Diagnostic setting not acquired: {key}")
        for lock in (c.LOCK, TOES):
            api.set_dataref(lock, 1)
        api.set_dataref(VALVE, 0)
        for ref in (*c.YOKE.values(), BRAKE, LEFT, RIGHT):
            api.set_dataref(ref, 0.)
        for ref, value in POWER.items():
            api.set_dataref(ref, log.get("flaps_pct", 100)/100 if ref == c.FLAPS else value)
        takeoff.set_pressure(api, log.get("qnh_hpa") or 1013.25)
        t.pause(api, False, 15)
        api.command(PUMP+"_boost", .2)
        fly(api, log)
        if args.version >= 118:
            keys = ("brake_phase", "brake_roll_ft", "brake_decel_mps2", "brake_peak", "brake_skid")
            data = api.get_batch([t.MOD+k for k in keys])
            log["recorder"] = {k: data[t.MOD+k] for k in keys}
        score(log)
    finally:
        errors = log["restore_errors"] = []
        try:
            t.pause(api, True, 5)
        except Exception as exc:
            errors.append(repr(exc))
        try:
            t.restore(api, extra)
        except Exception as exc:
            errors.append(repr(exc))
        for ref, value in previous.items():
            try:
                api.set_dataref(ref, value)
                observed = api.get_raw(ref)
                log.setdefault("settings_after", {})[ref] = observed
                if observed != value:
                    errors.append(f"Failed to restore {ref}")
            except Exception as exc:
                errors.append(repr(exc))
        try:
            api.command(PUMP+("_boost" if log["pump_before"] else "_off"), .2)
            log["pump_after"] = api.get_scalar(REFS["pump"])
            if log["pump_after"] != log["pump_before"]:
                errors.append("Boost pump not restored")
        except Exception as exc:
            errors.append(repr(exc))
        for ref in (*c.YOKE.values(), LEFT, RIGHT, *POWER, VALVE, BRAKE, TOES, c.LOCK):
            try:
                api.set_dataref(ref, before[ref])
            except Exception as exc:
                errors.append(str(exc))
        after = log["after"] = api.get_batch(names)
        if errors or any(abs(after[k]-v) > .01 for k,v in before.items()):
            raise RuntimeError("Verify controls and override restoration")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--port", type=int)
    mode.add_argument("--compare", type=Path, nargs="+", help="Offline landing.json files or run directories")
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--progressive", action="store_true", help="Two-second smooth pedal application")
    parser.add_argument("--brake", type=float, default=BRAKE_LIMIT, help="Mean toe brake limit, 0.05 to 0.85")
    parser.add_argument("--fine-stop", type=float, help="Temporary fine stop in degrees, diagnostics only")
    parser.add_argument("--rolling-co", type=float, help="Temporary rolling friction, diagnostics only")
    parser.add_argument("--offset", type=float, default=0.)
    parser.add_argument("--runway-ft", type=float, default=173.7)
    parser.add_argument("--flaps", type=int, choices=sorted(APPROACH), default=100, help="Approach flap setting")
    parser.add_argument("--brake-profile", choices=("standard", "gradual"), default="standard",
                        help="Gradual slows the scripted pressure rise after a full-flap touchdown")
    parser.add_argument("--maximum", action="store_true",
                        help="POH 4-22 maximum braking: flaps up, yoke aft, brakes to the skid limit")
    parser.add_argument("--pilot", choices=("original", "revised", "later"), default="original",
                        help="Revised and later use identical maximum-braking landing inputs")
    parser.add_argument("--roundout-ft", type=float,
                        help="Diagnostic pitch profile height, 35–50 ft. Power reduction remains at 50 ft.")
    parser.add_argument("--qnh", type=float, help="Altimeter setting, hPa (raises the field pressure altitude)")
    parser.add_argument("--oat", type=float, help="Field temperature, C (default ISA)")
    parser.add_argument("--set", action="append", metavar="DATAREF=VALUE",
                        help="Temporary tunable value as in trial.py, diagnostics only")
    lc.add_arguments(parser)
    args = parser.parse_args()
    if args.compare:
        result = compare(args.compare)
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out/"braking.json").open("x", encoding="utf8") as out:
            json.dump(result, out, indent=2)
        print(len(result["cards"]), "cards", result["pairs"])
        return 0
    if args.fine_stop is not None and not 5 <= args.fine_stop <= 11:
        parser.error("Fine stop must be 5 to 11 degrees")
    if args.rolling_co is not None and not .01 <= args.rolling_co <= .08:
        parser.error("Rolling friction must be .01 to .08")
    if args.brake_profile == "gradual" and (not args.maximum or args.pilot != "later"):
        parser.error("Gradual braking requires --pilot later --maximum")
    if args.pilot in ("revised", "later") and (not args.maximum or args.flaps == 0):
        parser.error("Revised and later landing pilots require --maximum with 50 or 100 percent flaps")
    reference_height = roundout_height(args.pilot, args.flaps)
    if args.roundout_ft is None:
        args.roundout_ft = reference_height
    if not 35 <= args.roundout_ft <= 50:
        parser.error("Roundout height must be 35 to 50 ft")
    if args.maximum:
        if args.progressive:
            parser.error("Choose one braking technique")
        args.brake = 1.
    elif not .05 <= args.brake <= .85:
        parser.error("Choose a brake limit from 0.05 to 0.85")
    if args.qnh is not None and not 800 <= args.qnh <= 1050:
        parser.error("Altimeter setting must be 800 to 1050 hPa")
    args.baseline = False
    lc.configure(parser, args)
    field_pa = (1 - ((args.qnh or 1013.25)/1013.25) ** (1/5.2559))/6.87535e-6 + args.runway_ft
    if args.qnh is not None and args.oat is None:
        args.oat = 15 - .00198*field_pa
    log = dict(request=request(args), version=args.version, runway_ft=args.runway_ft, trace=[],
               flaps_pct=args.flaps, qnh_hpa=args.qnh, requested_oat_c=args.oat,
               pilot_profile=args.pilot, roundout_ft=args.roundout_ft,
               brake_profile=args.brake_profile, pedal_rate=pressure_rate(args.flaps, args.brake_profile),
               pilot_variant=args.roundout_ft != reference_height,
               isa_dev_c=0. if args.oat is None else args.oat - (15 - .00198*field_pa),
               brake_limit=args.brake, technique="maximum" if args.maximum else
               "progressive" if args.progressive else "standard",
               status="setup_failed", script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               started=time.time(), telemetry=telemetry(args.version))
    if args.envelope:
        log.update(envelope=True, field=args.field, weight_lb=args.weight, cg=args.cg,
                   load=lc.loading(args.weight, args.cg), crosswind_kt=args.crosswind_kt,
                   conditions_sha256=hashlib.sha256(Path(lc.__file__).read_bytes()).hexdigest(),
                   telemetry=telemetry(args.version) | lc.REFS)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/"landing.json").open("x", encoding="utf-8") as out:
        try:
            with t.XPlaneApi(args.port, timeout=45, workers=24) as api:
                run(api, args, log)
            if args.envelope:
                log["frame_review"] = landing_contact(log)
            elif args.version >= 135:
                log["frame_review"] = check_recorder(log, "landing", LIMITS["roll_ft"])
        except Exception as exc:
            log["error"] = repr(exc)
            if log["trace"]:
                log["status"] = "rejected"
            raise
        finally:
            log["finished"] = time.time()
            json.dump(log, out, indent=1)
            print(log["status"], flush=True)
    if log.get("frame_review", {}).get("failures"):
        print("Rejected by onboard recorder", log["frame_review"])
        return 2
    return 0 if log["status"] in ("within_tolerance_pending_log_review", "diagnostic_only",
                                   "envelope_pending_frame_review") else 2


if __name__ == "__main__":
    raise SystemExit(main())
