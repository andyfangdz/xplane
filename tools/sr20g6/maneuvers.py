"""Scripted handling cards for the Field Edition: stalls beyond the wings-level
idle case, roll response, steady-heading sideslips, pitch trim changes,
clean power and speed stability, and the go-around.

Simulator use only, in a dedicated Field session. The scripted pilot moves the
yoke, pedals, throttle and flap handle. The driver never writes attitude,
rates, speed or forces. Every card starts a fresh air start at 6,000 ft and leaves the
simulator paused with the original pilot inputs restored. See controls.md.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import time

import controls as c
import stalls
import trial as t
from release import VERSION

REFS = {k: t.REFS[k] for k in ("time", "paused", "servos", "path_override", "running", "rpm",
        "throttle", "tas_mps", "fpm", "pa_ft", "wind_mps", "kg", "cg_offset_m", "flaps", "flap_cd", "flap_cm", "bank",
        "alpha", "pitch", "beta", "hdg", "trim", "prop_override", "throttle_override")}
REFS.update(g="sim/flightmodel/forces/g_nrml", P=t.POS + "P", Q=t.POS + "Q", R=t.POS + "R",
            elevation_m=t.POS + "elevation", warning="sim/cockpit2/annunciators/stall_warning",
            pressure=t.WX + "barometer_current_pas", sound=t.WX + "speed_sound_ms",
            kias="sim/cockpit2/gauges/indicators/airspeed_kts_pilot",
            stalled_el=stalls.ELEMENT + "is_stalled", aoa_el=stalls.ELEMENT + "AOA_deg",
            lock=c.LOCK, active=t.MOD + "active", version=t.MOD + "version",
            elevator=c.YOKE["pitch"], aileron=c.YOKE["roll"], rudder=c.YOKE["yaw"],
            ail_deg=c.WING + "aileron1_deg", elev_deg=c.WING + "elevator1_deg", rud_deg=c.WING + "rudder1_deg")
# Read by the go-around card only: which force turns the nose.
GO_REFS = dict(shaft_w="sim/cockpit2/engine/indicators/power_watts", moment_aero="sim/flightmodel/forces/M_aero",
               moment_prop="sim/flightmodel/forces/M_prop", moment_total="sim/flightmodel/forces/M_total",
               actual_blade=t.REFS["blade_deg"], thrust_n="sim/flightmodel/engine/POINT_thrust",
               rho="sim/weather/rho", **{name: t.MOD+name for name in (
                   "governor_rpm", "blade_deg", "throttle_cmd", "prop_loss_n", "conflict", "coupled")},
               engine_rpm=t.MOD+"rpm")
# Keep the original cards reproducible. At 2,600 lb "mid" repeats
# "fwd" and "aft" represents ballast in the rear row. Use the pair,
# rear and bags entries below for three distinct loads with a pilot.
LOADS = {3150: ({"fwd": [400., 230.], "aft": [230., 400.], "mid": [335., 295.]}, [168., 168.]),
         2600: ({"fwd": [200., 0.], "aft": [0., 200.], "mid": [200., 0.]}, [108., 108.])}
# Idle-stall and flap diagnostics with weight in the front seats. These use real
# station arms. Do not inject a CG or move the empty aircraft datum.
# Each tuple gives front row, rear row, baggage and total fuel in pounds.
LIMIT_LOADS = {
    (2400, "solo"): (144., 0., 0., 72.),
    (2500, "solo"): (172., 0., 0., 144.),
    (2600, "pair"): (340., 0., 0., 76.),
    (2600, "rear"): (170., 170., 0., 76.),
    (2600, "bags"): (170., 0., 130., 116.),
    (2850, "pair"): (330., 0., 0., 336.),
    (2850, "bags"): (195., 205., 120., 146.),
    (3150, "pair"): (440., 190., 0., 336.),
    (3150, "bags"): (350., 150., 130., 336.),
}


def loading(weight, cg):
    if (weight, cg) in LIMIT_LOADS:
        front, rear, bags, fuel = LIMIT_LOADS[weight, cg]
        return [front, rear, bags], [fuel/2, fuel/2]
    stations, tanks = LOADS[weight]
    return stations[cg], tanks


# POH 4-3 normal approach and 5-17 stall speeds frame the entry speeds.
ENTRY = {0: 90., 50: 84., 100: 78.}
ROLL_TIME_LIMIT = {"takeoff": 5., "approach": 4.}  # Historical 14 CFR 23.157(a)(1), (c)(1)
ROLL_CONFIG = {"cruise": dict(flaps=0, kias=120., throttle=.72),
               "takeoff": dict(flaps=50, kias=81., throttle=1.),
               "approach": dict(flaps=100, kias=78., throttle=.30)}


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def wrap(a):
    return (a + 180) % 360 - 180


def poh_stall(flaps, bank, cg="aft"):
    """POH 5-17 power-off stall KIAS and KCAS, 3,150 lb, interpolated in bank."""
    with (t.HERE / "poh/stall.csv").open(encoding="utf-8-sig", newline="") as src:
        rows = [r for r in csv.DictReader(src) if r["cg"] == cg and int(r["flaps_pct"]) == flaps]
    pts = sorted((float(r["bank_deg"]), float(r["kias"]), float(r["kcas"])) for r in rows)
    return dict(kias=t.interpolate([(b, k) for b, k, _ in pts], bank),
                kcas=t.interpolate([(b, k) for b, _, k in pts], bank))


def wing_sample(indices, area, flags, aoa):
    """The six main panels alternate left/right, with ten slots per panel."""
    separated = [i for i in indices if flags[i] > .5]
    left = [i for i in indices if (i // 10) % 2 == 0]
    right = [i for i in indices if (i // 10) % 2 == 1]
    total = sum(area[i] for i in indices)

    def fraction(side):
        return sum(area[i] for i in side if flags[i] > .5) / sum(area[i] for i in side)

    return dict(stalled=sum(area[i] for i in separated) / total,
                stalled_l=fraction(left), stalled_r=fraction(right),
                mean_alpha=sum(aoa[i]*area[i] for i in indices) / total,
                max_alpha=max(aoa[i] for i in indices),
                separated_elements=separated, element_alpha=[aoa[i] for i in indices])

def height_ok(log, sample):
    """Keep the maneuver floor except on the straight, offshore warm comparison."""
    if sample["pa_ft"] >= 2000:
        return True
    args = log.get("args", {})
    if not (log.get("mode") == args.get("mode") == "attitude"
            and args.get("warm_band") is True and args.get("alt") == 1950
            and log.get("version", 0) >= 138 and not args.get("baseline")):
        return False
    start = log.get("request", {}).get("data", {}).get("lle_air_start", {})
    return (start.get("latitude") == 0 and start.get("longitude") == -140
            and sample["pa_ft"] >= 200 and sample["elevation_m"] >= 60.
            and abs(sample["bank"]) <= 15 and sample["fpm"] >= -1500
            and sample["kias"] >= 72 and not sample["warning"])


def read(api, log, phase):
    raw = api.get_batch(list(log["sample_refs"].values()))
    s = {k: raw[v] for k, v in log["sample_refs"].items()}
    if "sim_rate" in s:
        s["wall_s"] = time.perf_counter()
        if s["sim_rate"] != 1 or s["ground_rate"] != 1:
            raise RuntimeError("Unexpected time or distance multiplier")
    flags, aoa = s.pop("stalled_el"), s.pop("aoa_el")
    s["ail_l"], s["ail_r"] = s["ail_deg"][4:6]
    if log.get("args", {}).get("limit_study"):
        s["elev_right_deg"] = s["elev_deg"][9]
    s["elev_deg"], s["rud_deg"] = s["elev_deg"][8], s["rud_deg"][10]
    del s["ail_deg"]
    for k, v in s.items():
        if isinstance(v, list):
            s[k] = v[0]
    s["kcas"] = stalls.kcas(s["tas_mps"], s["pressure"], s["sound"]) if s["sound"] > 0 else 0.
    s["alt_ft"] = s["elevation_m"] / .3048
    if "indices" not in log and s["time"] > .5:
        log["areas"] = api.get_raw(stalls.AREA)
        log["indices"] = stalls.main_wing(log["areas"])
    if "indices" in log:
        idx, area = log["indices"], log["areas"]
        s.update(wing_sample(idx, area, flags, aoa))
        if log.get("args", {}).get("limit_study"):
            if "tail_indices" not in log:
                log["tail_indices"] = stalls.tail_elements(area, idx)
            tail = log["tail_indices"]
            total = sum(area[i] for i in tail)
            s["tail_alpha"] = sum(area[i]*aoa[i] for i in tail) / total
            s["tail_stalled"] = sum(area[i] for i in tail if flags[i] > .5) / total
            if not all(-25.05 <= s[k] <= 15.05 for k in ("elev_deg", "elev_right_deg")):
                raise RuntimeError("Elevator outside physical travel")
    else:
        s["stalled"] = s["stalled_l"] = s["stalled_r"] = 0.
    s["phase"] = phase
    log["trace"].append(s)
    if s["lock"] != 1 or s["servos"] or s["path_override"] or s["paused"]:
        raise RuntimeError("Unexpected control ownership")
    if (abs(s["bank"]) > 80 or abs(s["pitch"]) > 35 or s["fpm"] < -6000 or not height_ok(log, s)
            or s["kias"] > 165 or abs(s["R"]) > 60):
        raise RuntimeError("Flight envelope guard (possible spin or dive)")
    return s


class Loop:
    """Reads the simulator at about 25 Hz and yields (sample, dt)."""
    def __init__(self, api, log, seconds):
        self.api, self.log, self.end = api, log, time.monotonic() + seconds
        self.previous = None
        self.delay = log.get("args", {}).get("sample_delay", .02)

    def next(self, phase):
        while time.monotonic() < self.end:
            time.sleep(self.delay)
            s = read(self.api, self.log, phase)
            if self.previous is None or s["time"] <= self.previous:
                self.previous = s["time"] if self.previous is None else self.previous
                continue
            dt = min(.15, s["time"] - self.previous)
            self.previous = s["time"]
            return s, dt
        raise TimeoutError("Card time limit")


class Pilot:
    """Small loops on the pilot axes only. Pitch follows a normal-load demand,
    as in stalls.py, so the stick integrates g error at a bounded rate."""
    def __init__(self, elevator=0.):
        self.elevator, self.aileron_i, self.throttle_i = elevator, 0., None
        self.kias_dot, self.last_kias = 0., None

    def bank(self, s, target, dt, gain=.035, limit=.6, *, bank_rate=None):
        self.aileron_i = clamp(self.aileron_i + .004*(target - s["bank"])*dt, -.15, .15)
        rate = s["P"] if bank_rate is None else bank_rate
        return clamp(self.aileron_i + gain*(target - s["bank"]) - .012*rate, -limit, limit)

    def g_track(self, s, demand, dt):
        self.elevator = clamp(self.elevator + dt*clamp(1.15*(demand - s["g"]) - .028*s["Q"], -.45, .45), -.8, 1.)
        return self.elevator

    def ref_g(self, s):
        return 1 / max(.5, math.cos(math.radians(s["bank"])))

    def level(self, s, dt, fpm=0.):
        return self.g_track(s, self.ref_g(s) * (1 + clamp(.00032*(fpm - s["fpm"]), -.12, .12)), dt)

    def update_speed(self, s, dt):
        if self.last_kias is not None and dt > 0:
            self.kias_dot += (min(5., max(-5., (s["kias"] - self.last_kias)/dt)) - self.kias_dot)*min(1., dt/.6)
        self.last_kias = s["kias"]

    def climb_speed(self, s, target, dt, *, pitch_rate=None):
        """Hold a steady climb between open-loop inputs. Body normal load in
        a straight climb is less than 1 g. Reduce gain at high dynamic pressure."""
        self.update_speed(s, dt)
        demand = math.cos(math.radians(s["pitch"])) * self.ref_g(s)
        demand += clamp(.024*(s["kias"]-target) + .070*self.kias_dot, -.25, .25)
        gain = .75 * min(1., (95./max(70., s["kias"]))**2)
        rate = gain*(demand-s["g"]) - .02*(s["Q"] if pitch_rate is None else pitch_rate)
        self.elevator = clamp(self.elevator + dt*clamp(rate, -.45, .45), -.8, 1.)
        return self.elevator

    def speed(self, s, target, dt, gain=.05, rate=0., damping=.04, arrest=False):
        """Airspeed by pitch: fast pulls. rate is the wanted change, kt/s (negative slows)."""
        self.update_speed(s, dt)
        extra = clamp(.4*gain*(s["kias"] - target) + damping*(self.kias_dot - rate), -.25, .25)
        if arrest:
            # The first 81 kt target can otherwise command forward stick
            # during a stable 80 kt descent. Ease back as power comes in.
            # Fade the pull as the descent stops or speed margin runs out.
            margin = clamp((s["kias"] - 76.) / 3., 0., 1.)
            sink = max(0., -s["fpm"])
            pull = min(.14, .00032 * sink)
            extra += margin * min(1., sink / 100.) * max(0., pull - extra)
        return self.g_track(s, self.ref_g(s) + extra, dt)

    def power(self, s, target, dt, base=.6):
        if self.throttle_i is None:
            self.throttle_i = base
        err = target - s["kias"]
        self.throttle_i = clamp(self.throttle_i + .012*err*dt, 0., 1.)
        return clamp(self.throttle_i + .03*err, 0., 1.)


def send(api, **axes):
    names = dict(pitch=c.YOKE["pitch"], roll=c.YOKE["roll"], yaw=c.YOKE["yaw"], throttle=t.THROTTLE,
                 flaps=c.FLAPS)
    for axis, value in axes.items():
        api.set_dataref(names[axis], value)


def stabilize(api, log, loop, pilot, kias, bank=0., seconds=4., timeout=40.):
    """Level flight at kias with throttle, wings at bank, coordinated with rudder."""
    good, start = None, None
    while True:
        s, dt = loop.next("entry")
        start = start or s["time"]
        yaw = clamp(-.03*s["beta"], -.3, .3)
        send(api, pitch=pilot.level(s, dt), roll=pilot.bank(s, bank, dt), yaw=yaw,
             throttle=pilot.power(s, kias, dt))
        # The g loop leaves a steady 150-200 fpm descent in a 30 degree bank.
        ok = abs(s["kias"]-kias) < 2 and abs(s["fpm"]) < 300 and abs(s["bank"]-bank) < 2 and abs(s["beta"]) < 2
        good = (good or s["time"]) if ok else None
        if good and s["time"] - good >= seconds:
            log.setdefault("entries", []).append(s)
            return s
        if s["time"] - start > timeout:
            raise RuntimeError("No stable entry")


def settle(loop, api, pilot, kias, seconds=5., timeout=100.):
    """Level flight with the speed, the height and the throttle all at rest, so a
    response measured from here is the aircraft's and not the entry's. The speed
    loop of stabilize() still swings when that function returns."""
    good, start, base, slow, last = None, None, None, 0., None
    while True:
        s, dt = loop.next("settle")
        start = start or s["time"]
        base = s["throttle"] if base is None else base
        if last is not None and dt > 0:
            slow += ((s["kias"] - last)/dt - slow)*min(1., dt/.8)
        last = s["kias"]
        error = kias - s["kias"]
        if abs(error) < 4:
            base = clamp(base + .004*error*dt, 0., 1.)
        throttle = clamp(base + .08*error - .15*slow, 0., 1.)
        send(api, pitch=pilot.level(s, dt), roll=pilot.bank(s, 0., dt), yaw=clamp(-.03*s["beta"], -.3, .3),
             throttle=throttle)
        ok = abs(error) < 1 and abs(slow) < .12 and abs(s["fpm"]) < 60 and abs(s["bank"]) < 1 and abs(s["Q"]) < .3
        good = (good or s["time"]) if ok else None
        if good and s["time"] - good >= seconds:
            return s
        if s["time"] - start > timeout:
            raise RuntimeError("Speed and height did not settle")


def broke(s, ref_g, bank_target):
    return s["stalled"] >= .12 and (s["Q"] < -4 or s["g"] < ref_g - .15
                                    or abs(s["bank"] - bank_target) > 12 or abs(s["P"]) > 20)


def recovery_clear(s):
    return (s["fpm"] > 0 and abs(s["bank"]) < 5 and s["stalled"] < .03 and not s["warning"]
            and s["active"] and s["running"] and s["coupled"] and not s["conflict"]
            and s["throttle"] > .999)


def pullout_limit(log, brk, use_onset):
    """Scripted pilot's pitch relief threshold, applied after the fixed hold."""
    limit = brk["alpha"] - 2.
    if use_onset:
        # A late break can make the original guard higher than the angle at
        # which the wing first separated. Use this flight's own approach.
        onset = next(r for r in log["trace"] if r["phase"] == "approach" and r["stalled"] >= .12)
        limit = min(limit, onset["alpha"] - 1.)
    return limit


def stall_entry_kias(flaps, bank, pull):
    """Match the entry speed in left and right turns."""
    return ENTRY[flaps] + (8 if abs(bank) >= 30 else 0) + (10 if pull else 0)


def at_aft_stop(s):
    return (s["elevator"] >= .999 and s["warning"] and
            all(abs(s[k]+25.) <= .05 for k in ("elev_deg", "elev_right_deg")))


def attitude_rates(s):
    """Bank and pitch rates, deg/s. A steady turn can have nonzero P and Q."""
    phi = math.radians(s["bank"])
    bank = s["P"] + math.tan(math.radians(s["pitch"]))*(s["Q"]*math.sin(phi) + s["R"]*math.cos(phi))
    return bank, s["Q"]*math.cos(phi) - s["R"]*math.sin(phi)


def track_turn(pilot, s, target, dt, limit=.8):
    """Tighter pilot feedback until the break. P alone includes turn kinematics."""
    rate, _ = attitude_rates(s)
    error = target - s["bank"]
    pilot.aileron_i = clamp(pilot.aileron_i + .025*error*dt, -.32, .32)
    roll = clamp(pilot.aileron_i + .15*error - .024*rate, -limit, limit)
    return roll, clamp(-.06*s["beta"], -.4, .4)


def stall(api, log, args):
    loop = Loop(api, log, 150)
    pilot = Pilot(.1)
    entry_kias = stall_entry_kias(args.flaps, args.bank, args.pull)
    stabilize(api, log, loop, pilot, entry_kias, args.bank)
    ref_g = 1 / math.cos(math.radians(args.bank))
    start = None
    warning = brk = stop = None
    send(api, throttle=args.power)
    while brk is None:
        s, dt = loop.next("approach")
        start = start or s
        elapsed = s["time"] - start["time"]
        if elapsed > 70:
            raise RuntimeError("No stall break")
        if args.pull:
            # Accelerated stall: steady pull at a fixed stick rate from the entry trim.
            pitch = clamp(start["elevator"] + args.pull*elapsed, -1., 1.)
        else:
            target = entry_kias - args.rate*elapsed
            pitch = pilot.speed(s, target, dt, rate=-args.rate)
        if args.track_turn:
            roll, yaw = track_turn(pilot, s, args.bank, dt)
        else:
            roll, yaw = pilot.bank(s, args.bank, dt), clamp(-.03*s["beta"], -.3, .3)
        send(api, pitch=pitch, roll=roll, yaw=yaw)
        if s["warning"] and warning is None:
            warning = log["warning"] = s
        if broke(s, ref_g, args.bank) or (pitch >= .999 and elapsed > 3 and s["stalled"] >= .12
                                          and s["fpm"] < -800):
            brk = log["break"] = s
        elif args.limit_study:
            stop = (stop or s) if at_aft_stop(s) else None
            if stop and s["time"] - stop["time"] >= 5.:
                # End the diagnostic pull and recover. Never score this as a break.
                log["at_stop"], log["stop_end"] = stop, s
                brk = s
    # Controls held as at the break, ailerons neutral or a fixed pulse, rudder neutral.
    if args.track_turn:
        # The last approach command otherwise remains through the next sample.
        send(api, pitch=brk["elevator"], roll=0., yaw=0.)
        pilot.aileron_i = 0.
    held = brk["elevator"]
    hold_end = brk["time"] + args.hold
    while True:
        s, dt = loop.next("hold")
        send(api, pitch=held, roll=args.aileron, yaw=0.)
        if s["time"] >= hold_end:
            break
    # POH 4-23 recovery: reduce back pressure, add power, roll wings level coordinated.
    send(api, throttle=1.)
    log["pullout_limit_deg"] = pullout_limit(log, brk, args.onset_recovery and "break" in log)
    unload, recovered, low = None, None, None
    while True:
        s, dt = loop.next("recovery")
        low = s if low is None or s["alt_ft"] < low["alt_ft"] else low
        if unload is None:
            # Release enough back pressure to fly below the stall angle with
            # full power (0.4 of stick re-stalled at full flaps, SR20FE_SQ2).
            pitch = clamp(held - .6, -.4, .2)
            if (s["stalled"] < .03 or s["alpha"] < brk["alpha"] - 4) and s["kias"] > brk["kias"] + 5:
                unload = s
                pilot.elevator = pitch
        else:
            # Pull out at up to 2 g until the descent stops.
            g_goal = clamp(1 + (-s["fpm"])/1500, 1., 2.)
            # Ease off near the stall angle: the g loop alone re-stalled at full
            # power and rolled past 80 degrees (SR20FE_SQ3 air-s-st-f0-pwr).
            ease = .6 if s["alpha"] > log["pullout_limit_deg"] else 0.
            pilot.elevator = clamp(pilot.elevator + (.25*(g_goal - s["g"]) - ease)*dt, -.4, .9)
            pitch = pilot.elevator
            if s["fpm"] > 0:
                recovered = s
                break
        bank = pilot.bank(s, 0., dt, .05)
        send(api, pitch=pitch, roll=bank, yaw=clamp(-.04*s["beta"], -.5, .5))
        if s["time"] - brk["time"] > 30:
            break
    if recovered and args.confirm_recovery:
        # Keep the first positive vertical speed for comparison. Then fly
        # the pitch axis toward the entry speed and verify attached flight.
        pilot = Pilot(recovered["elevator"])
        clear_since = None
        while s["time"] - brk["time"] < 30.:
            send(api, pitch=pilot.climb_speed(s, entry_kias + 5., dt), roll=pilot.bank(s, 0., dt, .05),
                 yaw=clamp(-.04*s["beta"], -.5, .5))
            s, dt = loop.next("recovery")
            low = min(low, s, key=lambda row: row["alt_ft"])
            if recovery_clear(s):
                clear_since = s["time"] if clear_since is None else clear_since
                if s["time"] - clear_since >= 2.:
                    log["confirmed"] = s
                    break
            else:
                clear_since = None
    log["recovered"], log["lowest"], log["unloaded"] = recovered, low, unload
    if "break" in log:
        analyze_stall(log, args)
    else:
        rows = [r for r in log["trace"] if r["phase"] == "approach"]
        log["summary"] = dict(event="elevator_limit", min_kias=min(r["kias"] for r in rows),
                              min_kcas=min(r["kcas"] for r in rows),
                              max_separated=max(r["stalled"] for r in rows),
                              max_tail_separated=max(r["tail_stalled"] for r in rows))
    if recovered is None:
        raise RuntimeError("Recovery not completed")
    if args.confirm_recovery and not log.get("confirmed"):
        raise RuntimeError("No sustained warning-clear recovery")


def analyze_stall(log, args):
    brk, warn = log["break"], log.get("warning")
    hold = [s for s in log["trace"] if s["phase"] == "hold"]
    rec = [s for s in log["trace"] if s["phase"] == "recovery"]
    after = hold + rec[:25]
    # Surface renewed wing separation even when the pullout stays below
    # the original break angle. Ignore residual separation during unloading.
    separation_returned = None
    for s in rec:
        if not log.get("unloaded") or s["time"] < log["unloaded"]["time"]:
            continue
        if s["stalled"] < .03:
            separation_returned = False
        elif separation_returned is False and s["stalled"] >= .12:
            separation_returned = True
            break
    # POH 5-17 is power off. A power-on break has no matching speed target.
    ref = None
    if args.weight == 3150 and args.cg in ("fwd", "aft") and not args.pull and not args.power:
        ref = poh_stall(args.flaps, min(60., abs(args.bank)), args.cg)
    out = dict(
        flaps=args.flaps, bank_deg=args.bank, power=args.power, weight_lb=args.weight, cg=args.cg,
        rate_kt_s=None if args.pull else args.rate, pull_per_s=args.pull, aileron_pulse=args.aileron,
        break_kias=brk["kias"], break_kcas=brk["kcas"], break_g=brk["g"], break_alpha=brk["alpha"],
        break_pitch=brk["pitch"], break_bank=brk["bank"], break_stick=brk["elevator"],
        break_stalled=[brk["stalled_l"], brk["stalled_r"]],
        warning_kias=warn["kias"] if warn else None,
        warning_margin_kias=warn["kias"] - brk["kias"] if warn else None,
        warning_lead_s=brk["time"] - warn["time"] if warn else None,
        # Excursions while the controls are held as at the break.
        hold_s=args.hold, roll_excursion_deg=max((abs(s["bank"] - brk["bank"]) for s in hold), default=0.),
        roll_direction=(max(hold, key=lambda s: abs(s["bank"] - brk["bank"]))["bank"] - brk["bank"]) if hold else 0.,
        yaw_excursion_deg=max((abs(wrap(s["hdg"] - brk["hdg"])) for s in hold), default=0.),
        peak_roll_rate=max((abs(s["P"]) for s in hold), default=0.),
        peak_yaw_rate=max((abs(s["R"]) for s in after), default=0.),
        max_bank_after=max(abs(s["bank"]) for s in after),
        pitch_drop_deg=brk["pitch"] - min(s["pitch"] for s in after),
        altitude_loss_ft=brk["alt_ft"] - log["lowest"]["alt_ft"],
        recovery_s=log["recovered"]["time"] - brk["time"] if log["recovered"] else None,
        warning_at_climb=log["recovered"]["warning"] if log["recovered"] else None,
        separation_at_climb=log["recovered"]["stalled"] if log["recovered"] else None,
        confirmed_s=log["confirmed"]["time"] - brk["time"] if log.get("confirmed") else None,
        separation_returned=separation_returned,
        max_g_recovery=max(s["g"] for s in rec),
        # The stall angle reached again during the pull-out after the first
        # unload (the separation readout lags well below the stall angle).
        secondary_stall=any(s["alpha"] >= brk["alpha"] - 1 for s in rec
                            if log.get("unloaded") and s["time"] > log["unloaded"]["time"]),
        poh=ref, error_kias=brk["kias"] - ref["kias"] if ref else None,
        error_kcas=brk["kcas"] - ref["kcas"] if ref else None)
    if args.aileron:
        roll = [s for s in hold if s["time"] - brk["time"] >= .3]
        out["aileron_roll_rate"] = sum(s["P"] for s in roll) / len(roll) if roll else None
    log["summary"] = out


def steady_turn(s, cfg, side, lever):
    bank_rate, pitch_rate = attitude_rates(s)
    return (abs(s["bank"] - 30.*side) < 1 and abs(s["kias"]-cfg["kias"]) < 1.5
            and abs(s["beta"]) < 2 and abs(bank_rate) < 2 and abs(pitch_rate) < 2
            and abs(s["throttle"] - lever) < .002 and not s["warning"] and s["stalled"] < .03)


def fixed_roll_entry(api, log, loop, pilot, cfg, side, lever):
    """Stabilize in a climb or descent with the lever fixed and speed held by pitch."""
    good = start = None
    send(api, throttle=lever)
    while True:
        s, dt = loop.next("entry")
        start = start or s["time"]
        bank_rate, pitch_rate = attitude_rates(s)
        send(api, pitch=pilot.climb_speed(s, cfg["kias"], dt, pitch_rate=pitch_rate),
             roll=pilot.bank(s, 30.*side, dt, bank_rate=bank_rate), yaw=clamp(-.04*s["beta"], -.4, .4))
        ok = steady_turn(s, cfg, side, lever)
        good = (good or s["time"]) if ok else None
        if good and s["time"] - good >= 3.:
            log.setdefault("entries", []).append(s)
            return
        if s["time"] - start > 60 or abs(s["bank"]) > 50 or abs(s["fpm"]) > 2400:
            raise RuntimeError("Unstable fixed-lever roll entry")


def roll(api, log, args):
    """From a steady 30 degree bank, reverse to 30 degrees the other way."""
    cfg = ROLL_CONFIG[args.config]
    loop = Loop(api, log, 250 if args.center_entry else 150)
    pilot = Pilot(0.)
    lever = args.roll_lever
    if args.center_entry:
        climb = args.config == "takeoff"
        datum = approach(loop, api, pilot, cfg["kias"], None, None if climb else 3., climb, center=True)
        log["trimmed_entry"] = datum
        lever = datum["throttle"]
    results = []
    for side in (-1, 1):
        if lever is None:
            stabilize(api, log, loop, pilot, cfg["kias"], 30. * side, seconds=3.)
        else:
            log["entry_feedback"] = "attitude_rates"
            fixed_roll_entry(api, log, loop, pilot, cfg, side, lever)
        start = None
        while True:
            s, dt = loop.next(f"roll{-side:+d}")
            start = start or s
            rudder = clamp(-.05*s["beta"], -1., 1.) if args.coordinate else 0.
            if lever is not None and (s["warning"] or s["stalled"] >= .12
                    or abs(s["kias"]-cfg["kias"]) > 6 or abs(s["throttle"]-lever) >= .002):
                raise RuntimeError("Lost fixed power, speed or stall margin during reversal")
            pitch = (pilot.level(s, dt) if lever is None else
                     pilot.climb_speed(s, cfg["kias"], dt, pitch_rate=attitude_rates(s)[1]))
            send(api, roll=-side*1., yaw=rudder, pitch=pitch)
            if -side*s["bank"] >= 30:
                break
            if s["time"] - start["time"] > 10:
                raise RuntimeError("Roll reversal not completed in 10 s")
        trace = [x for x in log["trace"] if x["phase"] == f"roll{-side:+d}"]
        # Adverse yaw: sideslip toward the raised wing early in the roll.
        results.append(dict(direction="right" if side < 0 else "left", seconds=s["time"] - start["time"],
                            kias=start["kias"], peak_roll_rate=max(abs(x["P"]) for x in trace),
                            beta_range=[min(x["beta"] for x in trace), max(x["beta"] for x in trace)],
                            adverse_beta=max(side*x["beta"] for x in trace),
                            heading_change=wrap(s["hdg"] - start["hdg"]),
                            limit_s=ROLL_TIME_LIMIT.get(args.config)))
        send(api, roll=0., yaw=0.)
    log["summary"] = dict(config=args.config, coordinate=args.coordinate, results=results)


def slip_without_reversal(steps):
    """14 CFR 23.177: with more rudder, sideslip, bank and aileron all grow (or
    hold) without changing sign. Steps are the steady means at increasing
    rudder; the first is the zero-rudder base. How well the scripted pilot
    held the heading is reported separately (heading_drift)."""
    def same_sign_growing(key, tol):
        values = [s[key] - steps[0][key] for s in steps[1:]]
        signs = {v > 0 for v in values if abs(v) > tol}
        return len(signs) <= 1 and all(abs(b) >= abs(a) - tol for a, b in zip(values, values[1:]))
    return same_sign_growing("beta", .3) and same_sign_growing("bank", .5) and same_sign_growing("aileron", .02)


def slip(api, log, args):
    """Steady-heading sideslips at increasing rudder, fixed power, elevator holding speed."""
    loop = Loop(api, log, 160)
    pilot = Pilot(.1)
    kias = args.kias or ENTRY[args.flaps]
    entry = stabilize(api, log, loop, pilot, kias)
    heading, power = entry["hdg"], entry["throttle"]
    send(api, throttle=power)
    steps = []
    for rudder in (0., .25, .5, .75, 1.):
        settle = None
        rows = []
        while True:
            s, dt = loop.next(f"slip{rudder:.2f}")
            settle = settle or s["time"]
            # Hold heading with bank against the rudder: bank target from heading error.
            bank_goal = clamp(2.0*wrap(heading - s["hdg"]), -30, 30)
            # Full aileron is available: the limit is the aircraft's stop, not the pilot's.
            send(api, yaw=rudder*args.side, roll=pilot.bank(s, bank_goal, dt, .05, 1.), pitch=pilot.speed(s, kias, dt, .1))
            if s["time"] - settle >= 4:
                rows.append(s)
            if s["time"] - settle >= 9:
                break
        mean = {k: sum(r[k] for r in rows)/len(rows) for k in ("bank", "beta", "fpm", "kias", "aileron", "rud_deg", "hdg")}
        mean["rudder"] = rudder*args.side
        mean["heading_error"] = wrap(mean.pop("hdg") - heading)
        steps.append(mean)
    base = steps[0]
    monotonic = slip_without_reversal(steps)
    log["summary"] = dict(flaps=args.flaps, kias=kias, power=power, steps=steps,
                          sink_increase_fpm=base["fpm"] - steps[-1]["fpm"],
                          full_rudder_bank=steps[-1]["bank"], full_rudder_beta=steps[-1]["beta"],
                          full_rudder_aileron=steps[-1]["aileron"], no_reversal=monotonic, heading_drift=max(abs(s["heading_error"]) for s in steps),
                          aileron_margin=1 - max(abs(s["aileron"]) for s in steps))


def fixed_then_held(api, loop, pilot, log, out, name, entry, kias, throttle, fixed_s=2., steady_s=4., timeout=40.):
    """The stick stays where it was for fixed_s after the change starts (the
    pilot's reaction time), then the pilot holds level flight (or kias by
    pitch when kias is given with level=False) until steady for steady_s.
    The summary is written at once, so a later failure keeps it."""
    stick = entry["elevator"]
    fixed, held = [], []
    while True:
        s, dt = loop.next(name)
        elapsed = s["time"] - entry["time"]
        if elapsed < fixed_s:
            pitch = stick
            fixed.append(s)
        else:
            pitch = pilot.speed(s, kias, dt, .1) if name == "goaround" else pilot.level(s, dt)
            held.append(s)
        # After a flap change the pilot holds level flight at the entry speed
        # with the throttle as well (with fixed power the speed decayed into a
        # stall, SR20FE_SQ4 air-h2-trim); the go-around keeps full power.
        power = throttle(s, elapsed) if elapsed < fixed_s or name == "goaround" else pilot.power(s, kias, dt)
        send(api, pitch=pitch, roll=pilot.bank(s, 0., dt), yaw=clamp(-.04*s["beta"], -.4, .4), throttle=power)
        recent = [r for r in held if s["time"] - r["time"] <= steady_s]
        if held and held[-1]["time"] - held[0]["time"] >= steady_s and (
                max(abs(r["kias"] - kias) for r in recent) < 2.5 and max(abs(r["fpm"] - recent[-1]["fpm"]) for r in recent) < 200
                and (name == "goaround" or max(abs(r["fpm"]) for r in recent) < 200)):
            break
        if elapsed > timeout:
            break
    tail = held[-25:] or fixed[-1:]
    out[name] = dict(
        kias=entry["kias"], entry_stick=stick, fixed_s=fixed_s,
        fixed_pitch_change_deg=fixed[-1]["pitch"] - entry["pitch"] if fixed else None,
        fixed_peak_g=max((r["g"] for r in fixed), default=None),
        fixed_peak_Q=max((r["Q"] for r in fixed), key=abs, default=None),
        held_stick=sum(r["elevator"] for r in tail)/len(tail),
        stick_change=sum(r["elevator"] for r in tail)/len(tail) - stick,
        largest_stick=max((r["elevator"] for r in fixed + held), key=lambda v: abs(v - stick)),
        altitude_gained_ft=max(r["alt_ft"] for r in fixed + held) - entry["alt_ft"],
        held_kias=sum(r["kias"] for r in tail)/len(tail), held_fpm=sum(r["fpm"] for r in tail)/len(tail),
        steady=elapsed <= timeout, seconds=s["time"] - entry["time"])
    log["summary"] = out


def trimchange(api, log, args):
    """Pitch response to flap extension and to a go-around: stick fixed for a
    reaction time, then held by the pilot; the stick change is the trim change."""
    loop = Loop(api, log, 200)
    pilot = Pilot(.0)
    out = {}
    for name, flaps_from, flaps_to, kias in (("flaps_0_50", 0., .5, 95.), ("flaps_50_100", .5, 1., 90.)):
        send(api, flaps=flaps_from)
        entry = stabilize(api, log, loop, pilot, kias, seconds=4.)
        power = entry["throttle"]
        pilot.throttle_i = power
        send(api, flaps=flaps_to)
        fixed_then_held(api, loop, pilot, log, out, name, entry, kias, lambda s, e, p=power: p)
    # Go-around: idle 3 degree descent at 78 KIAS, full flaps, then full power over 3 s.
    send(api, flaps=1.)
    start, rows = None, []
    while True:
        s, dt = loop.next("approach")
        start = start or s["time"]
        send(api, throttle=0., pitch=pilot.speed(s, 78., dt, .1), roll=pilot.bank(s, 0., dt),
             yaw=clamp(-.03*s["beta"], -.3, .3))
        rows.append(s)
        steady = [r for r in rows if s["time"] - r["time"] <= 4]
        if s["time"] - start > 12 and max(abs(r["kias"] - 78) for r in steady) < 1.5:
            break
        if s["time"] - start > 45:
            raise RuntimeError("No steady idle approach")
    fixed_then_held(api, loop, pilot, log, out, "goaround", s, 81., lambda s, e: clamp(e / 3., 0., 1.))


def free(api, log, args):
    """The flap test of Kimberlin et al. (JATE 9(2), 2020): trimmed level at the
    starting flaps (clean in the paper), flaps lowered in one movement, then no
    pitch input and fixed power. Ends after --seconds, or earlier at a stall or
    40 degrees of pitch."""
    loop = Loop(api, log, 200)
    pilot = Pilot(.0)
    stabilize(api, log, loop, pilot, args.kias)
    entry = settle(loop, api, pilot, args.kias)
    log["entries"].append(entry)
    send(api, flaps=args.flaps / 100)
    rows = []
    while not rows or rows[-1]["time"] - entry["time"] < args.seconds and rows[-1]["stalled"] < .12 \
            and rows[-1]["pitch"] - entry["pitch"] < 40:
        s, dt = loop.next("free")
        send(api, pitch=entry["elevator"], roll=pilot.bank(s, 0., dt), yaw=clamp(-.04*s["beta"], -.4, .4),
             throttle=entry["throttle"])
        rows.append(s)

    def at(second, key):
        return next((r[key] for r in rows if r["time"] - entry["time"] >= second), None)
    seconds = range(1, int(args.seconds) + 1)
    log["summary"] = dict(
        kias=entry["kias"], entry_stick=entry["elevator"], start_flaps=args.start_flaps, flaps=args.flaps, cg=args.cg,
        pitch_change_deg=[None if (v := at(k, "pitch")) is None else round(v - entry["pitch"], 2) for k in seconds],
        speed_ratio=[None if (v := at(k, "kias")) is None else round(v / entry["kias"], 3) for k in seconds],
        height_change_ft=[None if (v := at(k, "pa_ft")) is None else round(v - entry["pa_ft"]) for k in seconds],
        flaps_at=[at(k, "flaps") for k in seconds], peak_g=max(r["g"] for r in rows),
        peak_Q=max(r["Q"] for r in rows), stalled=max(r["stalled"] for r in rows),
        seconds=rows[-1]["time"] - entry["time"])


def path_angle(s):
    """Air-relative flight path, degrees up. The cards require calm air."""
    return math.degrees(math.asin(clamp(s["fpm"]*.00508/s["tas_mps"], -1., 1.)))


def center_pitch(api, pilot, trim, dt):
    """Move simulated pitch trim at a bounded rate and relax the pilot axis."""
    if abs(pilot.elevator) <= .008:
        return False
    delta = clamp(.65*pilot.elevator, -.07, .07)*dt
    if not -.95 < trim + delta < .95:
        raise RuntimeError("Insufficient simulated trim authority")
    api.set_dataref(t.REFS["trim"], trim + delta)
    pilot.elevator = clamp(pilot.elevator - .65*delta, -.8, 1.)
    return True


def approach(loop, api, pilot, kias, percent, path=None, climb=False, seconds=6., timeout=100., center=False,
             rocker=None):
    """Settle with pitch for speed. Use power for a specified descent,
    or stabilize in a full-throttle half-flap climb before cleaning up."""
    lever, good, start = .35, None, None
    send(api, flaps=.5 if climb else 1.)
    while True:
        s, dt = loop.next("approach")
        start = start or s["time"]
        power = s["shaft_w"]*100/(215*745.7)
        if climb:
            lever = 1.
            ready = s["throttle"] > .999 and s["fpm"] > 0
        elif path is not None:
            # Close the loop on measured vertical speed at the current TAS.
            # Include acceleration so that exchanging speed for height
            # does not wind up the throttle during the initial transition.
            goal = -math.sin(math.radians(path))*s["tas_mps"]/.00508
            err = goal - s["fpm"]
            lever = clamp(lever + .00006*clamp(err - 400*pilot.kias_dot, -500., 500.)*dt, 0., 1.)
            ready = abs(err) < 26
        else:
            lever = clamp(lever + .006*(percent - power)*dt, 0., 1.)
            ready = abs(power - percent) < 1
        pilot.speed(s, kias, dt)
        if center:
            if not s["coupled"] or s["conflict"]:
                raise RuntimeError("Power linkage changed during trim")
            moving = (rocker.update(pilot, s) if rocker is not None else
                      center_pitch(api, pilot, s["trim"], dt))
            ready = ready and not moving and abs(s["elevator"]) < .01 and not s["warning"]
        send(api, pitch=pilot.elevator, roll=pilot.bank(s, 0., dt), yaw=clamp(-.03*s["beta"], -.3, .3),
             throttle=lever)
        ok = (ready and abs(s["kias"] - kias) < .8 and abs(s["g"] - 1) < .04 and abs(s["Q"]) < .6
              and abs(s["flaps"] - (.5 if climb else 1.)) < .005 and abs(s["bank"]) < 2.)
        good = (good or s["time"]) if ok else None
        # A six-second window can end just as the descent drifts out of
        # tolerance. Also require the last reading to be on the requested path.
        if good and s["time"] - good > seconds and (path is None or abs(path_angle(s) + path) < .05):
            return s
        if s["time"] - start > timeout:
            raise RuntimeError("The approach did not settle")


def rpm_response(entry, rows):
    """Contiguous exposure, measured between samples. Include the return
    sample in each interval. A run that ends high is marked unfinished."""
    result = {}
    # POH 2-9 uses disjoint ranges. Crossing their common boundary
    # restarts the timer even if the engine remains above redline.
    for band, inside in (("2710_2730", lambda v: 2710. <= v <= 2730.),
                         ("over_2730", lambda v: v > 2730.)):
        start, longest = None, 0.
        for r in rows:
            high = inside(r["rpm"])
            if high and start is None:
                start = r["time"]
            if start is not None:
                longest = max(longest, r["time"] - start)
                if not high:
                    start = None
        result[f"longest_{band}_s"] = longest
        result[f"ended_{band}"] = start is not None
    # Time after the last out-of-band sample, requiring at least a second
    # of readings in band to distinguish settling from a crossing.
    last = max((i for i, r in enumerate(rows) if abs(r["rpm"]-2700.) > 10.), default=-1)
    if last + 1 < len(rows) and rows[-1]["time"] - rows[last+1]["time"] >= 1.:
        result["settled_2700_s"] = rows[last+1]["time"] - entry["time"]
    else:
        result["settled_2700_s"] = None
    return result


def climb_gate(s, entry):
    """Synthetic obstacle 50 ft above the initial altitude. POH 4-22
    specifies clearance, without prescribing this test obstacle."""
    return (abs(s["flaps"] - .5) <= .005 and s["alt_ft"] >= entry["alt_ft"] + 50.
            and s["kias"] >= 81. and s["fpm"] > 0 and s["throttle"] >= .999)


def height_dip(rows):
    """Greatest drop in geometric height from a preceding high point, ft."""
    peak = rows[0]["alt_ft"]
    dip = 0.
    for r in rows:
        peak = max(peak, r["alt_ft"])
        dip = max(dip, peak-r["alt_ft"])
    return dip


def cleanup_stats(rows):
    """Separate flap travel from the acceleration after actual retraction."""
    done = next(r for r in rows if r["flaps"] <= .005)
    clean = [r for r in rows if r["time"] >= done["time"]]
    if any(r["flaps"] > .005 or r["throttle"] < .999 for r in clean):
        raise RuntimeError("Lost clean full-power configuration")
    if len(clean) < 2:
        raise RuntimeError("No acceleration window")
    start = rows[0]
    down = next((r for r in clean if r["fpm"] < 0), None)
    # Use actual simulator time. A two-second difference rejects frame noise.
    rates = []
    i = 0
    for r in clean:
        while i + 1 < len(clean) and r["time"] - clean[i+1]["time"] >= 2.:
            i += 1
        elapsed = r["time"] - clean[i]["time"]
        if 2. <= elapsed <= 2.3:
            rates.append((r["kias"] - clean[i]["kias"])/elapsed)
    if not rates:
        raise RuntimeError("Insufficient acceleration samples")
    return dict(travel_s=done["time"]-start["time"], travel_dip_ft=height_dip(rows[:len(rows)-len(clean)+1]),
                after_travel_dip_ft=height_dip(clean), after_travel_min_fpm=min(r["fpm"] for r in clean),
                descent_after_travel_s=None if down is None else down["time"]-done["time"],
                max_accel_kt_s=max(rates), final_kias=rows[-1]["kias"],
                cleanup_axis_change=max(abs(r["elevator"]-start["elevator"]) for r in rows))


def climb_reference(seconds, accel):
    """Continuous speed and acceleration references for the optional staged pilot.

    Begin when the flaps physically finish retracting. Ramp the requested rate
    for four seconds at each end. Two half-ramps use one ramp's speed change.
    """
    if not (math.isfinite(seconds) and .3 <= accel <= 1.2):
        raise ValueError("Invalid climb reference")
    ramp = 4.
    coast_end = 15. / accel
    if seconds <= 0:
        return 81., 0.
    if seconds < ramp:
        rate = accel * seconds / ramp
        return 81. + .5 * rate * seconds, rate
    if seconds < coast_end:
        return 81. + accel * (seconds - .5*ramp), accel
    left = max(0., coast_end + ramp - seconds)
    rate = accel * left / ramp
    return 96. - .5 * rate * left, rate


def go(api, log, args, rocker=None):
    """Compare fixed-stick pitch response with a flown two-stage go-around.
    --flaps 100 shows the power alone and --hold-power the flaps alone."""
    loop = Loop(api, log, 200)
    pilot = Pilot(.0)
    stabilize(api, log, loop, pilot, args.kias)
    climb = args.start_flaps == 50
    hold_kias = args.hold_kias
    if getattr(args, "center_entry", False):
        entry = approach(loop, api, pilot, args.kias, args.approach_power, args.path_deg, climb, center=True,
                         rocker=rocker)
        log["trimmed_entry"] = entry
    else:
        entry = approach(loop, api, pilot, args.kias, args.approach_power, args.path_deg, climb)
    log["entries"].append(entry)
    throttle = entry["throttle"] if args.hold_power or args.ramp else 1.
    half, cleanup, retracted = None, None, None
    if args.staged:
        send(api, throttle=throttle)
    else:
        send(api, flaps=args.flaps/100, throttle=throttle)
    arrest = args.staged and args.arrest_sink
    rows = []
    while not rows or rows[-1]["time"] - entry["time"] < args.seconds and rows[-1]["stalled"] < .12:
        s, dt = loop.next("go")
        if args.ramp:
            throttle = entry["throttle"] + (1.-entry["throttle"])*min(1., (s["time"]-entry["time"])/args.ramp)
        pitch = entry["elevator"]
        if hold_kias:
            # Continue the entry pilot on the same target and gains. The
            # default fixed-input run remains a separate comparison.
            pitch = pilot.speed(s, args.kias, dt)
        elif args.staged:
            if half is None and s["throttle"] >= .999:
                half = s
                send(api, flaps=.5)
            elif half and cleanup is None and climb_gate(s, entry):
                cleanup = s
                send(api, flaps=0.)
            # Keep flying the yoke through both transitions. Accelerate
            # gradually after clearing the test obstacle.
            target, rate = 81., 0.
            damping = args.damping if cleanup is not None else .04
            if cleanup is not None:
                if args.smooth_climb:
                    if retracted is None and s["flaps"] <= .005:
                        retracted = s["time"]
                    if retracted is not None:
                        target, rate = climb_reference(s["time"]-retracted, args.accel)
                else:
                    target = min(96., 81. + args.accel*(s["time"]-cleanup["time"]))
            # Once the descent ends, never re-engage during acceleration.
            arrest = arrest and s["fpm"] < 0 and cleanup is None
            s.update(target_kias=target, target_rate_kt_s=rate, damping=damping, arrest_sink=arrest)
            pitch = pilot.speed(s, target, dt, .1, rate=rate, damping=damping, arrest=arrest)
        send(api, pitch=pitch, roll=pilot.bank(s, 0., dt), yaw=clamp(-.04*s["beta"], -.4, .4),
             throttle=throttle)
        rows.append(s)
    marks = [next((r for r in rows if r["time"] - entry["time"] >= k), None) for k in range(1, int(args.seconds) + 1)]
    log["summary"] = dict(
        kias=entry["kias"], entry_stick=entry["elevator"], entry_fpm=entry["fpm"], flaps=args.flaps, cg=args.cg,
        approach_power=entry["shaft_w"]*100/(215*745.7), hold_power=args.hold_power,
        entry_path_deg=path_angle(entry), entry_trim=entry["trim"], start_flaps=entry["flaps"],
        peak_pitch=max(r["pitch"] for r in rows), peak_pitch_change=max(r["pitch"] for r in rows)-entry["pitch"],
        peak_at_s=max(rows, key=lambda r:r["pitch"])["time"]-entry["time"],
        peak_rpm=max(r["rpm"] for r in rows), max_loss_n=max(abs(r["prop_loss_n"]) for r in rows),
        max_wash_nm=max(r.get("wash_nm", 0.) for r in rows), **rpm_response(entry, rows),
        staged=args.staged, lowest_ft=min(r["alt_ft"] for r in rows)-entry["alt_ft"],
        max_stick_change=max(abs(r["elevator"]-entry["elevator"]) for r in rows),
        height_change_ft=[r and round(r["alt_ft"] - entry["alt_ft"], 1) for r in marks],
        pitch_change_deg=[r and round(r["pitch"] - entry["pitch"], 2) for r in marks],
        fpm=[r and round(r["fpm"]) for r in marks], kias_at=[r and round(r["kias"], 1) for r in marks],
        power_pct=[r and round(r["shaft_w"]*100/(215*745.7)) for r in marks], flaps_at=[r and r["flaps"] for r in marks],
        moment_aero=[r and round(r["moment_aero"]) for r in marks],
        moment_prop=[r and round(r["moment_prop"]) for r in marks], entry_moment_prop=round(entry["moment_prop"]),
        stalled=max(r["stalled"] for r in rows), seconds=rows[-1]["time"] - entry["time"])
    if args.staged:
        if not cleanup or rows[-1]["flaps"] > .005:
            raise RuntimeError("Did not complete both stages")
        after = [r for r in rows if r["time"] >= cleanup["time"]]
        initial = [entry, *(r for r in rows if r["time"] <= cleanup["time"])]
        log["summary"].update(first_climb_s=next(r["time"] for r in initial if r["fpm"] >= 0) - entry["time"],
                              initial_min_kias=min(r["kias"] for r in initial),
                              initial_min_ft=min(r["alt_ft"] for r in initial) - entry["alt_ft"],
                              peak_g=max(r["g"] for r in rows))
        log["summary"].update(half_at_s=half["time"]-entry["time"], clean_at_s=cleanup["time"]-entry["time"],
                              cleanup=cleanup_stats(after), clean_kias=cleanup["kias"], clean_min_fpm=min(r["fpm"] for r in after),
                              clean_dip_ft=height_dip(after),
                              clean_height_ft=rows[-1]["alt_ft"]-cleanup["alt_ft"])
    elif hold_kias:
        if (rows[-1]["flaps"] > .005 or rows[-1]["time"] - entry["time"] < args.seconds
                or any(r["throttle"] < .999 or r["warning"] or r["stalled"] >= .12 for r in [entry, *rows])):
            raise RuntimeError("Incomplete speed-hold retraction or loss of full-power flight")
        log["summary"].update(hold_kias=True, min_fpm=min(r["fpm"] for r in rows),
                              max_speed_error=max(abs(r["kias"] - args.kias) for r in rows),
                              cleanup=cleanup_stats([entry, *rows]))
    elif log["summary"]["max_stick_change"] > .002:
        raise RuntimeError("Pitch input moved during fixed-stick card")
    if any(not r["active"] or not r["coupled"] or r["conflict"] or abs(r["trim"]-entry["trim"]) > .001
           or not math.isfinite(r["rpm"])
           for r in [entry, *rows]):
        raise RuntimeError("Power linkage, trim or control ownership changed")


def point_stats(rows):
    """Measured distributions, including the range of each held control."""
    keys = ("kias", "fpm", "kg", "cg_offset_m", "pa_ft", "pitch", "Q", "elevator",
            "elev_deg", "throttle", "trim", "alpha", "rpm", "thrust_n", "g", "bank", "wind_mps")
    stats = {}
    for k in (*keys, "wash_nm") if "wash_nm" in rows[0] else keys:
        values = [r[k] for r in rows]
        if not all(math.isfinite(v) for v in values):
            raise RuntimeError(f"Invalid reading for {k}")
        stats[k] = dict(mean=sum(values)/len(values), low=min(values), high=max(values))
    return stats


def balance_window(rows, args, trim, cg, centered):
    """Require continuous steady, level flight with actual trim held fixed."""
    if len(rows) < 25 or rows[-1]["time"] - rows[0]["time"] < 5.:
        return False
    if any(not 0 < b["time"] - a["time"] <= .25 for a, b in zip(rows, rows[1:])):
        return False
    for r in rows:
        if not (r["active"] and r["running"] and r["version"] == args.version and r["coupled"]
                and not r["conflict"] and not r["warning"] and r["stalled"] < .12
                and abs(r["trim"]-trim) < .002 and abs(r["flaps"]-args.flaps/100) < .005
                and abs(r["kg"]/t.KG-args.weight) < 10 and abs(r["cg_offset_m"]-cg) < .005
                and r["wind_mps"] < .5 and abs(r["Q"]) < .3 and abs(r["bank"]) < 1.
                and abs(r["g"]-1.) < .04 and abs(r["fpm"]) < 50. and abs(r["kias"]-args.kias) < .5
                and (not centered or abs(r["elevator"]) < .012)):
            return False
    return all(max(r[k] for r in rows)-min(r[k] for r in rows) <= width
               for k, width in (("kias", .35), ("throttle", .015), ("rpm", 20.), ("trim", .001)))


def balance(api, log, args):
    """Measure fixed-trim input then transfer the load to trim in the test pilot."""
    loop, pilot = Loop(api, log, 190), Pilot()
    entry = stabilize(api, log, loop, pilot, args.kias, timeout=60.)
    trim, base, last, slow = args.trim, entry["throttle"], entry["kias"], 0.
    out = log["summary"] = {}
    for phase in ("fixed", "centered"):
        window = []
        start = log["trace"][-1]["time"]
        while True:
            s, dt = loop.next(phase)
            if s["time"] - start > 85.:
                raise RuntimeError(f"No steady {phase} trim window")
            if abs(s["trim"]-trim) > .003 or not s["coupled"] or s["conflict"]:
                raise RuntimeError("Trim or power linkage changed")
            # Use the same level-flight power loop for both measurements.
            slow += ((s["kias"] - last)/dt - slow)*min(1., dt/.8)
            last = s["kias"]
            error = args.kias - last
            base = clamp(base + .004*error*dt, 0., 1.)
            lever = clamp(base + .08*error - .15*slow, 0., 1.)
            pilot.level(s, dt*.70)
            if phase == "centered" and abs(pilot.elevator) > .008:
                delta = clamp(.65*pilot.elevator, -.07, .07)*dt
                trim += delta
                if not -.95 < trim < .95:
                    raise RuntimeError("Insufficient simulated trim authority")
                api.set_dataref(t.REFS["trim"], trim)
                pilot.elevator = clamp(pilot.elevator - .65*delta, -.8, 1.)
                window.clear()
            else:
                window.append(s)
            send(api, pitch=pilot.elevator, roll=pilot.bank(s, 0., dt),
                 yaw=clamp(-.03*s["beta"], -.3, .3), throttle=lever)
            while len(window) > 1 and s["time"] - window[1]["time"] >= 5.:
                window.pop(0)
            if balance_window(window, args, trim, entry["cg_offset_m"], phase == "centered"):
                out[phase] = dict(point_stats(window), start=window[0]["time"], end=s["time"], samples=len(window))
                break
    if abs(out["fixed"]["kias"]["mean"] - out["centered"]["kias"]["mean"]) > .4:
        raise RuntimeError("Different steady speeds")


def stick_trend(points):
    """Differences in pilot axis at increasing speed, regardless of test order.
    Flag only separated windows with an aft change over 1% of a half-axis.
    This is a regression screen, not a stick-force or certification test."""
    ordered = sorted(points.values(), key=lambda p: p["kias"]["mean"])
    changes = []
    for low, high in zip(ordered, ordered[1:]):
        a, b = low["elevator"], high["elevator"]
        delta = b["mean"] - a["mean"]
        changes.append(dict(from_kias=low["kias"]["mean"], to_kias=high["kias"]["mean"],
                            delta_stick=delta, delta_ft=high["pa_ft"]["mean"]-low["pa_ft"]["mean"],
                            reversal=delta > .01 and b["low"] > a["high"]))
    return changes


def release_pitch(api, loop, pilot, check, entry, stick, pulse, seconds=18.):
    """One short pitch input then return to the mean stick at 100 KIAS.
    Lateral controls are still coordinated. Never hold speed during release."""
    initial = stick + pulse
    if abs(initial) > 1:
        raise RuntimeError("Pulse would saturate the pitch axis")
    send(api, pitch=initial)
    rows, released = [], None
    while True:
        s, dt = loop.next("pulse" if released is None else "release")
        check(s)
        if s["throttle"] < .999 or abs(s["elevator"]-(initial if released is None else stick)) > .002:
            raise RuntimeError("Input changed during pulse or release")
        if released is None and s["time"]-entry["time"] >= 1.5:
            released = s
        send(api, pitch=initial if released is None else stick, roll=pilot.bank(s, 0., dt),
             yaw=clamp(-.04*s["beta"], -.4, .4), throttle=1.)
        if released is not None:
            rows.append(s)
            if s["time"]-released["time"] >= seconds:
                break
    return dict(stick=stick, pulse_s=released["time"]-entry["time"], released_kias=released["kias"],
                released_time=released["time"], elapsed=s["time"]-released["time"],
                kias=[next(r["kias"] for r in rows if r["time"]-released["time"] >= t) for t in (3, 6, 12, 18)],
                min_kias=min(r["kias"] for r in rows), max_kias=max(r["kias"] for r in rows),
                end_fpm=s["fpm"], end_pitch=s["pitch"])


def stability(api, log, args):
    """Fixed-stick power step, then clean full-lever speed points.
    Positive elevator input is aft. A reversal is a screening result only."""
    release_seconds = getattr(args, "release_seconds", 18.)
    loop = Loop(api, log, 250 + release_seconds - 18.)
    pilot = Pilot()
    stabilize(api, log, loop, pilot, args.kias, timeout=60.)
    # With an aft load the level pilot can take over 100 s to damp out.
    # Allow more entry time without changing the five-second acceptance window.
    entry = settle(loop, api, pilot, args.kias, timeout=160.)
    log["entries"].append(entry)
    out = log["summary"] = dict(points={})
    fixed = []

    def check(s):
        if not (s["version"] == args.version and s["active"] and s["coupled"] and not s["conflict"]
                and abs(s["trim"]-args.trim) < .002 and s["flaps"] < .005 and s["running"]
                and s["wind_mps"] < .5 and abs(s["kg"]/t.KG - args.weight) < 10
                and abs(s["cg_offset_m"]-entry["cg_offset_m"]) < .005):
            raise RuntimeError("Load, trim, weather or power linkage changed")
        if s["warning"] or s["stalled"] >= .12 or abs(s["bank"]) > 10:
            raise RuntimeError("Stall warning, separation or bank limit")

    check(entry)
    lever = entry["throttle"] if args.ramp else 1.
    send(api, pitch=entry["elevator"], throttle=lever)
    while True:
        s, dt = loop.next("power_step")
        check(s)
        if abs(s["elevator"]-entry["elevator"]) > .002 or abs(s["throttle"]-lever) > .001:
            raise RuntimeError("Pitch input or lever changed during power advance")
        if args.ramp:
            elapsed = s["time"] - entry["time"]
            lever = entry["throttle"] + (1.-entry["throttle"])*min(1., elapsed/args.ramp)
        send(api, pitch=entry["elevator"], roll=pilot.bank(s, 0., dt),
             yaw=clamp(-.04*s["beta"], -.4, .4), throttle=lever)
        fixed.append(s)
        if s["time"] - entry["time"] >= 4.:
            break
    out["step"] = dict(pitch_change=s["pitch"]-entry["pitch"], elapsed=s["time"]-entry["time"],
                       peak_rpm=max(r["rpm"] for r in fixed), peak_g=max(r["g"] for r in fixed),
                       peak_Q=max(r["Q"] for r in fixed), kias=s["kias"], fpm=s["fpm"])
    if args.ramp:
        if s["throttle"] < .999:
            raise RuntimeError("Advance did not reach full power")
        out["full_at_s"] = next(r["time"]-entry["time"] for r in fixed if r["throttle"] >= .999)
        return
    pilot.elevator = entry["elevator"]
    targets = (90, 100, 110) if args.interleave else (85, 95, 105, 115)
    if args.pulse is not None:
        targets = (100,)
    for target in reversed(targets) if args.descending else targets:
        start, good, window = s["time"], None, []
        # Starting at 115 takes a larger speed change after the power step.
        timeout = 78. if args.descending and target == 115 else 48.
        while True:
            s, dt = loop.next(f"climb_{target}")
            check(s)
            command = pilot.climb_speed(s, target, dt)
            send(api, pitch=command, roll=pilot.bank(s, 0., dt), yaw=clamp(-.04*s["beta"], -.4, .4), throttle=1.)
            steady = (abs(s["kias"]-target) <= .8 and abs(pilot.kias_dot) < .16 and abs(s["Q"]) < .4
                      and abs(s["bank"]) < 2 and abs(s["g"]-1) < .04 and s["throttle"] > .999
                      and abs(s["rpm"]-2700) < 20)
            if steady:
                good = good or s["time"]
                window.append(s)
                if s["time"] - good >= 3.:
                    point = out["points"][target] = point_stats(window)
                    out["stick_trend"] = stick_trend(out["points"])
                    if args.pulse is not None:
                        out["pulse"] = release_pitch(api, loop, pilot, check, s, point["elevator"]["mean"],
                                                     args.pulse, release_seconds)
                    break
            else:
                good, window = None, []
            if s["time"] - start > timeout:
                raise RuntimeError(f"Climb did not settle at {target} KIAS")


def run(api, args, log, exercise=None):
    """Use the same guarded entry, ownership and cleanup for every airborne exercise."""
    t.load(api, args, log)
    if args.version >= 137:
        # High frame rates can make simulator seconds differ from wall
        # seconds even with both user-selectable multipliers at one.
        log["sample_refs"] = dict(log["sample_refs"], sim_rate="sim/time/sim_speed",
                                  ground_rate="sim/time/ground_speed", actual_rate="sim/time/sim_speed_actual",
                                  period="sim/operation/misc/frame_rate_period")
    api.require_datarefs([*log["sample_refs"].values(), stalls.AREA, *c.FOREIGN, c.FLAPS])
    names = [c.LOCK, *c.FOREIGN, *c.YOKE.values(), t.THROTTLE, t.MIXTURE, t.REFS["trim"], c.FLAPS]
    before = log["before"] = api.get_batch(names)
    if any(before[k] for k in [c.LOCK, *c.FOREIGN]) or api.get_scalar(t.REFS["path_override"]):
        raise RuntimeError("Existing control override")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    stations, fuel = loading(args.weight, args.cg)
    for name, masses in (("stations", stations), ("fuel", fuel)):
        ref = t.WT + name
        count = len(api.get_raw(ref))
        if count < len(masses):
            raise RuntimeError("Missing weight stations")
        wanted = [w * t.KG for w in masses] + [0.] * (count - len(masses))
        api.set_dataref(ref, wanted)
        time.sleep(.4)
        log[name] = api.get_raw(ref)
        if any(not abs(x-y) < .12 for x, y in zip(log[name], wanted, strict=True)):
            raise RuntimeError("Loading did not match "+name)
    if api.get_scalar(t.PAUSED) != 1:
        raise RuntimeError("Pause lost")
    flaps = ROLL_CONFIG[args.config]["flaps"] if args.mode == "roll" else \
        args.start_flaps if args.mode == "free" else 0 if args.mode in ("trim", "go") else args.flaps
    try:
        if args.set:
            t.apply_settings(api, args, log)
        api.set_dataref(c.LOCK, 1)
        for ref in c.YOKE.values():
            api.set_dataref(ref, 0.)
        for ref, value in {t.MIXTURE: .8, t.REFS["trim"]: args.trim, c.FLAPS: flaps/100,
                           t.THROTTLE: .6}.items():
            api.set_dataref(ref, value)
        t.pause(api, False, 15)
        if exercise is None:
            exercise = dict(stall=stall, roll=roll, slip=slip, trim=trimchange, free=free,
                            go=go, stability=stability, balance=balance)[args.mode]
        exercise(api, log, args)
        diagnostic = args.set or getattr(args, "limit_study", False)
        log["status"] = "diagnostic_only" if diagnostic else "observation_pending_log_review"
    finally:
        errors = log["restore_errors"] = []
        try:
            t.pause(api, True, 5)
        except Exception as exc:
            errors.append(repr(exc))
        for ref in (*c.YOKE.values(), t.THROTTLE, t.MIXTURE, t.REFS["trim"], c.FLAPS, c.LOCK):
            try:
                api.set_dataref(ref, before[ref])
            except Exception as exc:
                errors.append(repr(exc))
        try:
            t.restore(api, log)
        except Exception as exc:
            errors.append(repr(exc))
        log["after"] = api.get_batch([t.PAUSED, *names])
        if errors or log["after"][t.PAUSED] != 1:
            raise RuntimeError("Failed to restore controls or pause")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["stall", "roll", "slip", "trim", "free", "go", "stability", "balance"])
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--set", action="append", help="Temporary plugin tuning value, diagnostic only")
    p.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    p.add_argument("--offset", type=float, default=790.)
    p.add_argument("--weight", type=int, choices=sorted(LOADS.keys() | {w for w, _ in LIMIT_LOADS}), default=3150)
    p.add_argument("--cg", choices=sorted({"fwd", "aft", "mid"} | {name for _, name in LIMIT_LOADS}), default="aft")
    p.add_argument("--flaps", type=int, choices=[0, 50, 100], default=0)
    p.add_argument("--trim", type=float, default=.16, help="Fixed pitch trim, -0.5 to 0.5")
    p.add_argument("--sample-delay", type=float, default=.02,
                   help="Stall or roll pilot update delay, seconds (0.005 to 0.05, default 0.02)")
    p.add_argument("--onset-recovery", action="store_true",
                   help="Stall: ease off before the observed onset of separation during pullout")
    p.add_argument("--confirm-recovery", action="store_true",
                   help="Stall: keep flying until two seconds climbing with warning clear and wings attached")
    p.add_argument("--limit-study", action="store_true",
                   help="Diagnostic only. Also recover after five seconds at the physical elevator stop")
    p.add_argument("--power", type=float, default=0., help="Stall: throttle lever during the approach to stall")
    p.add_argument("--bank", type=float, default=0., help="Stall: bank held during the approach, degrees")
    p.add_argument("--track-turn", action="store_true", help="Stall: tighter bank and sideslip tracking before the break")
    p.add_argument("--rate", type=float, default=1., help="Stall: airspeed decay, kt/s")
    p.add_argument("--pull", type=float, help="Stall: accelerated entry, stick travel per second")
    p.add_argument("--hold", type=float, default=1.5, help="Stall: seconds with controls held as at the break")
    p.add_argument("--aileron", type=float, default=0., help="Stall: aileron held after the break, -1 to 1")
    p.add_argument("--config", choices=sorted(ROLL_CONFIG), default="cruise", help="Roll configuration")
    p.add_argument("--coordinate", action="store_true", help="Roll: rudder against sideslip")
    p.add_argument("--center-entry", action="store_true",
                   help="Trim before a roll reversal or staged go-around, then hold that trim")
    p.add_argument("--roll-lever", type=float, choices=(.30, .63, .72, 1.),
                   help="Roll: fixed lever with speed held by pitch, including entry")
    p.add_argument("--start-flaps", type=int, default=0, choices=[0, 50], help="free: initial flaps. go: 50 isolates climb cleanup")
    p.add_argument("--seconds", type=float, help="free, go: time after power or flap command, 8 s or 40 s staged")
    p.add_argument("--interleave", action="store_true", help="stability: sweep at 90, 100 and 110 KIAS")
    p.add_argument("--descending", action="store_true", help="stability: fly the speed points fastest first")
    p.add_argument("--pulse", type=float, help="stability: perturb pitch input at 100 KIAS for 1.5 s, then release")
    p.add_argument("--release-seconds", type=float, default=18.,
                   help="After a stability pulse leave the pitch axis fixed for 18 to 90 seconds")
    p.add_argument("--smooth-climb", action="store_true",
                   help="Staged go-around with rate tracking after physical flap retraction")
    p.add_argument("--arrest-sink", action="store_true",
                   help="Staged go-around: ease back on the stick during the initial descent")
    p.add_argument("--damping", type=float, help="Staged speed-rate feedback (.04, or .12 with --smooth-climb)")
    p.add_argument("--accel", type=float, help="Staged go-around: climb speed target increase, kt/s (default 0.8)")
    p.add_argument("--staged", action="store_true", help="go: fly the POH sequence with the scripted pilot")
    p.add_argument("--hold-kias", action="store_true",
                   help="go from 50%%: keep flying the entry speed during the last retraction")
    p.add_argument("--kias", type=float, help="Slip, free, go: speed (default the flap setting's approach speed; free 100, go 80)")
    p.add_argument("--approach-power", type=float, default=33., help="go: percent of rated power on the approach")
    p.add_argument("--path-deg", type=float, help="go: enter on this descent angle in degrees instead of fixed power")
    p.add_argument("--ramp", type=float, default=0., help="go: time to advance the power lever to full in seconds")
    p.add_argument("--hold-power", action="store_true", help="go: leave the throttle alone, flaps only")
    p.add_argument("--side", type=float, choices=[-1., 1.], default=1., help="Slip: rudder direction")
    args = p.parse_args()
    if args.weight not in LOADS or args.cg not in LOADS[args.weight][0]:
        occupied = (args.mode in ("free", "go") and args.version >= 137 and args.weight == 2600
                    and args.cg in ("pair", "rear", "bags"))
        if (not args.limit_study and not occupied) or (args.weight, args.cg) not in LIMIT_LOADS:
            p.error("Use a defined load. Additional seats need --limit-study or a 1.37+ 2600 lb flap test.")
    if args.sample_delay != .02 and (args.mode not in ("stall", "roll") or not .005 <= args.sample_delay <= .05):
        p.error("--sample-delay requires stall or roll with a .005 to .05 second delay")
    if args.roll_lever is not None and (args.mode != "roll" or args.version < 137):
        p.error("--roll-lever requires roll on a 1.37+ trial")
    if args.center_entry and (args.version < 137 or args.roll_lever is not None or not (
            (args.mode == "roll" and args.config in ("approach", "takeoff")) or
            (args.mode == "go" and args.staged and args.path_deg == 3.))):
        p.error("--center-entry needs a 1.37+ approach/takeoff roll or a staged 3-degree go-around")
    if args.onset_recovery and not args.confirm_recovery:
        p.error("--onset-recovery requires --confirm-recovery")
    if args.confirm_recovery and (args.mode != "stall" or args.version < 128):
        p.error("--confirm-recovery requires stall with version >=128")
    if args.track_turn and (not args.onset_recovery or abs(args.bank) != 30 or args.aileron or args.pull
                            or args.version < 137):
        p.error("--track-turn needs a 1.37+ 30-degree stall, neutral hold and confirmed onset recovery")
    if args.limit_study and (not args.onset_recovery or args.bank or args.pull or args.aileron
                             or args.power or args.version < 137 or args.hold != 1.5):
        p.error("--limit-study needs a 1.37+ straight idle stall, default hold and confirmed onset recovery")
    if args.arrest_sink and not args.staged:
        p.error("--arrest-sink requires --staged")
    if args.smooth_climb and not args.staged:
        p.error("--smooth-climb requires --staged")
    if args.damping is not None and (not args.staged or not .02 <= args.damping <= .16):
        p.error("--damping requires --staged and .02 to .16")
    if args.staged and args.damping is None:
        args.damping = .12 if args.smooth_climb else .04
    if args.accel is not None and (not args.staged or not .3 <= args.accel <= 1.2):
        p.error("--accel requires --staged and 0.3 to 1.2 kt/s")
    if args.staged and args.accel is None:
        args.accel = .8
    if args.seconds is None:
        args.seconds = 40. if args.staged else 8.
    if args.staged and (args.mode != "go" or args.start_flaps or args.flaps or args.hold_power):
        p.error("Use --staged with go from full flaps to clean and power advancing")
    if args.hold_kias and (args.mode != "go" or args.start_flaps != 50 or args.seconds < 6):
        p.error("Use --hold-kias with go --start-flaps 50 for at least six seconds")
    for item in args.set or ():
        if not item.startswith(t.MOD+"tune/"):
            p.error("Use a plugin tuning dataref")
        try:
            t.setting(item, None)
        except ValueError as exc:
            p.error(str(exc))
    if not -.5 <= args.trim <= .5 or not 0 <= args.power <= 1 or not 0 <= abs(args.bank) <= 45:
        p.error("Trim -0.5..0.5, power 0..1, bank up to 45 degrees")
    if not .3 <= args.rate <= 4 or not 0 <= args.hold <= 3 or not -1 <= args.aileron <= 1:
        p.error("Rate 0.3..4 kt/s, hold 0..3 s, aileron -1..1")
    if args.pull is not None and not .05 <= args.pull <= .6:
        p.error("Pull 0.05..0.6 per second")
    if (args.descending or args.interleave) and (args.mode != "stability" or args.pulse is not None):
        p.error("--descending and --interleave require a stability sweep without a pulse")
    if args.pulse is not None and (args.mode != "stability" or not -.08 <= args.pulse <= .08):
        p.error("Use --pulse with stability, up to 0.08 stick travel either way")
    if args.release_seconds != 18. and (args.pulse is None or not 18. <= args.release_seconds <= 90.):
        p.error("--release-seconds requires a stability pulse and 18 to 90 seconds")
    if args.ramp and args.mode not in ("go", "stability"):
        p.error("--ramp requires go or stability")
    if args.mode == "stability":
        if args.ramp and (not .5 <= args.ramp <= 3 or args.pulse is not None or args.descending or args.interleave):
            p.error("A .5 to 3 s clean power ramp runs alone")
        if args.flaps or args.start_flaps or args.kias is not None:
            p.error("Stability starts clean at 95 KIAS")
        args.kias = 95.
    if args.mode == "balance":
        args.kias = args.kias if args.kias is not None else 95.
        if not 80 <= args.kias <= 100 or args.start_flaps or args.version < 128:
            p.error("Balance requires 80 to 100 KIAS, --flaps for configuration and version >=128")
    if args.mode == "free":
        args.kias = args.kias or 100.
        if args.flaps <= args.start_flaps or not 80 <= args.kias <= 110 or not 4 <= args.seconds <= 20:
            p.error("Free: flaps 50 or 100 and more than --start-flaps, 80 to 110 KIAS, 4 to 20 s")
    if args.mode == "go":
        args.kias = args.kias or 80.
        lo, hi = (25, 55) if args.staged else (4, 20)
        if not 70 <= args.kias <= 95 or not 10 <= args.approach_power <= 60 or not lo <= args.seconds <= hi:
            p.error(f"Go: 70 to 95 KIAS, 10 to 60 percent power, {lo} to {hi} s")
        if args.start_flaps == 50 and (args.flaps or args.path_deg is not None or args.ramp or args.hold_power):
            p.error("Go from 50%: full-power climb to clean only")
        if args.path_deg is not None and not 1 <= args.path_deg <= 5:
            p.error("Go: 1 to 5 degrees down")
        if not 0 <= args.ramp <= min(args.seconds, 6) or (args.ramp and args.hold_power):
            p.error("Go: ramp must fit the card, with power advancing")
        if args.hold_power and args.flaps == 100:
            p.error("Go: --hold-power with --flaps 100 changes nothing")
    args.alt, args.lead, args.climbing, args.baseline = 6000, 0, False, False
    args.out.mkdir(parents=True, exist_ok=False)
    speed = ROLL_CONFIG[args.config]["kias"] if args.mode == "roll" else 95. if args.mode in ("trim", "stability") \
        else args.kias if args.mode == "balance" else (args.kias or ENTRY[args.flaps]) + 10
    request = t.request(args, {"ktas": speed * 1.08})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(mode=args.mode, args={k: v for k, v in vars(args).items() if k != "out"} | {"out": str(args.out)},
               trace=[], request=request, version=args.version, sample_refs=dict(REFS) | (GO_REFS if args.mode in ("go", "stability", "free", "stall", "balance") else {}), status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if args.mode in ("go", "stability", "free", "stall", "balance") and args.version >= 128:
        log["sample_refs"]["wash_nm"] = t.MOD + "wash_nm"
    if args.mode in ("roll", "slip") and args.version >= 137:
        log["sample_refs"].update({k: GO_REFS[k] for k in ("coupled", "conflict", "governor_rpm", "shaft_w")})
    with (args.out / "maneuver.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=15, workers=8) as api:
                run(api, args, log)
            print(json.dumps(log.get("summary"), default=str)[:1500], flush=True)
        except Exception as exc:
            log["error"] = repr(exc)
            log["status"] = "rejected"
            raise
        finally:
            json.dump(log, stream, indent=1, default=str)
            print(log["status"], args.out, flush=True)
    return 0 if log["status"] != "rejected" else 2


if __name__ == "__main__":
    raise SystemExit(main())
