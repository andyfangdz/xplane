"""Idle or windmilling glide observation on a fresh dedicated SR20 G6 flight.

POH 11934-005 Reissue A, pp. 3-8 and 3-16, Fig. 3-1. The ~9:1 reference
assumes power off with a windmilling propeller. Running idle is the default.
Use --windmill for actual simulated mixture cutoff. A single speed cannot
establish maximum L/D. Discard the paused flight after testing.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import time

import controls as c
import trial as t
from release import VERSION

KIAS = 100.
# Card target: speed, flap ratio and scored window. main() sets them from the arguments.
TARGET = dict(kias=KIAS, flaps=0., window=10.)
# Midpoint of accessible full-fuel CG range, with the normal seat arms.
LOADS = {"stations": (335., 295.), "fuel": (168., 168.)}
FS = (2184*141.68 + 335*143.5 + 295*180 + 336*154.9)/3150
SETTINGS = {t.THROTTLE: 0., t.MIXTURE: .8, c.FLAPS: 0., t.REFS["trim"]: .16}
REFS = {k: t.REFS[k] for k in (
    "time", "paused", "servos", "path_override", "running", "rpm", "fuel_kg_s", "blade_deg",
    "shaft_w", "thrust_n", "throttle", "thro_use", "mixture", "prop_override", "throttle_override",
    "tas_mps", "fpm", "pa_ft", "elevation_m", "wind_mps", "kias", "cg_offset_m",
    "kg", "flaps", "bank", "pitch", "beta", "trim")}
REFS.update({k: t.MOD+k for k in ("active", "aircraft_match", "version", "coupled", "throttle_cmd",
                                  "ias_active", "kcas")})
REFS.update({k: t.POS+k for k in ("P", "Q", "groundspeed", "latitude", "longitude",
                                  "local_x", "local_z", "local_vx", "local_vy", "local_vz")})
REFS.update(mixture_engine=t.REFS["mixt"], mixture_override=t.REFS["mixture_override"],
            fuel_flow_override=c.OVERRIDE+"fuel_flow", starter=t.ACT+"starter_hit",
            prop_rad_s="sim/flightmodel2/engines/prop_rotation_speed_rad_sec",
            engine_rad_s="sim/flightmodel2/engines/engine_rotation_speed_rad_sec")
REFS.update(lock=c.LOCK, ias_override=c.OVERRIDE+"ias", pitch_in=c.YOKE["pitch"],
            roll_in=c.YOKE["roll"], yaw_in=c.YOKE["yaw"], g="sim/flightmodel/forces/g_nrml",
            warning="sim/cockpit2/annunciators/stall_warning")
REFS.update({"foreign_"+str(i): name for i, name in enumerate(c.FOREIGN)})


def limit(x, low, high):
    return min(high, max(low, x))


class Pilot:
    """Regulate indicated speed using pilot pitch and keep the wings level."""
    def __init__(self):
        self.pitch = self.roll = 0.
        # The trim stays where the clean glide left it, so flaps need a
        # firm push.
        self.push = .7 if TARGET["flaps"] else .3
        self.bias = -5.
        self.target = None

    def step(self, s, dt):
        # The descent angle is free to settle at the actual drag equilibrium.
        # No height, sink or POH distance target enters the speed loop.
        error = s["kias"] - TARGET["kias"]
        self.bias = limit(self.bias + .060*error*dt, -10., -2.)
        angle = limit(self.bias + .76*error, -12., 2.)
        # The VSI lags the trajectory by over a second on entry. Use the
        # geometric velocity and ease into the descent at 2 deg/s.
        gamma = math.degrees(math.atan2(s["vertical_mps"], s["groundspeed"]))
        if self.target is None:
            self.target = gamma
        self.target += limit(angle-self.target, -2*dt, 2*dt)
        path_error = self.target-gamma
        self.pitch = limit(self.pitch + .010*path_error*dt, -self.push, .4)
        self.roll = limit(self.roll - .009*s["bank"]*dt, -.2, .2)
        return dict(pitch=limit(self.pitch + .036*path_error - .011*s["Q"] - .07*(s["g"]-1), -self.push, .35),
                    roll=limit(self.roll - .048*s["bank"] - .014*s["P"], -.3, .3))


def sample(api, log):
    raw = api.get_batch(REFS.values())
    s = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in REFS.items()}
    s["fs"] = 141.68 + s["cg_offset_m"]/.0254
    s["prop_rpm"] = s["prop_rad_s"]*30/math.pi
    s["engine_rpm"] = s["engine_rad_s"]*30/math.pi
    # Correct the simulator's tangent-plane vertical for distance from
    # scenery origin. The scored altitude loss uses MSL endpoints.
    s["vertical_mps"] = s["local_vy"] + (
        s["local_x"]*s["local_vx"] + s["local_z"]*s["local_vz"])/6371000
    log["trace"].append(s)
    if not all(math.isfinite(v) for v in s.values()):
        raise RuntimeError("Invalid telemetry")
    if (s["paused"] or s["lock"] != 1 or s["servos"] or s["path_override"]
            or s["mixture_override"] or s["fuel_flow_override"] or s["starter"]
            or any(s["foreign_"+str(i)] for i in range(len(c.FOREIGN)))):
        raise RuntimeError("Pilot control ownership lost")
    if abs(s["bank"]) > 18 or abs(s["pitch"]) > 15 or abs(s["fpm"]) > 3000:
        raise RuntimeError("Attitude or sink guard")
    if s["time"] > 2 and (s["warning"] or not TARGET["kias"] - 18 < s["kias"] < TARGET["kias"] + 26
                         or not 3900 < s["pa_ft"] < 6500 or not airframe_ok(s, log["version"], s["time"] > 6)):
        raise RuntimeError("Glide envelope or configuration lost")
    return s


def airframe_ok(s, version, flaps_due=True):
    return (s["version"] == version and s["aircraft_match"] == s["active"] == 1
            and s["ias_override"] == s["ias_active"] == 1
            and abs(s["kg"]-3150*t.KG) < 1.5 and abs(s["fs"]-FS) < .15
            # The flaps take 4 s from up to full: give them 6 s after load.
            and (abs(s["flaps"] - TARGET["flaps"]) < .01 or not flaps_due) and s["wind_mps"] < .3
            and max(abs(s[k]) for k in ("throttle", "throttle_cmd", "thro_use")) < .01)


def configured(s, version, windmill=False):
    # ENGN_running is X-Plane's engine-combustion indication, also read
    # by the plugin (sr20g6-field flight.rs). The ignition key stays in its original position.
    expected = 0 if windmill else 1
    if not (airframe_ok(s, version) and s["running"] == s["coupled"] ==
            s["prop_override"] == s["throttle_override"] == expected):
        return False
    if not windmill:
        return s["rpm"] > 500
    return (max(abs(s["mixture"]), abs(s["mixture_engine"])) < .001
            and abs(s["fuel_kg_s"]) < 1e-7 and min(s["engine_rpm"], s["prop_rpm"]) > 500
            and not s["starter"] and not s["mixture_override"] and not s["fuel_flow_override"])


FRICTION = "sim/aircraft2/engine/engine_friction_ratio"
REFS["drag_ratio"] = FRICTION


def power_ready(api, log, s):
    now, version = s["time"], log["version"]
    if now <= 2:
        return False
    # Nothing counts until the flaps are at the target (4 s from up to full);
    # the steady window therefore starts after them too.
    if abs(s["flaps"] - TARGET["flaps"]) >= .01:
        if now > 6:
            raise RuntimeError("Flaps not at the target")
        return False
    if "cutoff_s" not in log:
        if not configured(s, version):
            raise RuntimeError("Running idle not confirmed")
        if not log.get("windmill"):
            return True
        if now >= 3:
            if s["fuel_kg_s"] <= 0 or s["mixture"] < .5:
                raise RuntimeError("No fueled engine before cutoff")
            log["cutoff_s"] = now
            api.set_dataref(t.MIXTURE, 0.)
        return False
    # The native engine burns residual fuel. Allow for this delay and
    # asynchronous reads before the plugin releases both overrides.
    if not configured(s, version, True):
        if "windmill_s" in log or now-log["cutoff_s"] > 12:
            raise RuntimeError("Unpowered windmilling state absent or lost")
        log.pop("release_candidate_s", None)
        return False
    if log.get("friction") is not None:
        if "friction_applied" not in log:
            if abs(s["drag_ratio"] - 1.) > .0001:
                raise RuntimeError("Unexpected friction owner")
            log["friction_applied"] = s["drag_ratio"]
            api.set_dataref(FRICTION, log["friction"])
            return False
        if abs(s["drag_ratio"]-log["friction"]) > .0001:
            raise RuntimeError("Unexpected friction readback")
    if now-log.setdefault("release_candidate_s", now) >= 1.:
        log.setdefault("windmill_s", now)
        return True
    return False


def stable(s):
    return (abs(s["kias"]-TARGET["kias"]) < .7 and abs(s["bank"]) < 2 and abs(s["beta"]) < 2
            and abs(s["g"]-1) < .04 and abs(s["Q"]) < .5 and s["fpm"] < -200)


def measure(rows, windmill=False):
    """Use horizontal travel over geometric altitude lost, with no POH fit."""
    a, b = rows[0], rows[-1]
    elapsed = b["time"]-a["time"]
    loss = a["elevation_m"]-b["elevation_m"]
    if (elapsed < TARGET["window"] or len(rows) < 4*TARGET["window"] or loss <= 0 or not all(map(stable, rows))
            or abs(b["kias"]-a["kias"]) > .30
            or abs(b["tas_mps"]-a["tas_mps"]) > .30
            or max(s["fpm"] for s in rows) - min(s["fpm"] for s in rows) > 80):
        return None
    # On this XP build "groundspeed" includes the vertical component.
    # Project native velocity onto the local horizontal plane. Retain
    # explicitly horizontal test fixtures without a local velocity vector.
    def horizontal(s):
        if "local_vx" not in s:
            return s["groundspeed"]
        v2 = sum(s[k]**2 for k in ("local_vx", "local_vy", "local_vz"))
        return math.sqrt(max(0., v2-s["vertical_mps"]**2))

    distance = 0.
    for x, y in zip(rows, rows[1:]):
        dt = y["time"]-x["time"]
        if not 0 < dt <= .35:
            return None
        distance += .5*(horizontal(x)+horizontal(y))*dt
    # Cross-check the integrated path against endpoint displacement.
    lat = math.radians(.5*(a["latitude"]+b["latitude"]))
    chord = math.radians(math.hypot(b["latitude"]-a["latitude"],
                                    math.cos(lat)*(b["longitude"]-a["longitude"])))*6371000
    if distance <= 0 or abs(chord/distance-1) > .02:
        return None
    means = {k: fmean(s[k] for s in rows) for k in (
        "kias", "kcas", "tas_mps", "pa_ft", "wind_mps", "fs", "kg", "rpm", "blade_deg",
        "fuel_kg_s", "shaft_w", "thrust_n", "bank", "beta", "fpm", "pitch_in")}
    for key in ("vertical_mps", "engine_rpm", "prop_rpm"):
        if key in a:
            means[key] = fmean(s[key] for s in rows)
    result = dict(start_s=a["time"], end_s=b["time"], seconds=elapsed, samples=len(rows), mean=means,
                  horizontal_m=distance, displacement_m=chord, loss_m=loss, sink_fpm=loss/elapsed/.00508,
                  horizontal_mps=distance/elapsed, vertical_mps=-loss/elapsed,
                  kias_change=b["kias"]-a["kias"])
    if windmill:
        if not all(configured(s, a["version"], True) for s in rows):
            return None
        result.update(windmill_glide_ratio=distance/loss, reference_approx_ratio=9.,
                      minimum_prop_rpm=min(s["prop_rpm"] for s in rows),
                      max_abs_fuel_kg_s=max(abs(s["fuel_kg_s"]) for s in rows))
    else:
        result["idle_glide_ratio"] = distance/loss
    return result


def fly(api, log):
    pilot, window = Pilot(), []
    previous, report = 0., 0.
    deadline = time.monotonic()+120
    while time.monotonic() < deadline:
        time.sleep(.035)
        s = sample(api, log)
        now = s["time"]
        if now > 70 + 2*TARGET["window"]:
            break
        if now < .6 or now <= previous:
            continue
        dt = min(.18, now-previous)
        previous = now
        if now >= report:
            print(*(f"{k}={s[k]:.2f}" for k in ("time", "pa_ft", "kias", "fpm", "bank", "pitch_in", "rpm")),
                  flush=True)
            report = now + 3
        ready = power_ready(api, log, s)
        if ready and now > 8 and stable(s):
            window.append(s)
            while len(window) > 1 and now-window[1]["time"] >= TARGET["window"]:
                window.pop(0)
            result = measure(window, log.get("windmill", False))
            if result:
                log["measurement"] = result
                return
        else:
            window.clear()
        for axis, command in pilot.step(s, dt).items():
            api.set_dataref(c.YOKE[axis], command)
    raise TimeoutError("No continuous ten-second stabilized glide")


def run(api, args, log):
    t.load(api, args, log)
    guards = [c.LOCK, *c.FOREIGN, REFS["mixture_override"], REFS["fuel_flow_override"]]
    names = [*guards, *c.YOKE.values(), *SETTINGS]
    api.require_datarefs([*REFS.values(), *names])
    before = log["before"] = api.get_batch(names)
    if (any(before[r] for r in guards) or api.get_scalar(t.REFS["path_override"])
            or api.get_scalar(t.MOD+"version") != args.version):
        raise RuntimeError("Existing control override or unexpected version")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    for name, weights in LOADS.items():
        ref = t.WT+name
        target = [v*t.KG for v in weights]+[0.]*(len(api.get_raw(ref))-len(weights))
        api.set_dataref(ref, target)
        time.sleep(.35)
        actual = log[name+"_kg"] = api.get_raw(ref)
        if len(actual) != len(target) or any(abs(x-y) > .12 for x, y in zip(actual, target)):
            raise RuntimeError(f"Incorrect {name} loading")
    if not api.get_scalar(t.PAUSED) or api.get_scalar(t.REFS["servos"]):
        raise RuntimeError("Unexpected pause or servo state")
    try:
        api.set_dataref(c.LOCK, 1)
        if api.get_scalar(c.LOCK) != 1:
            raise RuntimeError("Pilot input control unavailable")
        for ref in c.YOKE.values():
            api.set_dataref(ref, 0.)
        for ref, value in SETTINGS.items():
            api.set_dataref(ref, TARGET["flaps"] if ref == c.FLAPS else value)
        t.pause(api, False, 12)
        fly(api, log)
    finally:
        errors = log["restore_errors"] = []
        try:
            t.pause(api, True, 6)
        except Exception as exc:
            errors.append(repr(exc))
        if "friction_applied" in log:
            try:
                current = api.get_scalar(FRICTION)
                if abs(current-log["friction"]) < .0001:
                    api.set_dataref(FRICTION, log["friction_applied"])
                log["friction_after"] = api.get_scalar(FRICTION)
                if abs(log["friction_after"]-log["friction_applied"]) > .0001:
                    raise RuntimeError("Friction restoration mismatch")
            except Exception as exc:
                errors.append(str(exc))
        for ref in (*c.YOKE.values(), *SETTINGS, c.LOCK):
            try:
                if ref in (t.MIXTURE, t.THROTTLE) and "cutoff_s" in log and not api.get_scalar(t.PAUSED):
                    raise RuntimeError("Pause unconfirmed, leaving power at cutoff")
                api.set_dataref(ref, before[ref])
            except Exception as exc:
                errors.append(f"{ref} {exc}")
        after = log["after"] = api.get_batch([t.PAUSED, *names])
        if errors or not after[t.PAUSED] or any(abs(after[r]-v) > .01 for r, v in before.items()):
            raise RuntimeError("Check pause and pilot-control restoration in glide.json")
    if log.get("friction") is not None:
        log["status"] = "diagnostic_only"
        return
    log["status"] = ("windmill" if log.get("windmill") else "idle")+"_observation_pending_log_review"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--windmill", action="store_true", help="Cut mixture after confirming running idle")
    parser.add_argument("--offset", type=float, default=790.)
    parser.add_argument("--friction", type=float, help="Temporary windmilling loss ratio, diagnostic use only")
    parser.add_argument("--kias", type=float, default=KIAS, help="Glide speed, 75 to 110 KIAS")
    parser.add_argument("--flaps", type=int, choices=[0, 50, 100], default=0)
    parser.add_argument("--window", type=float, default=10., help="Scored stable window, 10 to 30 s")
    args = parser.parse_args()
    if not 75 <= args.kias <= 110 or not 10 <= args.window <= 30:
        parser.error("Speed 75 to 110 KIAS, window 10 to 30 s")
    TARGET.update(kias=args.kias, flaps=args.flaps/100, window=args.window)
    if args.friction is not None and (not args.windmill or not .25 <= args.friction <= 1.):
        parser.error("Friction probes require --windmill and a ratio of 0.25 to 1.0")
    args.baseline, args.climbing, args.alt, args.lead = False, False, 6000, 0.
    args.out.mkdir(parents=True, exist_ok=False)
    request = t.request(args, {"ktas": args.kias*1.1})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(status="incomplete", version=args.version, windmill=args.windmill, request=request, sample_refs=REFS,
               friction=args.friction, trace=[], target_kias=args.kias, flaps_pct=args.flaps, window_s=args.window, target_fs=FS, source=__doc__,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"glide.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=15, workers=12) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], log.get("measurement"), args.out)


if __name__ == "__main__":
    main()
