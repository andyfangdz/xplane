"""Engine failure and start behaviour, one phase per run, on a trial copy.

Phases (--phase):
  flood      cold aircraft: over-prime, rich crank (weak firing, no start),
             POH clearing (pump off, cutoff, lever half, crank), then start,
             mixture in on the first firing or after --mixture-after seconds.
  unprimed   cold aircraft: no prime, crank, mixture in on firing: no start.
  mags       running on the runway: run-up at 2200 RPM, R / L / BOTH with no
             fault, then with a fouled plug (--plug), then a dead magneto.
  oil        6,000 ft cruise: oil pump failure; pressure, temperature, damage
             over time, then all the power there is until it seizes.
  induction  6,000 ft cruise: selected filter blockage, ALT AIR relief, the
             cost of ALT AIR unblocked.
  tank       6,000 ft cruise: the left tank nearly dry until the engine
             stops, then the right tank and the boost pump.
  speed      6,000 ft cruise: hours and oil used per simulated second at 1x
             and at 4x time acceleration.

Every run loads its own disposable flight on the trial aircraft given with
--acf and leaves the simulator paused. It writes only flight controls,
failures, the plugin's fault datarefs, tank contents and the time ratio, and
clears what it set. The trace and a summary go to <out>/engine_study.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import time

import takeoff as ground
import trial as t

ACT = t.ACT
MOD = t.MOD
PUMP = ground.PUMP
START = "sim/starters/engage_starter_1"
BAT = "sim/electrical/battery_"
MAG = "sim/magnetos/magnetos_"
OIL_PUMP = "sim/operation/failures/rel_oilpmp0"
FAILURE = "sim/operation/failures/rel_engfai0"
ALT_AIR = "laminar/sr22/alt_air_pull"
SELECTOR = "sim/cockpit2/fuel/fuel_tank_selector"
FUEL = t.WT + "fuel"
SPEED = "sim/time/sim_speed"
CLOCK = "sim/time/total_running_time_sec"

REFS = dict(
    time=CLOCK, paused=t.PAUSED, running="sim/flightmodel/engine/ENGN_running",
    throttle=t.THROTTLE, mixture=t.MIXTURE, key=ACT + "ignition_key", starter=ACT + "starter_hit",
    pump=ACT + "fuel_pump_on", selector=SELECTOR, fuel=FUEL, speed=SPEED,
    gauge_oil="sim/cockpit2/engine/indicators/oil_pressure_psi",
    native_ff="sim/cockpit2/engine/indicators/fuel_flow_kg_sec",
    pa="sim/flightmodel2/position/pressure_altitude",
)
FIELDS = ("rpm", "map_inhg", "shaft_pct", "power_loss", "roughness", "gph", "oil_f", "oil_psi",
          "native_oil_psi", "oil_delivery", "oil_temp_rise_f", "oil_damage", "seized", "oil_qt",
          "hours", "starvation", "induction_blockage", "induction_opening", "alt_air", "start_caught",
          "start_quality", "start_factor", "start_charge_s", "flooded", "underprimed", "prime_s",
          "feed_surge", "feed_air_s", "starved", "feed_loss", "ignition_loss", "dead_cylinders",
          "egt1_f", "egt2_f", "egt3_f", "egt4_f", "cht1_f", "cht2_f", "cht3_f", "cht4_f", "conflict",
          "active", "coupled")
REFS.update({k: MOD + k for k in FIELDS})
FAULTS = {MOD + "fault/plug": 0, MOD + "fault/magneto": 0, MOD + "fault/induction_block": 0,
          MOD + "fault/oil_leak_qt_h": 0}


class Card:
    def __init__(self, api, log):
        self.api = api
        self.log = log
        self.trace = log.setdefault("trace", [])
        self.phase = "load"

    def read(self):
        raw = self.api.get_batch(REFS.values())
        s = {}
        for key, name in REFS.items():
            v = raw[name]
            s[key] = (v[:2] if key == "fuel" else v[0]) if isinstance(v, list) else v
        s["phase"] = self.phase
        self.trace.append(s)
        return s

    def hold(self, phase, seconds, until=None, every=.2):
        """Sample for up to `seconds` of wall time, or until `until(s)`."""
        self.phase = phase
        end = time.monotonic() + seconds
        s = self.read()
        while time.monotonic() < end:
            if until and until(s):
                return s
            time.sleep(every)
            s = self.read()
        return s

    def mark(self, name, s=None):
        self.log.setdefault("marks", {})[name] = s or self.read()
        return self.log["marks"][name]

    def cmd(self, name, duration=.15):
        # The web API dropped the connection twice on a command in EN1;
        # one retry after a pause keeps a card going.
        try:
            self.api.command(name, duration)
        except Exception:  # noqa: BLE001 - the harness raises its own type
            time.sleep(1.)
            self.api.command(name, duration)
        time.sleep(duration + .05)

    # ----- loading -------------------------------------------------------
    def ground(self, acf, running):
        request = ground.request(acf)
        request["data"]["engine_status"]["all_engines"]["running"] = running
        self.load(request, acf)

    def cruise(self, acf):
        args = SimpleNamespace(alt=6000, lead=0, offset=0, climbing=False, acf=acf)
        self.load(t.request(args, dict(ktas=140)), acf)
        api = self.api
        api.command("sim/autopilot/servos_fdir_off", .2)
        api.set_dataref("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot", 29.92)
        api.set_dataref(t.AP + "altitude_dial_ft", 6000.0)
        for ref, value in ((t.THROTTLE, .72), (t.MIXTURE, .55)):
            api.set_dataref(ref, value)
        fuel = api.get_raw(FUEL)
        api.set_dataref(FUEL, [t.KG * 150, t.KG * 150] + [0.0] * (len(fuel) - 2))
        api.command("laminar/sr22/fuel_sel_left_select", .2)
        t.pause(api, False, 90)
        api.command("sim/autopilot/heading_sync", .2)
        api.command("sim/autopilot/heading", .2)
        api.command("sim/autopilot/altitude_hold", .2)
        api.command("sim/autopilot/servos_on", .2)
        self.mark("settled", self.hold("settle", 25))

    def load(self, request, acf):
        args = SimpleNamespace(baseline=False, acf=acf)
        self.log["request"] = request
        t.load(self.api, args, {"request": request, **self.log})
        self.api.refresh_catalogs()
        self.api.require_datarefs([*REFS.values(), *FAULTS])
        for name, value in FAULTS.items():
            self.api.set_dataref(name, value)

    # ----- phases --------------------------------------------------------
    def power_up(self):
        for n in ("1", "2"):
            self.cmd(BAT + n + "_on")
        # The aircraft's own selector drives the simulator's; a direct
        # write is overridden by it (the first flood run had no fuel).
        self.cmd("laminar/sr22/fuel_sel_left_select")
        self.api.set_dataref(t.THROTTLE, .05)
        self.api.set_dataref(t.MIXTURE, 0.)
        t.pause(self.api, False, 60)
        self.hold("power", 3)

    def crank(self, phase, seconds, advance=True, after=0.):
        """One starter pulse; bring the mixture in on the first firing, or
        once `after` seconds have passed whatever the engine does. One that
        does not catch gets cutoff and the pump off again."""
        self.cmd(MAG + "both_1")
        self.api.command(START, seconds)
        fired = None
        self.phase = phase
        begin = time.monotonic()
        end = begin + seconds + 1
        rich = False
        while time.monotonic() < end:
            s = self.read()
            if s["running"] and fired is None:
                fired = s
            if advance and not rich and (time.monotonic() - begin > after if after else s["running"]):
                rich = True
                self.api.set_dataref(t.MIXTURE, 1.)
            time.sleep(.1)
        if not (s["running"] and s["start_caught"]):
            self.api.set_dataref(t.MIXTURE, 0.)
            self.cmd(PUMP + "_off")
        after = self.hold(phase + "_after", 8)
        return dict(fired=fired is not None, caught=bool(after["start_caught"]),
                    rpm_after=after["rpm"], running_after=bool(after["running"]),
                    peak_factor=max(p["start_factor"] for p in self.trace if p["phase"] == phase),
                    flooded=bool(fired and fired["flooded"]), underprimed=bool(fired and fired["underprimed"]),
                    charge_s=fired["start_charge_s"] if fired else None)

    def prime(self, seconds):
        self.cmd(PUMP + "_boost")
        self.api.set_dataref(t.MIXTURE, 1.)
        self.hold("prime", seconds)
        self.api.set_dataref(t.MIXTURE, 0.)
        return self.hold("primed", 1)["prime_s"]

    def flood(self, after=0.):
        self.power_up()
        r = self.log["results"]
        r["prime_s"] = self.prime(12)
        r["rich_crank"] = self.crank("rich_crank", 3)
        # POH clearing: pump off and cutoff (the crank helper), power lever
        # half open, crank; mixture in when it fires, then power lever back.
        self.api.set_dataref(t.THROTTLE, .5)
        self.hold("drain", 5)
        r["clearing"] = self.crank("clearing", 10, after=after)
        self.api.set_dataref(t.THROTTLE, .1)
        s = self.hold("clearing_run", 15)
        r["oil_psi_rise"] = [(round(p["time"] - s["time"], 2), p["oil_psi"]) for p in self.trace
                             if p["phase"] in ("clearing", "clearing_after", "clearing_run")][::5]
        r["passed"] = (not r["rich_crank"]["caught"] and not r["rich_crank"]["running_after"]
                       and r["clearing"]["caught"]
                       and bool(s["running"]) and s["rpm"] > 500)

    def unprimed(self):
        self.power_up()
        r = self.log["results"]
        self.cmd(PUMP + "_boost")
        r["crank"] = self.crank("crank", 3)
        r["passed"] = not r["crank"]["caught"]

    def runup(self, label, target=2200):
        api = self.api
        lever = .3
        for _ in range(30):
            api.set_dataref(t.THROTTLE, lever)
            s = self.hold(label + "_set", 1)
            if abs(s["rpm"] - target) < 25:
                break
            lever = min(.8, max(.1, lever + (target - s["rpm"]) / 6000))
        out = {}
        for key, cmd in (("both", "both_1"), ("right", "right_1"), ("both2", "both_1"),
                         ("left", "left_1"), ("both3", "both_1")):
            self.cmd(MAG + cmd)
            s = self.hold(f"{label}_{key}", 6)
            window = [p for p in self.trace if p["phase"] == f"{label}_{key}"][-10:]
            out[key] = dict(rpm=sum(p["rpm"] for p in window) / len(window),
                            rpm_spread=max(p["rpm"] for p in window) - min(p["rpm"] for p in window),
                            egt=[s[f"egt{n}_f"] for n in range(1, 5)],
                            cht=[s[f"cht{n}_f"] for n in range(1, 5)],
                            roughness=s["roughness"], dead=s["dead_cylinders"])
        out["drop_right"] = out["both"]["rpm"] - out["right"]["rpm"]
        out["drop_left"] = out["both2"]["rpm"] - out["left"]["rpm"]
        out["difference"] = abs(out["drop_right"] - out["drop_left"])
        out["within_poh"] = max(out["drop_right"], out["drop_left"]) <= 175 and out["difference"] <= 50
        api.set_dataref(t.THROTTLE, .1)
        self.hold(label + "_idle", 4)
        return out

    def mags(self, plug):
        t.pause(self.api, False, 60)
        self.hold("warm", 10)
        r = self.log["results"]
        r["healthy"] = self.runup("healthy")
        self.api.set_dataref(MOD + "fault/plug", plug)
        r["fouled_plug"] = dict(plug=plug, **self.runup("fouled"))
        self.api.set_dataref(MOD + "fault/plug", 0)
        self.api.set_dataref(MOD + "fault/magneto", 1)
        self.cmd(MAG + "left_1")
        s = self.hold("dead_left", 6)
        r["dead_left_magneto"] = dict(rpm=s["rpm"], running=s["running"], dead=s["dead_cylinders"])
        self.cmd(MAG + "both_1")
        self.api.set_dataref(MOD + "fault/magneto", 0)
        self.hold("recovered", 5)
        r["passed"] = (r["healthy"]["within_poh"] and not r["fouled_plug"]["within_poh"]
                       and r["dead_left_magneto"]["dead"] == 4)

    def put(self, name, value):
        # The simulator drops a connection that has been idle for minutes,
        # and the API client repeats reads only. Writing twice is harmless.
        try:
            self.api.set_dataref(name, value)
        except Exception:  # noqa: BLE001 - the harness raises its own type
            self.api.set_dataref(name, value)

    def oil(self, seconds):
        """Fail the pump in cruise and leave the power alone until it is down
        to what level flight takes, then ask for all of it, and descend once
        that is not enough either, until the engine seizes."""
        r = self.log["results"]
        r["before"] = self.mark("before")
        self.put(OIL_PUMP, 6)
        start = self.hold("pump_failed", 20)["time"] - 20
        self.put(SPEED, 4)
        s = self.hold("pump_failed", seconds, until=lambda s: s["time"] - start > 240 and s["shaft_pct"] < 41)
        r["full_power_min"] = (s["time"] - start) / 60
        self.put(t.THROTTLE, 1.)
        self.put(t.MIXTURE, .7)
        self.hold("pump_failed", 2)
        s = self.hold("pump_failed", seconds, until=lambda s: s["seized"] or s["shaft_pct"] < 40)
        r["descent_min"] = (s["time"] - start) / 60
        self.api.command("sim/autopilot/vertical_speed", .2)
        self.put(t.AP + "vvi_dial_fpm", -500.)
        self.hold("pump_failed", seconds, until=lambda s: s["seized"] or s["pa"] < 1000)
        self.put(SPEED, 1)
        end = self.hold("after", 10)
        rows = [p for p in self.trace if p["phase"] == "pump_failed"]
        r["course"] = []
        for p in rows:
            if not r["course"] or p["time"] - start - r["course"][-1]["t"] >= 20:
                r["course"].append(dict(t=round(p["time"] - start, 1), **{k: p[k] for k in (
                    "oil_psi", "gauge_oil", "oil_f", "oil_temp_rise_f", "oil_damage", "power_loss", "roughness",
                    "rpm", "shaft_pct", "pa")}))

        def at(t, key):
            return next((c[key] for c in r["course"] if c["t"] >= t), None)

        r["seized_min"] = next(((p["time"] - start) / 60 for p in rows if p["seized"]), None)
        r["power_pct"] = {t: at(t, "shaft_pct") for t in (20, 120, 300, 600)}
        r["end"] = {k: end[k] for k in ("seized", "running", "rpm", "oil_damage", "pa")}
        r["passed"] = (r["before"]["oil_psi"] > 40 and any(c["oil_psi"] < 5 for c in r["course"])
                       and max(c["oil_temp_rise_f"] for c in r["course"]) > 5
                       # Five minutes in, the damage has only begun to show.
                       and at(300, "shaft_pct") is not None and at(300, "shaft_pct") > .8 * at(20, "shaft_pct")
                       and bool(end["seized"]) and not end["running"] and end["rpm"] < 100)
        self.put(OIL_PUMP, 0)

    def induction(self):
        api = self.api
        r = self.log["results"]
        api.set_dataref(ALT_AIR, 0.)
        r["normal"] = self.hold("normal", 15)
        api.set_dataref(MOD + "fault/induction_block", .6)
        r["blocked"] = self.hold("blocked", 20)
        api.set_dataref(ALT_AIR, 1.)
        r["alt_air_blocked"] = self.hold("alt_air_blocked", 20)
        api.set_dataref(MOD + "fault/induction_block", 0)
        r["alt_air_clear"] = self.hold("alt_air_clear", 20)
        api.set_dataref(ALT_AIR, 0.)
        r["normal_again"] = self.hold("normal_again", 15)
        keys = ("map_inhg", "rpm", "shaft_pct", "induction_opening", "alt_air")
        r["summary"] = {k: {f: r[k][f] for f in keys} for k in
                        ("normal", "blocked", "alt_air_blocked", "alt_air_clear", "normal_again")}
        r["passed"] = (r["blocked"]["map_inhg"] < r["normal"]["map_inhg"] - 2
                       and r["alt_air_blocked"]["map_inhg"] > r["blocked"]["map_inhg"] + 1)

    def tank(self):
        api = self.api
        r = self.log["results"]
        fuel = api.get_raw(FUEL)
        api.set_dataref(FUEL, [t.KG * 6 * .45, t.KG * 120] + [0.0] * (len(fuel) - 2))
        self.cmd("laminar/sr22/fuel_sel_left_select")
        s = self.hold("draining", 300, until=lambda p: not p["running"] or p["rpm"] < 1500)
        r["stopped"] = s
        r["lead_in"] = [{k: p[k] for k in ("time", "fuel", "rpm", "gph", "feed_surge", "feed_loss", "power_loss")}
                        for p in self.trace if p["phase"] == "draining"][-60::4]
        self.hold("windmill", 4)
        self.cmd("laminar/sr22/fuel_sel_right_select")
        self.cmd(PUMP + "_boost")
        s = self.hold("recovery", 40, until=lambda p: p["running"] and p["rpm"] > 2300 and not p["starved"])
        r["recovered"] = s
        r["passed"] = (bool(r["stopped"]["rpm"] < 2300 or not r["stopped"]["running"])
                       and bool(s["running"]) and s["rpm"] > 2300)
        self.cmd(PUMP + "_off")

    def speed(self):
        api = self.api
        r = self.log["results"]
        for ratio, wall in ((1, 30), (4, 8)):
            api.set_dataref(SPEED, ratio)
            a = self.hold(f"x{ratio}_start", 2)
            b = self.hold(f"x{ratio}", wall)
            sim_s = b["time"] - a["time"]
            r[f"x{ratio}"] = dict(sim_s=sim_s, wall_s=wall,
                                  hours_per_sim_s=(b["hours"] - a["hours"]) / sim_s,
                                  oil_qt_per_sim_h=(a["oil_qt"] - b["oil_qt"]) / sim_s * 3600,
                                  actual_ratio=sim_s / (wall + 2) if wall else None)
        api.set_dataref(SPEED, 1)
        one, four = r["x1"]["hours_per_sim_s"], r["x4"]["hours_per_sim_s"]
        r["ratio_of_rates"] = four / one if one else None
        r["passed"] = one > 0 and abs(four / one - 1) < .05


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", required=True, help="Trial aircraft file relative to the simulator root")
    parser.add_argument("--phase", required=True,
                        choices=("flood", "unprimed", "mags", "oil", "induction", "tank", "speed"))
    parser.add_argument("--plug", type=int, default=3, help="Fouled plug for the mags phase, 1-8")
    parser.add_argument("--oil-sec", type=float, default=180.)
    parser.add_argument("--mixture-after", type=float, default=0.)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(status="incomplete", phase=args.phase, acf=args.acf, results={})
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            card = Card(api, log)
            try:
                if args.phase in ("flood", "unprimed"):
                    card.ground(args.acf, False)
                    if args.phase == "flood":
                        card.flood(args.mixture_after)
                    else:
                        card.unprimed()
                elif args.phase == "mags":
                    card.ground(args.acf, True)
                    card.mags(args.plug)
                else:
                    card.cruise(args.acf)
                    if args.phase == "oil":
                        card.oil(args.oil_sec)
                    else:
                        getattr(card, args.phase)()
            finally:
                for name, value in ((OIL_PUMP, 0), (SPEED, 1), *FAULTS.items()):
                    try:
                        card.put(name, value)
                    except Exception as exc:
                        log.setdefault("cleanup_errors", []).append(repr(exc))
                try:
                    t.pause(api, True, 30)
                except Exception as exc:
                    log.setdefault("cleanup_errors", []).append(repr(exc))
        log["status"] = "passed" if log["results"].get("passed") else "failed"
        print(log["status"], json.dumps({k: v for k, v in log["results"].items()
                                         if k not in ("course", "lead_in", "oil_psi_rise")})[:1500], flush=True)
        return 0 if log["status"] == "passed" else 2
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out / "engine_study.json").write_text(json.dumps(log, indent=1, default=str), encoding="utf8")


if __name__ == "__main__":
    raise SystemExit(main())
