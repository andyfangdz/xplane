"""Stationary FLAPS breaker, position lights and actuator check. POH 7-22/23."""
import math
import time

from controls import FLAPS
import trial as t


CB = t.MOD + "cb_flaps"
UP, DOWN = ("sim/flight_controls/flaps_"+name for name in ("up_full", "down"))
REFS = dict(time=t.REFS["time"], paused=t.PAUSED, running=t.REFS["running"],
            speed=t.POS+"groundspeed", match=t.MOD+"aircraft_match", active=t.MOD+"active",
            version=t.MOD+"version", rate="sim/time/sim_speed", cb_open=CB+"_open", motor=CB+"_amps",
            actuator="sim/operation/failures/rel_flap_act", handle=FLAPS,
            deployed="sim/flightmodel2/controls/flap1_deploy_ratio",
            surface="sim/flightmodel2/wing/flap1_deg", supply=t.MOD+"bus_noness_volts",
            dimmer="sim/cockpit2/electrical/instrument_brightness_ratio_auto",
            **{"lamp_"+key: "laminar/sr22/annunciators/flaps_"+key for key in ("up", "50", "100")})
LAMPS = ("lamp_up", "lamp_50", "lamp_100")
# Expected switch, physical extension and availability of the circuit.
STEPS = {"up": (0., 0., True), "half": (.5, .5, True), "full": (1., 1., True),
         "breaker": (1., 1., False), "inhibited": (0., 1., False), "back": (0., 0., True)}


def read(c):
    raw = c.api.get_batch(REFS.values())
    r = {k: raw[ref] for k, ref in REFS.items()}
    r["dimmer"], r["surface"], r["running"] = r["dimmer"][4], r["surface"][2:4], r["running"][0]
    if (r["paused"] or r["running"] or r["speed"] > .5 or r["rate"] != 1
            or not r["match"] or not r["active"] or r["version"] != c.args.version
            or len(r["surface"]) != 2 or any(not math.isfinite(x) for value in r.values()
                                              for x in (value if isinstance(value, list) else [value]))):
        raise RuntimeError("Lost stationary flap test conditions")
    return r


def check(phases):
    errors, motion = [], {}
    for key, (handle, ratio, live) in STEPS.items():
        if not phases.get(key):
            raise ValueError(f"Missing flap samples at {key}")
        steps = phases[key]
        end = steps[-1]
        if (len(steps) < 8 or steps[-1]["time"] - steps[0]["time"] < .6
                or any(not 0 <= b["time"]-a["time"] <= .25 for a, b in zip(steps, steps[1:]))):
            raise ValueError(f"Incomplete sampling at {key}")
        if any(abs(s["handle"] - handle) > .002 or abs(s["deployed"] - ratio) > .002
               or max(abs(v-32*ratio) for v in s["surface"]) > .2 for s in steps[-4:]):
            errors.append(f"{key} switch or 0/16/32-degree stop")
        if (end["supply"] < 20 or end["actuator"] != (0 if live else 6)
                or end["cb_open"] != int(not live) or abs(end["motor"]) > (.2 if live else .01)):
            errors.append(f"{key} circuit state")
        if end["dimmer"] < .05 or any(
                abs(s[lamp]-(s["dimmer"] if live and i/2 == ratio else 0.)) > .03
                for i, lamp in enumerate(LAMPS) for s in steps[-4:]):
            errors.append(f"{key} incorrect detent lamp")
        if key == "inhibited":
            if any(abs(s["deployed"]-1.) > .002 or abs(s["motor"]) > .01
                   or s["actuator"] != 6 or max(s[k] for k in LAMPS) > .01 for s in steps):
                errors.append("Moved, lit or drew current without FLAPS")
        if key in ("half", "full", "back"):
            moving = [s for s in steps if .07 < s["deployed"] < .93 and abs(s["deployed"]-.5) > .07]
            if len(moving) < 5 or any(max(s[k] for k in LAMPS) > .01 for s in moving):
                errors.append(f"{key} incomplete movement or lamp in transit")
            elif not 3 <= max(s["motor"] for s in moving) < 10:
                errors.append(f"{key} missing or excessive actuator load")
            reached = next((s for s in steps if abs(s["deployed"]-ratio) < .002), None)
            motion[key] = dict(to_stop_s=reached["time"]-steps[0]["time"] if reached else None,
                               peak_amps=max(s["motor"] for s in steps),
                               left_right_deg=max(abs(s["surface"][0]-s["surface"][1]) for s in steps))
            if motion[key]["left_right_deg"] > .2:
                errors.append(f"{key} asymmetric movement")
    return errors, motion


def exercise(c):
    c.api.require_datarefs(REFS.values())
    c.verify()
    first = read(c)
    cfg = c.log["flaps"] = dict(before=first, phases={}, refs=REFS)
    initial = first["handle"]
    if first["actuator"] or first["cb_open"] or initial not in (0., .5, 1.):
        raise RuntimeError("Expected powered flaps at a detent")

    def sample(label, command, seconds):
        c.verify()
        rows = cfg["phases"][label] = [read(c)]
        c.api.command(command, .1)
        until = time.monotonic() + seconds + 5.
        while rows[-1]["time"] - rows[0]["time"] < seconds:
            if time.monotonic() >= until:
                raise TimeoutError(f"Flap test stalled at {label}")
            time.sleep(.03)
            rows.append(read(c))
        end = rows[-1]
        print("flaps", label, end["handle"], end["surface"], [end[k] for k in LAMPS],
              end["actuator"], max(s["motor"] for s in rows), flush=True)

    try:
        sample("up", UP, 5.)
        sample("half", DOWN, 3.)
        sample("full", DOWN, 3.)
        sample("breaker", CB, 1.5)
        sample("inhibited", UP, 2.)
        sample("back", CB, 5.)
        errors, cfg["movement"] = check(cfg["phases"])
        return errors
    finally:
        c.verify()
        if c.api.get_scalar(REFS["cb_open"]) == 1:
            c.send(CB)
        if abs(c.api.get_scalar(FLAPS)-initial) > .002:
            c.send(UP, *([DOWN]*round(2*initial)))
            time.sleep(4.5)
        after = cfg["after"] = read(c)
        if after["cb_open"] or after["actuator"] or abs(after["handle"]-initial) > .002:
            raise RuntimeError("Flap breaker or handle not restored")
