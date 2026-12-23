"""One cold-to-hot systems check in an isolated 1.39 simulator trial.

Normal time, no in-flight reload or position changes. Use the existing
Field takeoff and landing pilots with a test-only native circuit between
them. The pilot and its executable never ship with the aircraft.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import subprocess
import tempfile
import time

import controls
import engine_ground
import landing
import start_card as start
from start_card import require
import takeoff
import trial as t
from release import VERSION


RUST = Path(__file__).resolve().parent / "tests" / "circuit.rs"
AXES = (*controls.YOKE.values(), t.THROTTLE, landing.LEFT, landing.RIGHT)
LOCKS = (controls.LOCK, landing.TOES)
RAMP = "sim/flight_controls/park_brake_release"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Same runway datum as the Field landing card.
RUNWAY_FT = 173.7
LEGS = ("Climb", "Outbound", "Downwind", "Inbound", "Intercept", "Final")


@contextmanager
def native_connector(*, brisk=False, meter=False):
    """The connector can request pilot inputs only. No access to the sim API."""
    with tempfile.TemporaryDirectory(prefix="circuit-") as tmp:
        program = Path(tmp)/"pilot.exe"
        subprocess.run(["rustc", "--edition", "2024", "-D", "warnings", str(RUST), "-o", str(program)],
                       check=True, timeout=60, creationflags=HIDDEN)
        command = [str(program)]
        if brisk or meter:
            command.append("--brisk" if brisk else "--meter")
        with subprocess.Popen(command, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              creationflags=HIDDEN) as proc:
            with ThreadPoolExecutor(max_workers=1) as reader:
                def advance(s):
                    x = [s["time"], s["along"], s["cross"], s["height"], s["groundspeed"] * landing.FT,
                         -s["heading_error"], s["kias"], s["pitch"], s["bank"], s["beta"], s["gamma"],
                         s["P"], s["Q"], s["R"], s["throttle"], s["mixture"], s["shaft_pct"],
                         s["flap_handle"], s["stick_pitch"]]
                    proc.stdin.write(" ".join(map(str, x)) + "\n")
                    proc.stdin.flush()
                    result = reader.submit(proc.stdout.readline).result(timeout=1.).split()
                    require(len(result) == 8 and result[0] in LEGS, "Circuit controller stopped")
                    pilot = [float(v) for v in result[1:]]
                    require(all(-1. <= f <= 1. for f in pilot) and 0 <= pilot[3] <= 1
                            and .75 <= pilot[4] <= 1 and pilot[5] in (0., .5, 1.)
                            and pilot[6] in (0., 1.), "Invalid pilot input")
                    return result[0], pilot
                try:
                    yield advance
                finally:
                    proc.stdin.close()
                    try:
                        proc.wait(timeout=1.)
                    except subprocess.TimeoutExpired:
                        proc.kill()  # Only this child may be terminated.
                        proc.wait()
            require(proc.returncode == 0, "Native circuit guard")


def motion_refs(stationary):
    extra = {k: landing.REFS[k] for k in (
        "latitude", "longitude", "true_psi", "local_vx", "local_vy", "local_vz",
        "y_agl", "elevation_m", "P", "Q", "R", "kias", "pitch", "bank", "beta", "g", "gear_y_n",
        "lock", "toes", "left", "right", "skid", "flaps", "kg", "cg", "wind_mps", "servos")}
    extra.update({k: takeoff.REFS[k] for k in ("psi", "stick_pitch", "stick_roll", "stick_yaw", "trim")})
    extra.update(flap_handle=controls.FLAPS, chocks="sim/flightmodel2/gear/is_chocked",
                 gear_drag_n="sim/flightmodel/forces/faxil_gear", prop_drag_n="sim/flightmodel/forces/faxil_prop")
    extra.update({k: takeoff.REFS[k] for k in ("rolling_co", "thrust_n", "prop_loss_n", "shaft_w")})
    extra.update(alpha=t.REFS["alpha"], warning="sim/cockpit2/annunciators/stall_warning",
                 elevator="sim/flightmodel2/wing/elevator1_deg",
                 pitch_ratio="sim/flightmodel2/controls/pitch_ratio",
                 pitch_aero="sim/flightmodel/forces/M_aero", pitch_prop="sim/flightmodel/forces/M_prop",
                 pitch_total="sim/flightmodel/forces/M_total")
    subset = ("time", "paused", "gear", "brake", "valve", "applied", "groundspeed", "local_x", "local_z",
              "throttle", "mixture", "pump", "rpm", "running", "prop_override", "throttle_override",
              "version", "aircraft_match", "active", "state_ok", "path_override", "coupled", "speed", "rate",
              "replay", "battery", "generators", "avionics", "tanks", "key", "starter", "fouling", "wear",
              "power_loss", "hours", "since_service_h", "oil_qt", "oil_f", "oil_psi", "shaft_pct", "kg_s", "native_kg_s",
              "eis_used_gal", "tank_kg", "fuel_psi", "pa_ft", "map_inhg", "oat_c", "raw_egt_f", "raw_cht_f",
              "egt_cruise_weight", "egt_ground_weight", "ground_map_weight", "m1_volts", "bat1_amps")
    keys = (*subset, *(f"{bank}{n}_f" for bank in ("egt", "cht") for n in range(1, 5)))
    extra["egt_arrival_weight"] = t.MOD+"egt_arrival_weight"
    return extra | {k: stationary[k] for k in keys}


def decode(values, refs):
    s = {}
    for key, ref in refs.items():
        v = values[ref]
        if key in ("raw_egt_f", "raw_cht_f"):
            v = start.measured_probes(v)
        elif key == "elevator":
            require(len(v) >= 10, "Elevator readback")
            v = v[8:10]
        elif key == "tank_kg":
            require(len(v) >= 2, "Fuel tanks")
            s["fuel_pair"] = v[:2]
            v = sum(s["fuel_pair"])
        elif isinstance(v, list):
            v = (v[:3] if key in ("gear", "skid", "chocks") else
                 v[:2] if key in ("battery", "generators") else v[0])
        s[key] = v
    require(all(math.isfinite(z) for v in s.values() for z in (v if isinstance(v, list) else [v])),
            "Nonfinite flight sample")
    s["along"], s["cross"] = landing.RW.position(s["latitude"], s["longitude"])
    s["heading_error"] = landing.wrap_180(landing.RW.heading_true_deg - s["true_psi"])
    s["agl"] = s["y_agl"] * landing.FT
    s["height"] = s["elevation_m"] * landing.FT - RUNWAY_FT - 4.
    up = s["local_vy"] + (s["local_x"]*s["local_vx"] + s["local_z"]*s["local_vz"])/6371000.
    s.update(gamma=math.degrees(math.atan2(up, max(1., s["groundspeed"]))), fpm=up*60*landing.FT,
             gph=s["kg_s"]*3600/(6*t.KG))
    return s


def motion_guard(s):
    require(s["lock"] == s["toes"] == 1 and s["version"] == 139 and not s["paused"]
            and not s["servos"] and not s["path_override"] and s["speed"] == s["rate"] == 1
            and not s["replay"] and s["wind_mps"] < .7, "Pilot, weather or clock changed")
    require(all(s[k] for k in ("running", "active", "coupled", "aircraft_match", "state_ok",
                               "prop_override", "throttle_override", "avionics"))
            and s["key"] == 3 and s["generators"] == s["battery"] == [1, 1]
            and not s["starter"] and s["tanks"] == 1 and s["fuel_psi"] > 5. and s["power_loss"] < .001
            and 24. < s["oil_psi"] < 115. and s["oil_f"] < 235. and 550 < s["rpm"] < 2830.
            and max(s["raw_cht_f"]) < 455. and 3050*t.KG < s["kg"] <= 3151*t.KG,
            "Powerplant, loading or system guard")
    require(abs(s["pitch"]) < 16 and abs(s["bank"]) < 34 and s["kias"] < 165
            and abs(s["fpm"]) < 2200 and s["g"] < 2.3, "Flight envelope")


def taxi_control(s, previous, dt, stop):
    """Advance gradually against static resistance then capture a walking taxi.
    Keep both pedals all the way off until the aircraft starts to move.
    """
    speed = s["groundspeed"]
    rudder = landing.limit(.07*s["heading_error"]-.018*s["cross"]-.03*s["R"], -.35, .35)
    if stop:
        power = 0.
    else:
        rate = landing.limit(.025*(2.65-speed), -.10, .022)
        # End the breakaway ramp once moving. Keep the RPM in the
        # recorded low-speed range instead of accelerating to a run-up.
        # Ease off after breakaway. The first pilot was still carrying
        # the full breakaway setting after reaching taxi speed.
        limit = landing.limit(.275 - .21*(speed-1.5), .165, .275) if speed > .18 else .35
        power = landing.limit(previous + rate * min(dt, .2), 0., limit)
    pedal = .23 if stop else 0.
    steer = stop or abs(s["heading_error"]) > 1.5 or abs(s["cross"]) > 3.5
    diff = landing.limit(.18*rudder, -.05, .05) if steer and speed >= .4 else 0.
    return [0., 0., rudder, power, max(0., pedal-diff), max(0., pedal+diff)]


class Moving:
    def __init__(self, card, writes):
        self.card, self.api, self.log = card, card.api, card.log
        self.writes = writes
        self.refs = self.log["flight_refs"] = motion_refs(card.refs)
        if t.MOD+"egt_climb_weight" in self.api.datarefs:
            for key in ("egt_climb_weight", "cht_climb_lag_f"):
                self.refs[key] = t.MOD+key
        self.flight = self.log["motion"] = []
        self.previous = None
        self.keepalive = -10.

    def sample(self, phase):
        s = decode(self.api.get_batch(self.refs.values()), self.refs)
        s["phase"] = phase
        self.flight.append(s)
        motion_guard(s)
        if self.previous and self.previous["phase"] == phase:
            require(0 <= s["time"] - self.previous["time"] <= .55, "Pilot clock gap")
        if (self.previous is None or phase != self.previous["phase"]
                or int(s["time"]/10) != int(self.previous["time"]/10)):
            print(phase, *(f"{k}={s[k]:.2f}" for k in (
                "time", "along", "cross", "height", "kias", "bank", "pitch", "gamma", "throttle",
                "rpm", "gph", "shaft_pct", "oil_f", "groundspeed")), flush=True)
        self.previous = s
        if s["time"] - self.keepalive > 4.:
            self.keepalive = s["time"]
            require(self.api.get_scalar(t.MOD+"version") == 139, "Trial changed")
        return s

    def send(self, s, axes, *, mixture=None, flaps=None, boost=None):
        require(len(axes) == 6 and all(-1 <= v <= 1 for v in axes)
                and min(axes[3:]) >= 0, "Actuator range")
        s["command"] = axes
        refs, values = list(AXES), list(axes)
        if mixture is not None:
            refs.extend((t.MIXTURE, controls.FLAPS))
            values.extend((mixture, flaps))
            s["engine_request"] = [mixture, flaps, boost]
        list(self.writes.map(self.api.set_dataref, refs, values))
        if boost is not None and bool(boost) != bool(s["pump"]):
            if getattr(self, "boost_requested", None) != boost:
                self.api.command(takeoff.PUMP+("_boost" if boost else "_off"), .15)
                self.boost_requested = boost
                self.changed = s["time"]
            require(s["time"]-self.changed < 2, "Boost readback")

    def release(self):
        self.api.command(RAMP, .2)
        self.api.set_dataref(landing.BRAKE, 0.)
        self.api.set_dataref(landing.VALVE, 0)

    def park(self, phase):
        api = self.api
        # The valve traps the actual pedal pressure. With pilot toe
        # control active a wheel-brake ratio alone can trap the previous
        # light taxi-braking demand. Apply both pedals first, confirm
        # there is no motion, close the valve and then release the toes.
        api.set_dataref(t.THROTTLE, 0.)
        for pedal in (landing.LEFT, landing.RIGHT):
            api.set_dataref(pedal, 1.)
        since = None
        for _ in range(35):
            s = self.sample(phase+"_pedals")
            require(not s["valve"] and s["gear"] == [1, 1, 1] and s["groundspeed"] < .6,
                    "Brake application at rest")
            if s["groundspeed"] < .04 and min(s["left"], s["right"]) > .97:
                since = s["time"] if since is None else since
                if s["time"]-since >= .35:
                    break
            else:
                since = None
            time.sleep(.08)
        else:
            raise RuntimeError("Full pedal pressure not established")
        api.set_dataref(landing.VALVE, 1)
        for _ in range(12):
            s = self.sample(phase+"_valve")
            if s["valve"] and s["applied"] > .97:
                break
            time.sleep(.08)
        else:
            raise RuntimeError("Parking valve did not capture pedal pressure")
        for ref in (*controls.YOKE.values(), landing.LEFT, landing.RIGHT, t.THROTTLE):
            api.set_dataref(ref, 0.)
        for _ in range(28):
            s = self.sample(phase)
            if (s["applied"] > .97 and s["valve"] and s["groundspeed"] < .08
                    and max(s["left"], s["right"]) < .02 and s["gear"] == [1,1,1]):
                self.card.origin = self.card.read(phase+"_park", check=True)
                return
            time.sleep(.08)
        raise RuntimeError("Parking brake not holding")

    def taxi(self):
        first = self.sample("lineup")
        require(abs(first["heading_error"]) < 1. and abs(first["cross"]) < 6. and
                abs(first["along"]) < 250. and abs(first["height"]) < 14. and first["applied"] > .97,
                "Caldwell runway alignment")
        self.card.origin = None
        self.release()
        previous = first
        power = first["throttle"]
        deadline = time.monotonic() + 65
        while time.monotonic() < deadline:
            s = self.sample("taxi")
            feet = s["along"] - first["along"]
            require(-3 <= feet < 260 and abs(s["cross"]) < 12 and abs(s["heading_error"]) < 9
                    and s["gear"] == [1,1,1] and s["groundspeed"] < 6.5 and s["rpm"] < 1900
                    and s["shaft_pct"] < 35. and not any(s["chocks"]), "Taxi guard")
            require(s["time"]-first["time"] < 1. or (s["applied"] < .02 and not s["valve"]),
                    "Parking brake not released")
            stop = feet > 106.
            cmd = taxi_control(s, power, s["time"] - previous["time"], stop)
            self.send(s, cmd)
            power, previous = cmd[3], s
            if "rolling" not in self.log and s["groundspeed"] > .25:
                self.log["rolling"] = s
                print("rolling", *(f"{k}={s[k]:.3f}" for k in
                      ("time", "throttle", "rpm", "gph", "gear_drag_n", "prop_drag_n")), flush=True)
            if stop and s["groundspeed"] < .12:
                self.log["taxi_ft"] = feet
                self.park("hold")
                return
            time.sleep(.025)
        raise TimeoutError("Taxi stop")

    def launch(self):
        config = takeoff.pilot_settings(3150, "later")
        self.api.set_dataref(controls.FLAPS, .5)
        self.api.set_dataref(t.REFS["trim"], 0.)
        self.card.cmd(takeoff.PUMP+"_boost")
        self.card.wait("takeoff_ready", 10., lambda p, dt: p["pump"] and dt >= 4)
        s = self.sample("brakes")
        require(s["applied"] > .97 and 100 <= s["oil_f"] < 200 and abs(s["flaps"]-.5) < .01
                and s["mixture"] > .99 and abs(s["trim"]) < .01, "Departure configuration")
        self.card.origin = None
        self.api.set_dataref(t.THROTTLE, 1.)
        for _ in range(80):
            s = self.sample("static")
            require(s["groundspeed"] < .4 and s["applied"] > .96 and s["pump"], "Brake hold")
            if s["rpm"] > 2500 and s["shaft_pct"] > 85 and s["gph"] > 14.:
                break
            time.sleep(.08)
        else:
            raise RuntimeError("No stabilized takeoff power")
        self.log["release"] = origin = s
        self.api.set_dataref(controls.YOKE["yaw"], .28)
        self.release()
        rotating = None
        last = origin
        while True:
            s = self.sample("takeoff")
            dt = s["time"] - last["time"]
            if dt <= 0.:
                time.sleep(.01)
                continue
            takeoff.relative(s, origin)
            require(abs(s["cross"]) < 47. and abs(s["error_deg"]) < 13 and s["ft"] < 3600
                    and s["time"]-origin["time"] < 55 and s["kias"] < 107 and s["pump"]
                    and abs(s["flaps"]-.5) < .01 and (s["time"]-origin["time"] < 1. or
                    (s["applied"] < .02 and not s["valve"])), "Takeoff guard")
            if rotating is None and s["kias"] >= config["rotate_kias"]:
                rotating = takeoff.cue_time(last, s, config["rotate_kias"])
            if s["height_ft"] >= 50.:
                require(rotating and sum(s["gear"]) == 0, "No departure")
                self.log["screen"] = s
                return
            cmd = takeoff.pilot(s, rotating, config["climb_pitch"], dt, takeoff.SPEEDS[3150]["crossing"],
                                config["feed"], config["lift"], interpolated=True)
            self.send(s, [*(cmd[k] for k in controls.YOKE), 1., 0., 0.])
            last = s

    def circuit(self, advance):
        last = self.flight[-1]
        deadline = time.monotonic() + 720
        while time.monotonic() < deadline:
            s = self.sample("circuit")
            if s["time"] <= last["time"]:
                time.sleep(.01)
                continue
            require(s["gear"] == [0,0,0] and s["agl"] > 30 and s["applied"] < .02
                    and not s["valve"] and s["along"] > -30000, "Airborne guard")
            leg, command = advance(s)
            s["leg"] = leg
            if leg != last.get("leg"):
                print("leg", leg, round(s["along"]), round(s["cross"]), round(s["height"]), flush=True)
            if leg == "Final":
                require(-17500 < s["along"] < -13000 and s["pump"] and s["mixture"] > .99
                        and 70 < s["kias"] < 94 and s["flaps"] > .99, "Final not established")
                return s
            self.send(s, [*command[:4], 0., 0.], mixture=command[4], flaps=command[5], boost=command[6])
            last = s
            time.sleep(.018)
        raise TimeoutError("No final")

    def land(self, last):
        # Same full-flap speed and seven-second reduction from 50 ft.
        # Use the existing later roundout cue for this diagnostic flight.
        self.log["roundout_ft"] = 40.
        pilot = landing.Pilot(brake_limit=.26, progressive=True, speed=landing.APPROACH[100],
                              roundout_ft=self.log["roundout_ft"])
        pilot.elevator, pilot.power = last["stick_pitch"], last["throttle"]
        stopped = None
        deadline = time.monotonic() + 235
        while time.monotonic() < deadline:
            s = self.sample("landing")
            dt = s["time"]-last["time"]
            if dt <= 0:
                time.sleep(.01)
                continue
            require(abs(s["cross"]) < (140 if s["along"] < -800 else 43) and s["along"] < landing.RW.length_ft
                    and abs(s["bank"]) < 19 and s["flaps"] > .99 and s["mixture"] > .99
                    and s["pump"] and s["kias"] < 103, "Landing guard")
            if pilot.contact is None:
                require(s["kias"] > 52., "Final airspeed")
            self.send(s, pilot.step(s, min(dt, .15)))
            if all(s["gear"]) and s["groundspeed"] < .2:
                stopped = s["time"] if stopped is None else stopped
                if s["time"]-stopped >= 1.25:
                    self.log["stop"] = s
                    self.park("parked")
                    return
            else:
                stopped = None
            last = s
            time.sleep(.01)
        raise TimeoutError("No landing stop")


def prepare(api, card):
    refs = (*LOCKS, *controls.FOREIGN, *AXES, controls.FLAPS, t.REFS["trim"], landing.BRAKE, landing.VALVE)
    api.require_datarefs([*refs, *motion_refs(card.refs).values()])
    require(RAMP in api.commands and api.get_scalar(t.PAUSED) == 1, "Cold ramp setup")
    initial = card.log["controls_before"] = api.get_batch(refs)
    require(not any(initial[k] for k in (*LOCKS, *controls.FOREIGN)), "Controller conflict")
    for key, lbs in takeoff.LOADINGS[3150].items():
        ref = t.WT + key
        target = [mass*t.KG for mass in lbs] + [0.]*(len(api.get_raw(ref))-len(lbs))
        api.set_dataref(ref, target)
        time.sleep(.4)
        actual = card.log[key+"_kg"] = api.get_raw(ref)
        require(len(actual) == len(target) and all(abs(x-y) < .12 for x,y in zip(actual, target)),
                "Initial loading mismatch")


def exercise(api, card, advance, seconds):
    card.preflight()
    card.start()
    log = card.log
    log["cold_fire"] = log["fired"]
    require(log["starter_seen"] and log["prime_elapsed_sec"] > 3, "No cold crank")
    card.hold("before_taxi", 25., target=1000)
    require(not any(api.get_batch([*LOCKS, *controls.FOREIGN]).values()), "Controller conflict")
    for ref in LOCKS:
        api.set_dataref(ref, 1)
        log["owned"].append(ref)
        require(api.get_scalar(ref) == 1, "Pilot override")
    for ref in (*controls.YOKE.values(), landing.LEFT, landing.RIGHT, controls.FLAPS, t.REFS["trim"]):
        api.set_dataref(ref, 0.)
    with ThreadPoolExecutor(max_workers=6) as writes:
        moving = Moving(card, writes)
        moving.taxi()
    card.set_rpm(1200)
    card.hold("oil_warmup", 15., target=1200, until=lambda p: p["oil_f"] >= 100., timeout=485., interval=.3)
    runup = card.ignition_check("runup")
    log["predeparture_idle"] = log["idle"]
    require(runup["passes"] and log["idle"]["stable"], "Predeparture ignition or idle check")
    with ThreadPoolExecutor(max_workers=8) as writes:
        moving.writes = writes
        moving.launch()
        established = moving.circuit(advance)
        moving.land(established)
    api.set_dataref(controls.FLAPS, 0.)
    card.cmd(takeoff.PUMP+"_off")
    card.wait("after_landing", 12., lambda p, dt: not p["pump"] and dt > 6.)
    card.warm = card.args.warm_restart = True
    card.args.soak_seconds = seconds
    log["cold_initial"] = log["initial"]
    log["cold_prime_sec"] = log["prime_elapsed_sec"]
    card.warm_shutdown()
    card.start()
    card.hold("hot_idle", 40., target=1000)
    card.idle()
    card.shutdown()
    card.wait("coast", 14., lambda p, dt: dt >= 11 and not p["running"], .06)


def release(api, card):
    log = card.log
    errors = log["pilot_restore_errors"] = []
    try:
        card.restore()
    finally:
        for ref in (*controls.YOKE.values(), landing.LEFT, landing.RIGHT, controls.FLAPS,
                    t.REFS["trim"], *reversed(log["owned"])):
            if not log["owned"]:
                break
            try:
                api.set_dataref(ref, log["controls_before"][ref])
            except Exception as exc:
                errors.append(repr(exc))
        if log["owned"]:
            now = log["controls_after"] = api.get_batch([*LOCKS, *controls.FOREIGN, t.PAUSED])
            if now[t.PAUSED] != 1 or any(now[k] for k in (*LOCKS, *controls.FOREIGN)):
                errors.append("Pilot control ownership")
        require(not errors, "Pilot cleanup failed")


def confirm(rows):
    """Read-only condition continuity over both starts and the airborne segment."""
    active = [r for r in rows if r["running"] and not r["starter"]]
    first, end = active[0], active[-1]
    require(all(math.isfinite(r[k]) for r in rows for k in ("time", "oil_qt", "hours", "fouling", "wear")),
            "Invalid condition")
    events = [(a,b) for a,b in zip(rows,rows[1:]) if b["time"] > a["time"]]
    dt = [b["time"]-a["time"] for a,b in events]
    require(len(events) > 60 and max(dt) < 5. and end["time"]-first["time"] > 400.,
            "Condition coverage")
    observed = sum((b["time"]-a["time"])*.5*(a["running"]+b["running"]) for a,b in events)
    seconds = 3600.*(rows[-1]["hours"]-rows[0]["hours"])
    service = 3600.*(rows[-1]["since_service_h"]-rows[0]["since_service_h"])
    require(abs(seconds-service) < .15, "Inspection clock disagreeing with run time")
    require(all(b["hours"] >= a["hours"]-.00001 and b["oil_qt"] <= a["oil_qt"]+.00001
                for a,b in events), "Engine service or condition reset")
    return dict(elapsed_s=rows[-1]["time"]-rows[0]["time"], running_s=observed, recorded_s=seconds,
                service_s=service,
                max_gap_s=max(dt), oil_consumed_qt=rows[0]["oil_qt"]-rows[-1]["oil_qt"],
                deposit_min=min(r["fouling"] for r in rows), deposit_max=max(r["fouling"] for r in rows),
                wear_change=rows[-1]["wear"]-rows[0]["wear"])

def start_evidence(trace, stop_time):
    """Recover each starter pulse from its own samples."""
    starts = [r for i, r in enumerate(trace) if r["running"] and i and not trace[i-1]["running"]]
    require(len(starts) == 2 and starts[0]["time"] < stop_time < starts[1]["time"],
            "Expected two separate ignition events")
    cranks = [r for r in trace if r["phase"] == "crank"]
    cold, warm = ([r for r in cranks if (r["time"] > stop_time) == later] for later in (False, True))
    require(all(any(r["starter"] for r in part) and any(r["running"] for r in part)
                for part in (cold, warm)), "Missing starter or firing on an attempt")
    require(max(r["prime_s"] for r in cold) > 2. and all(r["warm_charge"] == 0. for r in cold)
            and max(r["warm_charge"] for r in warm) > 0.
            and all(r["mixture"] < .01 and r["prime_s"] < .05 for r in warm),
            "Separate cold prime and unprimed restart required")
    return dict(cold_prime=max(r["prime_s"] for r in cold),
                warm_charge=max(r["warm_charge"] for r in warm),
                cold_fire_s=starts[0]["time"], warm_fire_s=starts[1]["time"])


def approach_evidence(rows):
    """Measure both thermal boundaries. Never score a missing transition."""
    rich = [p for p in rows if p["phase"] in ("circuit", "landing")]
    lean = max(i for i, p in enumerate(rich) if p["mixture"] < .85)
    first = next((i for i in range(lean+1, len(rich))
                  if rich[i-1]["map_inhg"] > 18. >= rich[i]["map_inhg"] and rich[i]["kias"] > 95.), None)
    last = next((i for i in range(1, len(rich)) if rich[i]["phase"] == "landing"
                 and rich[i-1]["kias"] > 70. >= rich[i]["kias"]), None)
    require(first and last and rich[last]["time"]-rich[first]["time"] > 90., "Missing arrival")
    cutoff, slow = rich[first]["time"], rich[last]["time"]
    window = [p for p in rich if cutoff-5. <= p["time"] <= slow+22.]
    dt = [b["time"]-a["time"] for a,b in zip(window, window[1:])]
    require(window[0]["time"] < cutoff-4. and window[-1]["time"] > slow+21.
            and min(dt) > 0. and max(dt) < 1., "Arrival clock or coverage")
    steady = [p for p in window if slow-42. <= p["time"] <= slow-23.]
    require(len(steady) >= 19 and all(p["mixture"] > .98 and p["running"] for p in window),
            "No full-rich approach")
    def bank(p, name):
        return fmean(p[f"{name}{i}_f"] for i in range(1, 5))
    changes = [abs(bank(b, "egt")-bank(a, "egt")) for a,b in zip(window, window[1:])]
    # Catch reintroduction of the 92 F jump without treating a longer
    # polling interval as a single physics frame.
    jumps = [step for elapsed,step in zip(dt,changes) if elapsed <= .2]
    require(len(jumps) >= .85*len(dt), "Inadequate sampling at approach")
    return dict(max_step_f=max(changes), max_fast_step_f=max(jumps), max_gap_s=max(dt),
                final_egt_f=fmean(bank(p, "egt") for p in steady),
                final_cht_f=fmean(bank(p, "cht") for p in steady),
                transfer=min(p["egt_arrival_weight"] for p in steady),
                release=rich[-1]["egt_arrival_weight"] == 0. and rich[-1]["egt_ground_weight"] > .99)


def climb_evidence(flow):
    """Require a genuine powered roll and a clean transfer to the cruise probes."""
    zero = flow[0]["time"]
    window = [r for r in flow if 25. <= r["time"]-zero <= 145.]
    require(len(window) >= 400 and window[-1]["time"]-window[0]["time"] > 119.
            and all(b["time"]-a["time"] < .5 for a,b in zip(window,window[1:]))
            and all(r["rpm"] > 2550. and r["map_inhg"] > 24. and r["mixture"] > .98
                    and r["shaft_pct"] > 80. for r in window), "Missing full-power climb history")
    def bank(r, name):
        return fmean(r[f"{name}{i}_f"] for i in range(1, 5))
    released = [r for r in flow if r["mixture"] < .85]
    require(len(released) > 10, "Missing cruise after takeoff")
    increments = [abs(bank(a, "egt")-bank(b, "egt")) for a,b in zip(flow, flow[1:])
                  if b["time"]-zero < 220. and 0. < b["time"]-a["time"] <= .20]
    return dict(max_fast_step_f=max(increments), bank_f=fmean(bank(r, "egt") for r in window),
                head_f=fmean(bank(r, "cht") for r in window),
                active=min(r["egt_climb_weight"] for r in window),
                largest_lag_f=max(r["cht_climb_lag_f"] for r in window),
                released=all(r["egt_climb_weight"] == r["cht_climb_lag_f"] == 0. for r in released[-10:]))


def assess(log):
    m = log["motion"]
    # Use measured clock order within each independent logging stream.
    for seq in (m, log["trace"]):
        require(all(b["time"] >= a["time"] for a,b in zip(seq,seq[1:])), "Clock discontinuity")
    rows = sorted(m+log["trace"], key=lambda p: p["time"])
    state = log["condition"] = confirm(rows)
    legs = list(dict.fromkeys(p["leg"] for p in m if p.get("leg")))
    require(legs == list(LEGS), "Circuit incomplete")
    flight = [p for p in m if p["phase"] in ("takeoff","circuit","landing")]
    # A REST poll can return the same frame twice. The complete trace
    # above must have a nondecreasing clock. Use one sample per instant
    # for integration and preserve all frames for the landing analysis.
    flow = list({p["time"]: p for p in flight}.values())
    log["duplicate_clock_samples"] = len(flight)-len(flow)
    use = log["balance"] = engine_ground.balance(flow)
    final = [p for p in flight if p["phase"] == "landing"]
    td = next(i for i,p in enumerate(final) if any(p["gear"]))
    require(td > 0, "No airborne final")
    touchdown = log["touchdown"] = final[td]
    previous = final[td-1]
    crossed = next(p for p in final if p["along"] >= 0.)
    log["threshold"] = crossed
    log["sink_fpm"] = previous["fpm"]
    log["max_g"] = max(p["g"] for p in final if abs(p["time"]-touchdown["time"]) < .7)
    log["flight_s"] = touchdown["time"]-log["screen"]["time"]
    cruise = [p for p in flight if p.get("leg") == "Downwind" and p["mixture"] < .85]
    require(cruise, "Missing mixture excursion")
    log["lean"] = dict(seconds=cruise[-1]["time"]-cruise[0]["time"],
                       gph=fmean(p["gph"] for p in cruise), power=fmean(p["shaft_pct"] for p in cruise))
    start, end = log["soak_start"], log["warm_stopped"]
    log["starts"] = start_evidence(log["trace"], end["time"])
    sustained = [r for r in log["trace"] if r["phase"] == "hot_idle" and r["time"] > end["time"]]
    require(sustained and sustained[-1]["time"]-sustained[0]["time"] >= 39.
            and all(r["running"] and not r["starter"] and 920 < r["rpm"] < 1080 for r in sustained)
            and log["idle"]["start"] > sustained[-1]["time"]
            and log["predeparture_idle"]["end"] < log["release"]["time"],
            "Missing sustained hot restart and second closed-throttle idle")
    probe = log["approach_thermal"] = approach_evidence(flow)
    log["checks"] = dict(
        probes=probe["transfer"] > .95 and probe["release"] and probe["max_fast_step_f"] < 25.
               and 1240. < probe["final_egt_f"] < 1440. and 275. < probe["final_cht_f"] < 365.,
        runup=log["runup"]["passes"] and log["predeparture_idle"]["stable"],
        runup_response=log["runup"]["response"]["passed"],
        taxi=105 < log["taxi_ft"] < 260,
        climb=all(p["fpm"] > 0. and p["g"] > .78 for p in m if p.get("leg") == "Climb"
                  and p["time"]-log["screen"]["time"] < 12.),
        cruise=log["lean"]["seconds"] > 10 and all(not p["pump"] for p in cruise),
        ground_release=all(p["ground_map_weight"] == p["egt_ground_weight"] == 0
                           for p in flight if p["height"] > 150),
        approach=72 < crossed["kias"] < 85 and 32 < crossed["height"] < 70 and abs(crossed["cross"]) < 24,
        landing=0 < touchdown["along"] < log["stop"]["along"] < landing.RW.length_ft
                and any(touchdown["gear"][1:]) and -320 < previous["fpm"] <= 0
                and log["max_g"] < 1.8 and log["stop"]["groundspeed"] < .25
                and all(any(p["gear"]) for p in final[td:]),
        condition=abs(state["recorded_s"]-state["running_s"]) < 4. and
                  state["oil_consumed_qt"] > .002 and state["wear_change"] < .0001,
        soak=end["time"]-start["time"] >= log["soak_s"] and end["hours"] == start["hours"]
             and end["oil_qt"] == start["oil_qt"] and end["fouling"] == start["fouling"],
        restart=log["starter_seen"] and log["prime_elapsed_sec"] == 0. and
                log["starts"]["warm_charge"] > 0. and log["idle"]["stable"]
                and 700. <= log["idle"]["mean"] <= 750.,
        consumption=engine_ground.balanced(use),
        cleanup=not log["restore_errors"] and not log["pilot_restore_errors"]
                and log["restored"]["parked"] == 1)
    if "egt_climb_weight" in flow[0]:
        high = log["climb_thermal"] = climb_evidence(flow)
        log["checks"]["climb_probes"] = (
            high["active"] > .95 and high["max_fast_step_f"] < 25.
            and 1230. < high["bank_f"] < 1430. and 275. < high["head_f"] < 390.
            and 0. < high["largest_lag_f"] <= 110. and high["released"])
    return all(log["checks"].values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--soak", type=int, choices=(40, 90, 135), default=40)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--brisk", action="store_true", help="Use the original downwind power reduction")
    profile.add_argument("--meter", action="store_true", help="Hold the throttle fixed on early downwind")
    args = parser.parse_args()
    engine_ground.configure(args)
    args.heated_restart = False
    request = takeoff.request(args.acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    log = dict(request=request, version=args.version, soak_s=args.soak, brisk=args.brisk, meter=args.meter,
               status="incomplete", owned=[],
               scripts={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (RUST, Path(__file__), Path(start.__file__), Path(takeoff.__file__),
                                  Path(landing.__file__), Path(engine_ground.__file__))})
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        with native_connector(brisk=args.brisk, meter=args.meter) as advance, t.XPlaneApi(args.port, timeout=25, workers=16) as api:
            t.load(api, args, log)
            card = engine_ground.Card(api, args, log)
            card.refs["since_service_h"] = t.MOD+"since_service_h"
            prepare(api, card)
            try:
                exercise(api, card, advance, args.soak)
            finally:
                release(api, card)
        passed = assess(log)
        log["status"] = "checks_passed_pending_log_review" if passed else "out_of_tolerance"
        print(log["status"], log["checks"], flush=True)
        return 0 if passed else 2
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out/"cycle.json").write_text(json.dumps(log, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    raise SystemExit(main())
