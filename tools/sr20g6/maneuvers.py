"""Scripted handling cards for the Field Edition: stalls beyond the wings-level
idle case, roll response, steady-heading sideslips, pitch trim changes and the
go-around.

Simulator use only, in a dedicated Field session. The scripted pilot moves the
yoke, pedals, throttle and flap handle; nothing writes attitude, rates, speed
or forces. Every card starts a fresh air start at 6,000 ft and leaves the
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
        "throttle", "tas_mps", "fpm", "pa_ft", "wind_mps", "kg", "cg_offset_m", "flaps", "bank",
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
               moment_prop="sim/flightmodel/forces/M_prop", moment_total="sim/flightmodel/forces/M_total")
LOADS = {3150: ({"fwd": [400., 230.], "aft": [230., 400.], "mid": [335., 295.]}, [168., 168.]),
         2600: ({"fwd": [200., 0.], "aft": [0., 200.], "mid": [200., 0.]}, [108., 108.])}
# POH 4-3 normal approach and 5-17 stall speeds frame the entry speeds.
ENTRY = {0: 90., 50: 84., 100: 78.}
ROLL_TIME_LIMIT = {"takeoff": 5., "approach": 4.}  # 14 CFR 23.157(c)(1), (d)(1), W <= 6,000 lb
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


def read(api, log, phase):
    raw = api.get_batch(list(log["sample_refs"].values()))
    s = {k: raw[v] for k, v in log["sample_refs"].items()}
    flags, aoa = s.pop("stalled_el"), s.pop("aoa_el")
    s["ail_l"], s["ail_r"] = s["ail_deg"][4:6]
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
        total = sum(area[i] for i in idx)
        s["stalled"] = sum(area[i] for i in idx if flags[i] > .5) / total
        half = len(idx) // 2
        # Left and right halves of the main-wing element list, each 3 panels.
        left, right = idx[:half], idx[half:]
        s["stalled_l"] = sum(area[i] for i in left if flags[i] > .5) / sum(area[i] for i in left)
        s["stalled_r"] = sum(area[i] for i in right if flags[i] > .5) / sum(area[i] for i in right)
        s["max_alpha"] = max(aoa[i] for i in idx)
    else:
        s["stalled"] = s["stalled_l"] = s["stalled_r"] = 0.
    s["phase"] = phase
    log["trace"].append(s)
    if s["lock"] != 1 or s["servos"] or s["path_override"] or s["paused"]:
        raise RuntimeError("Unexpected control ownership")
    if (abs(s["bank"]) > 80 or abs(s["pitch"]) > 35 or s["fpm"] < -6000 or s["pa_ft"] < 2000
            or s["kias"] > 165 or abs(s["R"]) > 60):
        raise RuntimeError("Flight envelope guard (possible spin or dive)")
    return s


class Loop:
    """Reads the simulator at about 25 Hz and yields (sample, dt)."""
    def __init__(self, api, log, seconds):
        self.api, self.log, self.end = api, log, time.monotonic() + seconds
        self.previous = None

    def next(self, phase):
        while time.monotonic() < self.end:
            time.sleep(.02)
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

    def bank(self, s, target, dt, gain=.035, limit=.6):
        self.aileron_i = clamp(self.aileron_i + .004*(target - s["bank"])*dt, -.15, .15)
        return clamp(self.aileron_i + gain*(target - s["bank"]) - .012*s["P"], -limit, limit)

    def g_track(self, s, demand, dt):
        self.elevator = clamp(self.elevator + dt*clamp(1.15*(demand - s["g"]) - .028*s["Q"], -.45, .45), -.8, 1.)
        return self.elevator

    def ref_g(self, s):
        return 1 / max(.5, math.cos(math.radians(s["bank"])))

    def level(self, s, dt, fpm=0.):
        return self.g_track(s, self.ref_g(s) * (1 + clamp(.00032*(fpm - s["fpm"]), -.12, .12)), dt)

    def speed(self, s, target, dt, gain=.05, rate=0.):
        """Airspeed by pitch: fast pulls. rate is the wanted change, kt/s (negative slows)."""
        if self.last_kias is not None and dt > 0:
            self.kias_dot += (min(5., max(-5., (s["kias"] - self.last_kias)/dt)) - self.kias_dot)*min(1., dt/.6)
        self.last_kias = s["kias"]
        demand = self.ref_g(s) + clamp(.4*gain*(s["kias"] - target) + .04*(self.kias_dot - rate), -.25, .25)
        return self.g_track(s, demand, dt)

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


def stall(api, log, args):
    loop = Loop(api, log, 150)
    pilot = Pilot(.1)
    entry_kias = ENTRY[args.flaps] + (8 if args.bank >= 30 else 0) + (10 if args.pull else 0)
    stabilize(api, log, loop, pilot, entry_kias, args.bank)
    ref_g = 1 / math.cos(math.radians(args.bank))
    start = None
    warning = brk = None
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
        yaw = clamp(-.03*s["beta"], -.3, .3)
        send(api, pitch=pitch, roll=pilot.bank(s, args.bank, dt), yaw=yaw)
        if s["warning"] and warning is None:
            warning = log["warning"] = s
        if broke(s, ref_g, args.bank) or (pitch >= .999 and elapsed > 3 and s["stalled"] >= .12
                                          and s["fpm"] < -800):
            brk = log["break"] = s
    # Controls held as at the break, ailerons neutral or a fixed pulse, rudder neutral.
    held = brk["elevator"]
    hold_end = brk["time"] + args.hold
    while True:
        s, dt = loop.next("hold")
        send(api, pitch=held, roll=args.aileron, yaw=0.)
        if s["time"] >= hold_end:
            break
    # POH 4-23 recovery: reduce back pressure, add power, roll wings level coordinated.
    send(api, throttle=1.)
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
            ease = .6 if s["alpha"] > brk["alpha"] - 2 else 0.
            pilot.elevator = clamp(pilot.elevator + (.25*(g_goal - s["g"]) - ease)*dt, -.4, .9)
            pitch = pilot.elevator
            if s["fpm"] > 0:
                recovered = s
                break
        bank = pilot.bank(s, 0., dt, .05)
        send(api, pitch=pitch, roll=bank, yaw=clamp(-.04*s["beta"], -.5, .5))
        if s["time"] - brk["time"] > 30:
            break
    log["recovered"], log["lowest"], log["unloaded"] = recovered, low, unload
    analyze_stall(log, args)
    if recovered is None:
        raise RuntimeError("Recovery not completed")


def analyze_stall(log, args):
    brk, warn = log["break"], log.get("warning")
    hold = [s for s in log["trace"] if s["phase"] == "hold"]
    rec = [s for s in log["trace"] if s["phase"] == "recovery"]
    after = hold + rec[:25]
    ref = poh_stall(args.flaps, min(60., abs(args.bank)), args.cg if args.cg in ("fwd", "aft") else "aft") \
        if args.weight == 3150 and not args.pull else None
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


def roll(api, log, args):
    """14 CFR 23.157: from a steady 30 degree bank, reverse to 30 degrees the other way."""
    cfg = ROLL_CONFIG[args.config]
    loop = Loop(api, log, 150)
    pilot = Pilot(0.)
    results = []
    for side in (-1, 1):
        stabilize(api, log, loop, pilot, cfg["kias"], 30. * side, seconds=3.)
        start = None
        while True:
            s, dt = loop.next(f"roll{-side:+d}")
            start = start or s
            rudder = clamp(-.05*s["beta"], -1., 1.) if args.coordinate else 0.
            send(api, roll=-side*1., yaw=rudder, pitch=pilot.level(s, dt))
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


def approach(loop, api, pilot, kias, percent, seconds=6., timeout=75.):
    """Full flaps, a given share of rated power and the speed held with pitch,
    until power, speed and flight path are at rest."""
    lever, good, start = .35, None, None
    send(api, flaps=1.)
    while True:
        s, dt = loop.next("approach")
        start = start or s["time"]
        power = s["shaft_w"]*100/(215*745.7)
        lever = clamp(lever + .006*(percent - power)*dt, 0., 1.)
        send(api, pitch=pilot.speed(s, kias, dt), roll=pilot.bank(s, 0., dt), yaw=clamp(-.03*s["beta"], -.3, .3),
             throttle=lever)
        ok = abs(power - percent) < 1 and abs(s["kias"] - kias) < .8 and abs(s["g"] - 1) < .04 and abs(s["Q"]) < .6
        good = (good or s["time"]) if ok else None
        if good and s["time"] - good > seconds:
            return s
        if s["time"] - start > timeout:
            raise RuntimeError("The approach did not settle")


def go(api, log, args):
    """The go-around of DOT/FAA/TC-21/12: a steady full-flap approach, then full
    power and the flaps to --flaps in one movement with the stick left where it
    was. --flaps 100 shows the power alone and --hold-power the flaps alone."""
    loop = Loop(api, log, 200)
    pilot = Pilot(.0)
    stabilize(api, log, loop, pilot, args.kias)
    entry = approach(loop, api, pilot, args.kias, args.approach_power)
    log["entries"].append(entry)
    throttle = entry["throttle"] if args.hold_power else 1.
    send(api, flaps=args.flaps/100, throttle=throttle)
    rows = []
    while not rows or rows[-1]["time"] - entry["time"] < args.seconds and rows[-1]["stalled"] < .12:
        s, dt = loop.next("go")
        send(api, pitch=entry["elevator"], roll=pilot.bank(s, 0., dt), yaw=clamp(-.04*s["beta"], -.4, .4),
             throttle=throttle)
        rows.append(s)
    marks = [next((r for r in rows if r["time"] - entry["time"] >= k), None) for k in range(1, int(args.seconds) + 1)]
    log["summary"] = dict(
        kias=entry["kias"], entry_stick=entry["elevator"], entry_fpm=entry["fpm"], flaps=args.flaps, cg=args.cg,
        approach_power=args.approach_power, hold_power=args.hold_power,
        pitch_change_deg=[r and round(r["pitch"] - entry["pitch"], 2) for r in marks],
        fpm=[r and round(r["fpm"]) for r in marks], kias_at=[r and round(r["kias"], 1) for r in marks],
        power_pct=[r and round(r["shaft_w"]*100/(215*745.7)) for r in marks], flaps_at=[r and r["flaps"] for r in marks],
        moment_aero=[r and round(r["moment_aero"]) for r in marks],
        moment_prop=[r and round(r["moment_prop"]) for r in marks], entry_moment_prop=round(entry["moment_prop"]),
        stalled=max(r["stalled"] for r in rows), seconds=rows[-1]["time"] - entry["time"])


def run(api, args, log):
    t.load(api, args, log)
    api.require_datarefs([*log["sample_refs"].values(), stalls.AREA, *c.FOREIGN, c.FLAPS])
    names = [c.LOCK, *c.FOREIGN, *c.YOKE.values(), t.THROTTLE, t.MIXTURE, t.REFS["trim"], c.FLAPS]
    before = log["before"] = api.get_batch(names)
    if any(before[k] for k in [c.LOCK, *c.FOREIGN]) or api.get_scalar(t.REFS["path_override"]):
        raise RuntimeError("Existing control override")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    stations, fuel = LOADS[args.weight]
    for name, masses in (("stations", stations[args.cg]), ("fuel", fuel)):
        ref = t.WT + name
        api.set_dataref(ref, [w * t.KG for w in masses] + [0.] * (len(api.get_raw(ref)) - 2))
        time.sleep(.4)
        log[name] = api.get_raw(ref)
    if api.get_scalar(t.PAUSED) != 1:
        raise RuntimeError("Pause lost")
    flaps = ROLL_CONFIG[args.config]["flaps"] if args.mode == "roll" else \
        args.start_flaps if args.mode == "free" else 0 if args.mode in ("trim", "go") else args.flaps
    try:
        api.set_dataref(c.LOCK, 1)
        for ref in c.YOKE.values():
            api.set_dataref(ref, 0.)
        for ref, value in {t.MIXTURE: .8, t.REFS["trim"]: args.trim, c.FLAPS: flaps/100,
                           t.THROTTLE: .6}.items():
            api.set_dataref(ref, value)
        t.pause(api, False, 15)
        dict(stall=stall, roll=roll, slip=slip, trim=trimchange, free=free, go=go)[args.mode](api, log, args)
        log["status"] = "observation_pending_log_review"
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
        log["after"] = api.get_batch([t.PAUSED, *names])
        if errors or log["after"][t.PAUSED] != 1:
            raise RuntimeError("Failed to restore controls or pause")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["stall", "roll", "slip", "trim", "free", "go"])
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    p.add_argument("--offset", type=float, default=790.)
    p.add_argument("--weight", type=int, choices=[3150, 2600], default=3150)
    p.add_argument("--cg", choices=["fwd", "aft", "mid"], default="aft")
    p.add_argument("--flaps", type=int, choices=[0, 50, 100], default=0)
    p.add_argument("--trim", type=float, default=.16, help="Fixed pitch trim, -0.5 to 0.5")
    p.add_argument("--power", type=float, default=0., help="Stall: throttle lever during the approach to stall")
    p.add_argument("--bank", type=float, default=0., help="Stall: bank held during the approach, degrees")
    p.add_argument("--rate", type=float, default=1., help="Stall: airspeed decay, kt/s")
    p.add_argument("--pull", type=float, help="Stall: accelerated entry, stick travel per second")
    p.add_argument("--hold", type=float, default=1.5, help="Stall: seconds with controls held as at the break")
    p.add_argument("--aileron", type=float, default=0., help="Stall: aileron held after the break, -1 to 1")
    p.add_argument("--config", choices=sorted(ROLL_CONFIG), default="cruise", help="Roll configuration")
    p.add_argument("--coordinate", action="store_true", help="Roll: rudder against sideslip")
    p.add_argument("--start-flaps", type=int, default=0, choices=[0, 50], help="free: flap setting before the change")
    p.add_argument("--seconds", type=float, default=8., help="free, go: hands-off time")
    p.add_argument("--kias", type=float, help="Slip, free, go: speed (default the flap setting's approach speed; free 100, go 80)")
    p.add_argument("--approach-power", type=float, default=33., help="go: percent of rated power on the approach")
    p.add_argument("--hold-power", action="store_true", help="go: leave the throttle alone, flaps only")
    p.add_argument("--side", type=float, choices=[-1., 1.], default=1., help="Slip: rudder direction")
    args = p.parse_args()
    if not -.5 <= args.trim <= .5 or not 0 <= args.power <= 1 or not 0 <= abs(args.bank) <= 45:
        p.error("Trim -0.5..0.5, power 0..1, bank up to 45 degrees")
    if not .3 <= args.rate <= 4 or not 0 <= args.hold <= 3 or not -1 <= args.aileron <= 1:
        p.error("Rate 0.3..4 kt/s, hold 0..3 s, aileron -1..1")
    if args.pull is not None and not .05 <= args.pull <= .6:
        p.error("Pull 0.05..0.6 per second")
    if args.mode == "free":
        args.kias = args.kias or 100.
        if args.flaps <= args.start_flaps or not 80 <= args.kias <= 110 or not 4 <= args.seconds <= 20:
            p.error("Free: flaps 50 or 100 and more than --start-flaps, 80 to 110 KIAS, 4 to 20 s")
    if args.mode == "go":
        args.kias = args.kias or 80.
        if not 70 <= args.kias <= 95 or not 10 <= args.approach_power <= 60 or not 4 <= args.seconds <= 20:
            p.error("Go: 70 to 95 KIAS, 10 to 60 percent power, 4 to 20 s")
        if args.hold_power and args.flaps == 100:
            p.error("Go: --hold-power with --flaps 100 changes nothing")
    args.alt, args.lead, args.climbing, args.baseline = 6000, 0, False, False
    args.out.mkdir(parents=True, exist_ok=False)
    speed = ROLL_CONFIG[args.config]["kias"] if args.mode == "roll" else 95. if args.mode == "trim" \
        else (args.kias or ENTRY[args.flaps]) + 10
    request = t.request(args, {"ktas": speed * 1.08})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(mode=args.mode, args={k: v for k, v in vars(args).items() if k != "out"} | {"out": str(args.out)},
               trace=[], request=request, version=args.version, sample_refs=dict(REFS) | (GO_REFS if args.mode == "go" else {}), status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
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
