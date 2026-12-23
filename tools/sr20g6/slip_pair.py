"""Simulator comparison of steady rudder input bracketed by two neutral holds.

Uses the original handling pilot for entry, loading and cleanup. The only
writes in the comparison are to the three axes and the initial lever.
The energy-rate difference includes the effects of power and trim.
"""
import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import fmean

import maneuvers as m
from lateral_review import energy_rate
from maneuver_checks import check_setup, offset_m


# Fixed by configuration, independent of the entry pilot's last throttle.
LEVER = {0: .66, 50: .69, 100: .78}
HOLD = ("before", "crossed", "after")
RAMP_S = 7.
WINDOW_S = 8.


def ramp(t):
    x = m.clamp(t/RAMP_S, 0., 1.)
    return x*x*(3.-2.*x)


class Controls:
    """Pedal feedforward and PI heading control through a bank target."""
    def __init__(self, pilot, target, heading):
        self.pilot = pilot
        self.heading = heading
        self.target = target
        self.heading_i = self.speed_i = self.roll_i = 0.

    def command(self, s, dt, pedal):
        h = m.wrap(self.heading-s["hdg"])
        self.heading_i = m.clamp(self.heading_i+.25*h*dt, -5., 5.)
        bank = m.clamp(-4.8*pedal+self.heading_i+1.7*h, -16., 16.)
        rate, _ = m.attitude_rates(s)
        err = bank-s["bank"]
        self.roll_i = m.clamp(self.roll_i+.012*err*dt, -.24, .24)
        roll = m.clamp(-.68*pedal+self.roll_i+.070*err-.014*rate, -1., 1.)
        self.speed_i = m.clamp(self.speed_i+.15*(s["kias"]-self.target)*dt, -2., 2.)
        pitch = self.pilot.speed(s, self.target-self.speed_i, dt, .075, damping=.075)
        return dict(pitch=pitch, roll=roll, yaw=pedal)


def settled(rows, target, heading, pedal):
    """Screen the entire last eight seconds, without looking at the sign of the result."""
    if not rows or rows[-1]["time"]-rows[0]["time"] < WINDOW_S:
        return False
    if any(abs(r["rudder"]-pedal) > .001 or abs(r["kias"]-target) > .40 for r in rows):
        return False
    errors = [m.wrap(heading-r["hdg"]) for r in rows]
    if (max(map(abs, errors)) > .75 or max(errors)-min(errors) > .60
            or max(r["fpm"] for r in rows)-min(r["fpm"] for r in rows) > 55
            or max(r["beta"] for r in rows)-min(r["beta"] for r in rows) > .5):
        return False
    return abs(energy_rate(rows)["kinetic_fpm"]) <= 20.


def fly(api, log, a):
    loop, pilot = m.Loop(api, log, 245), m.Pilot(.1)
    entry = m.stabilize(api, log, loop, pilot, a.kias)
    controls = Controls(pilot, a.kias, entry["hdg"])
    m.send(api, throttle=LEVER[a.flaps])
    for phase in HOLD:
        t0, window = None, []
        end = a.side if phase == "crossed" else 0.
        while True:
            s, dt = loop.next(phase)
            t0 = s["time"] if t0 is None else t0
            elapsed = s["time"]-t0
            if (s["warning"] or s["stalled"] > .01 or s["conflict"] or s["coupled"] != 1
                    or abs(s["bank"]) > 20 or abs(s["kias"]-a.kias) > 8 or abs(s["fpm"]) > 2000
                    or abs(m.wrap(s["hdg"]-entry["hdg"])) > 15):
                raise RuntimeError("Sideslip envelope or linkage lost")
            pedal = (end*ramp(elapsed) if phase != "after" else a.side*(1.-ramp(elapsed)))
            m.send(api, **controls.command(s, dt, pedal))
            window.append(s)
            while len(window) > 1 and s["time"]-window[1]["time"] >= WINDOW_S:
                window.pop(0)
            if elapsed >= WINDOW_S+RAMP_S and settled(window, a.kias, entry["hdg"], end):
                break
            if elapsed > 60:
                raise RuntimeError("No steady window in "+phase)


def analyze(source, heading, pedal, target):
    rows = [s for s in source if s["time"] >= source[-1]["time"]-WINDOW_S]
    i = len(source)-len(rows)
    if i and rows[-1]["time"]-rows[0]["time"] < WINDOW_S:
        rows.insert(0, source[i-1])
    if not settled(rows, target, heading, pedal):
        raise ValueError("Unsettled comparison window")
    mean = {k: fmean(s[k] for s in rows) for k in (
        "kias", "kcas", "pa_ft", "bank", "beta", "elevator", "aileron", "rud_deg", "rpm",
        "shaft_w", "thrust_n", "fpm", "time")}
    return dict(start_s=rows[0]["time"], end_s=rows[-1]["time"], mean=mean,
                max_heading_error=max(abs(m.wrap(s["hdg"]-heading)) for s in rows),
                roll_margin=1-max(abs(s["aileron"]) for s in rows), **energy_rate(rows))


def score(j):
    a = j["args"]
    if (j["status"] != "observation_pending_log_review" or j["mode"] != a["mode"]
            or a["mode"] != "slip_pair" or a["set"] or j.get("settings") or a["version"] < 137
            or j["version"] != a["version"] or a["acf"] != j["acf"] or len(j["entries"]) != 1
            or (a["weight"], a["cg"], a["trim"]) != (3150, "aft", .16)
            or a["side"] not in (-1, 1) or a["kias"] != m.ENTRY[a["flaps"]]):
        raise ValueError("Unexpected setup")
    check_setup(j)
    phases = [(k, list(g)) for k, g in itertools.groupby(j["trace"], lambda s: s["phase"])]
    if [p for p, _ in phases] != ["entry", *HOLD] or phases[0][1][-1] != j["entries"][0]:
        raise ValueError("Missing or duplicated phase")
    heading = j["entries"][0]["hdg"]
    lever = LEVER[a["flaps"]]
    rows = [s for _, group in phases[1:] for s in group]
    if any(not 0 < y["time"]-x["time"] <= .21 for x, y in zip([j["entries"][0], *rows], rows)):
        raise ValueError("Discontinuous comparison clock")
    for i, s in enumerate(rows):
        if (any(not math.isfinite(item) for k, v in s.items() if k != "phase"
                for item in (v if isinstance(v, list) else (v,)))
                or any(s[k] != 1 for k in ("active", "lock", "running", "coupled", "prop_override",
                                           "throttle_override", "sim_rate", "ground_rate"))
                or any(s[k] for k in ("paused", "servos", "path_override", "conflict", "warning"))
                or s["version"] != j["version"] or abs(s["kg"]/m.t.KG-3150) >= 10
                or abs(s["cg_offset_m"]-offset_m(3150, "aft")) > .005
                or s["wind_mps"] >= .5 or abs(s["flaps"]-a["flaps"]/100) > .005
                or s["stalled"] > .01 or abs(s["trim"]-.16) >= .002 or abs(s["bank"]) > 20
                or abs(s["kias"]-a["kias"]) > 8 or abs(s["fpm"]) > 2000
                or abs(m.wrap(s["hdg"]-heading)) > 15
                or (i > 0 and abs(s["throttle"]-lever) >= .002)):
            raise ValueError("Invalid sample, loading or control ownership")
    windows = {}
    for phase, group in phases[1:]:
        pedal = a["side"] if phase == "crossed" else 0.
        if not RAMP_S+WINDOW_S <= group[-1]["time"]-group[0]["time"] <= 60.21:
            raise ValueError("Missing approach to steady window")
        for x, y in zip(group, group[1:]):
            fraction = ramp(x["time"]-group[0]["time"])
            expected = pedal*fraction if phase != "after" else a["side"]*(1.-fraction)
            if abs(y["rudder"]-expected) > .002:
                raise ValueError("Pedal command not observed")
        windows[phase] = analyze(group, heading, pedal, a["kias"])
    before, middle, after = (windows[p] for p in HOLD)
    def neutral(key, mean=False):
        left, right = before, after
        if mean:
            left, right = left["mean"], right["mean"]
        f = (middle["mean"]["time"]-before["mean"]["time"])/(after["mean"]["time"]-before["mean"]["time"])
        return left[key]+(right[key]-left[key])*f

    errors = []
    increase = neutral("energy_fpm")-middle["energy_fpm"]
    spread = abs(before["energy_fpm"]-after["energy_fpm"])
    speed_difference = middle["mean"]["kcas"]-neutral("kcas", True)
    hp_difference = (middle["mean"]["shaft_w"]-neutral("shaft_w", True))/745.7
    if abs(speed_difference) > .40 or abs(hp_difference) > 2 or spread > 50:
        errors.append("Comparison drift")
    if increase <= 0:
        errors.append("No energy penalty")
    if any((middle["mean"][k]-neutral(k, True))*a["side"]*sign <= 0
           for k, sign in (("beta", 1), ("bank", -1), ("aileron", -1))):
        errors.append("Unexpected control direction")
    margin = 1-max(abs(s["aileron"]) for s in rows)
    if margin < .001:
        errors.append("Roll stop during entry or release")
    return dict(windows=windows, failures=errors, neutral_spread_fpm=spread,
                matched_kcas_delta=speed_difference, shaft_hp_delta=hp_difference,
                energy_penalty_fpm=increase, geometric_penalty_fpm=neutral("geometric_fpm")-middle["geometric_fpm"],
                indicated_penalty_fpm=neutral("fpm", True)-middle["mean"]["fpm"],
                max_heading_error=max(abs(m.wrap(s["hdg"]-heading)) for s in rows), roll_margin=margin)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--flaps", type=int, choices=sorted(LEVER), required=True)
    p.add_argument("--side", type=int, choices=(-1, 1), required=True)
    a = p.parse_args()
    if a.version < 137:
        p.error("Requires the 1.37 or later coupling checks")
    a.mode, a.weight, a.cg, a.trim = "slip_pair", 3150, "aft", .16
    a.alt, a.offset, a.climbing, a.baseline, a.lead, a.set = 6000, 790., False, False, 0., None
    a.kias = m.ENTRY[a.flaps]
    request = m.t.request(a, dict(ktas=(a.kias+10)*1.08))
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    refs = dict(m.REFS) | {k: m.GO_REFS[k] for k in ("coupled", "conflict", "shaft_w", "thrust_n")}
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, sample_refs=refs,
               request=request, status="incomplete", trace=[],
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True, exist_ok=False)
    with (a.out/"slip_pair.json").open("x", encoding="utf8") as stream:
        try:
            with m.t.XPlaneApi(a.port, timeout=15, workers=8) as api:
                m.run(api, a, log, exercise=fly)
            log["result"] = score(log)
            print({k: v for k, v in log["result"].items() if k != "windows"})
            return 2 if log["result"]["failures"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
