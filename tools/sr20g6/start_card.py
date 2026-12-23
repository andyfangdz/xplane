"""Cold start and run-up or warm restart in a disposable, stationary Field session.

Simulator measurements only. POH 11934-005 Reissue A pp 4-10/11, 4-13/14,
4-23 and section 2. No automatic start, engine writes or failure injection.
Both modes finish shut down and paused. The ground run advances the test
copy's service clock and consumes fuel. A warm restart begins with a running
aircraft, requires oil above 100 F, and verifies shutdown before cranking.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import time

import controls
from idle import LOW, HIGH
from lifecycle import verify_aircraft
import takeoff as ground
import trial as t
from release import VERSION


SELECT = "laminar/sr22/fuel_sel_left_"
MAG = "sim/magnetos/magnetos_"
START = "sim/starters/engage_starter_1"
GEN = "sim/electrical/generator_"
BAT = "sim/electrical/battery_"
STROBE = "sim/lights/strobe_lights_"
AV = "sim/systems/avionics_"
GAUGE = "sim/cockpit2/engine/indicators/"
REFS = {k: ground.REFS[k] for k in (
    "time", "paused", "running", "groundspeed", "local_x", "local_z", "gear", "brake",
    "applied", "valve", "throttle", "mixture", "pump", "prop_override", "throttle_override",
    "rpm", "power_loss", "version", "active", "aircraft_match", "path_override", "oat_c")}
REFS.update({k: t.MOD + k for k in ("coupled", "state_ok", "hours", "oil_qt", "oil_f", "parked")})
REFS.update(selector="laminar/sr22/fuel_selector_pos", tanks="sim/cockpit2/fuel/fuel_tank_selector",
            battery="sim/cockpit2/electrical/battery_on", generators="sim/cockpit2/electrical/generator_on",
            volts="sim/cockpit2/electrical/bus_volts", strobe="sim/cockpit2/switches/strobe_lights_on",
            avionics=t.REFS["avionics"], key=t.ACT+"ignition_key", starter=t.ACT+"starter_hit",
            ignition=t.ACT+"ignition_on", oil_psi=GAUGE+"oil_pressure_psi",
            engine_oil_psi="sim/flightmodel/engine/ENGN_oil_press_psi",
            field_rpm=t.MOD+"rpm", pressure=GAUGE+"fuel_pressure_psi",
            kg_s=GAUGE+"fuel_flow_kg_sec", rocker=ground.PUMP)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def probe_refs(api):
    """Optional observations for the systems trial. Keep the raw values separate."""
    refs = dict(raw_egt_f=t.OPTIONAL["egt_c"], raw_cht_f="sim/flightmodel2/engines/CHT_CYL_cel",
                pa_ft=t.REFS["pa_ft"], map_inhg=t.REFS["map_inhg"], shaft_pct=t.MOD+"shaft_pct",
                eis_map_inhg=t.MOD+"eis_map_inhg", eis_map_rests=t.MOD+"eis_map_rests",
                speed="sim/time/sim_speed", rate="sim/time/ground_speed", replay="sim/operation/prefs/replay_mode")
    if t.MOD+"ground_map_weight" in api.datarefs:
        refs.update(native_kg_s=t.REFS["fuel_kg_s"], tank_kg="sim/flightmodel/weight/m_fuel",
                    **{k: t.MOD+k for k in ("map_scale", "ground_map_scale", "ground_map_weight",
                                           "bsfc_ratio", "eis_used_gal")})
    for k in ("egt_cruise_weight", "egt_ground_weight", "eis_map_offset",
              "warm_film", "wet_reserve", "start_caught"):
        if t.MOD+k in api.datarefs:
            refs[k] = t.MOD+k
    for name in ("cht", "egt"):
        for i in range(1, 5):
            key = f"{name}{i}_f"
            refs[key] = t.MOD+key
    return refs


def measured_probes(values):
    """Same simulator channels as the running plugin, from Celsius arrays."""
    require(isinstance(values, list) and len(values) >= 4 and all(map(math.isfinite, values[:4])),
            "Expected four native probe measurements")
    return [v*1.8+32. for v in values[:4]]


def check_probe_options(args):
    if args.probes and (args.version != 139 or not t.field_trial(args.acf, 139)):
        raise ValueError("--probes requires a separate 1.39 systems trial")
    if args.warmup_rpm != 1600 and (not args.probes or not args.warmup or args.hot_hold or args.measure_charge):
        raise ValueError("Use lower speeds with --probes --warmup without a hot hold or charge test")
    soak = getattr(args, "soak_seconds", 0)
    direct = getattr(args, "direct_warmup", False)
    heated = getattr(args, "heated_restart", False)
    if getattr(args, "hot_oil", False) and (not heated or getattr(args, "moderate_heat", False)):
        raise ValueError("Use --hot-oil with --heated-restart and without --moderate-heat")
    if getattr(args, "moderate_heat", False) and not heated:
        raise ValueError("Use --moderate-heat with --heated-restart")
    if (soak or direct or heated) and (not args.probes or not args.warmup or args.hot_hold or args.measure_charge):
        raise ValueError("Restart soak and direct acquisition require the separate two-minute probe test")
    if getattr(args, "lean_hold", False) and (not args.probes or not args.warmup or args.warm_restart
            or args.warmup_rpm != 1600 or args.hot_hold or args.measure_charge):
        raise ValueError("Use --lean-hold on a cold 1,600 RPM probe comparison")
    if getattr(args, "prompt_throttle", False) and not (
            heated and args.warmup_rpm == 1600 and 1. <= args.crank_sec <= 1.5):
        raise ValueError("Prompt throttle requires a heated 1,600 RPM restart and a short diagnostic pulse")
    if heated and (not args.warm_restart or not direct or not args.soak_seconds):
        raise ValueError("A heated restart needs --warm-restart, --direct-warmup and --soak-seconds")
    # Keep the extended, monitored cool-down on heated tests only.
    # The same live oil, parked-engine and clock guards cover every sample.
    limit = 720 if heated else 90
    if soak and (not args.warm_restart or not 1 <= soak <= limit):
        raise ValueError(f"Use 1 to {limit} soak seconds after a warm shutdown")
    targets = (1000, 1200, 1600) if heated else (1600,)
    if direct and (args.warm_restart != heated or args.warmup_rpm not in targets):
        raise ValueError("Use 1,600 for cold direct acquisition or 1,000, 1,200 or 1,600 for a heated restart")


def settled_for_heat(rows):
    """Wait for initial wheel motion to settle before applying run-up power."""
    if not rows:
        return False
    end = last = rows[-1]["time"]
    for p in reversed(rows):
        if (p["phase"] != "warm_idle" or not 0. <= p["groundspeed"] < .0015
                or not min(p["brake"], p["applied"]) > .97 or not p["throttle"] < .01
                or not 0. <= last-p["time"] < .55):
            return False
        if end-p["time"] >= 2.:
            return True
        last = p["time"]
    return False


def soak_parked(p):
    # A propeller can rock by a fraction of an RPM after first hitting
    # zero. Use the ordinary parked limit, then require zero at restart.
    require(p["active"] and p["parked"] and not p["running"] and abs(p["field_rpm"]) < 1.
            and p["mixture"] < .01 and p["oil_f"] > 100
            and not any(p["battery"]+p["generators"])
            and not any(p[k] for k in ("key", "starter", "pump", "avionics", "coupled")),
            "Stopped engine changed during soak")
    return p["field_rpm"] == 0.


def charge_response(log):
    """Compare measured BAT 1 current to the change in stored charge.

    The first sample after both generators come on is the time origin.
    The earlier clock and initial charge differ on a warm restart.
    Include the final stationary idle in the ordinary two-minute run.
    """
    trace = log["trace"]
    start = next((i for i, row in enumerate(trace) if row["phase"] == "post_start"), None)
    require(start and log["starter_seen"] and log["warmup"], "No start to review")
    crank = [s for s in trace[:start] if s["phase"] in ("crank", "pressure")]
    require(crank and any(s["starter_amps"] > 90. and s["bat1_amps"] < -90. for s in crank),
            "No BAT 1 starter load")
    first = trace[start]
    prior = trace[start-1]
    require(prior["generators"] == [0, 0] and prior["bat1_amps"] < -1. and prior["phase"] == "acquire_1000"
            and 0. <= first["time"]-prior["time"] <= 1.8 and first["bat1_amps"] > 1.,
            "No charge transition")
    post = []
    for s in trace[start:]:
        if s["phase"] in ("shutdown", "restore"):
            break
        require(s["phase"] in ("post_start", "acquire_1600", "warmup", "idle") and s["running"]
                and s["battery"] == [1, 1] and s["generators"] == [1, 1] and s["alt1_online"]
                and s["alt2_online"] and not s["starter_amps"] and not s["external_amps"]
                and 27.2 < s["m1_volts"] < 28.1 and 0. < s["bat1_amps"] <= 25.
                and s["alt1_amps"] > s["bat1_amps"] and s["alt2_amps"] > 0. and not s["bat1_alert"]
                and 0. < s["bat1_charge_pct"] <= 100., "Lost regulated BAT 1 conditions")
        post.append(s)
    require(post and post[-1]["time"]-first["time"] >= 121.5, "Incomplete BAT 1 recovery")
    expected = first["bat1_charge_pct"]
    error_pct = 0.
    for a, b in zip(post, post[1:]):
        dt = b["time"]-a["time"]
        require(0. <= dt <= 1., "Unresolved charging interval")
        # Integrate the observed ammeter using the same nominal capacity
        # as the electrical model. The clock and amps are separate reads.
        expected = min(100., expected+.95*dt*(a["bat1_amps"]+b["bat1_amps"])*.5/(36.*11.))
        error_pct = max(error_pct, abs(expected-b["bat1_charge_pct"]))
    require(error_pct < .03, "Charge change does not match BAT 1 current")
    windows = {}
    for t in (3, 6, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 300, 420):
        if t+1.5 > post[-1]["time"]-first["time"]:
            continue
        values = []
        for dt in (-1, 0, 1):
            s = min(post, key=lambda v: abs(v["time"]-first["time"]-t-dt))
            require(abs(s["time"]-first["time"]-t-dt) <= .51, "Missing ammeter sample")
            values.append(s["bat1_amps"])
        windows[str(t)] = sorted(values)[1]
    return dict(measured_a=windows, start_pct=first["bat1_charge_pct"], end_pct=post[-1]["bat1_charge_pct"],
                max_error_pct=error_pct, pulse_a=max(s["starter_amps"] for s in crank),
                last_discharge_s=first["time"]-prior["time"])


def mag_results(windows):
    rpm = {k: fmean(x["rpm"] for x in rows) for k, rows in windows.items()}
    drops = {side: rpm["both_"+side] - rpm[side] for side in ("right", "left")}
    differential = abs(rpm["right"] - rpm["left"])
    return dict(rpm=rpm, drops=drops, differential=differential,
                passes=all(0 < x <= 175 for x in drops.values()) and differential <= 50)


class Card:
    def __init__(self, api, args, log):
        self.api, self.args, self.log = api, args, log
        self.refs = log["sample_refs"] = dict(REFS)
        if args.version >= 117:
            self.refs["guard"] = t.MOD + "fuel_guard_open"
            self.refs.update({k: t.MOD+k for k in (
                "oil_supply", "starvation", "governor_failure", "native_oil_psi", "fuel_psi",
                "intake_fuel", "warm_charge", "prime_s", "crank_s", "starter_cooldown_s", "start_roughness",
                "fouling", "roughness", "oil_25_seconds") if t.MOD+k in api.datarefs})
        self.trace = log["trace"] = []
        self.origin = None
        self.live = False
        self.tank = 1  # the tank that must feed while running; None during a change
        self.warm = getattr(args, "warm_restart", False)
        self.ratio = getattr(args, "idle_ratio", None)
        if getattr(args, "warmup", False):
            self.refs["map_inhg"] = t.REFS["map_inhg"]
            if getattr(args, "measure_charge", False):
                self.refs.update({k: t.MOD+k for k in ("starter_amps", "external_amps", "bat1_alert",
                                                        "alt1_online", "alt2_online")})
            if args.version >= 138:
                self.refs["eis_oil_psi"] = t.MOD+"eis_oil_psi"
                self.refs["pump_oil_psi"] = t.MOD+"oil_psi"
                self.refs["oil_alert"] = t.MOD+"oil_pressure_alert"
            self.refs.update({k: t.MOD+k for k in (
                "m1_volts", "bat1_amps", "alt1_amps", "alt2_amps", "bat1_charge_pct",
                "cht1_f", "cht2_f", "cht3_f", "cht4_f", "egt1_f", "egt2_f", "egt3_f", "egt4_f")})
        if getattr(args, "probes", False):
            self.refs.update(probe_refs(api))
        if self.ratio is not None:
            self.refs.update(low_ratio=LOW, high_ratio=HIGH)
        if getattr(args,"intake",False):
            self.refs.update(restricted=t.MOD+"intake_restricted",bypass=t.MOD+"intake_bypassed",
                             mp=t.MOD+"map_inhg",alt_air="laminar/sr22/alt_air_pull",
                             alt_static="sim/cockpit2/switches/alternate_static_air_ratio")

    def read(self, phase, check=True):
        raw = self.api.get_batch(self.refs.values())
        s = {k: raw[r] for k, r in self.refs.items()}
        if "tank_kg" in s:
            tanks = s["tank_kg"]
            require(isinstance(tanks, list) and len(tanks) >= 2 and all(math.isfinite(v) for v in tanks[:2]),
                    "Missing native fuel mass")
            s["tank_kg"] = sum(tanks[:2])
        for k, v in s.items():
            if k in ("raw_egt_f", "raw_cht_f"):
                s[k] = measured_probes(v)
            elif isinstance(v, list):
                s[k] = v[:2] if k in ("battery", "generators") else v[:3] if k in ("gear", "volts") else v[0]
        s.update(phase=phase, gph=s["kg_s"]*3600/(6*t.KG))
        if self.origin:
            s["drift_m"] = math.hypot(*(s[k] - self.origin[k] for k in ("local_x", "local_z")))
        if not self.trace or phase != self.trace[-1]["phase"]:
            print(phase, *(f"{k}={s[k]:.2f}" for k in
                          ("time","rpm","oil_psi","oil_f","gph","throttle","mixture","key")), flush=True)
        self.trace.append(s)
        if check:
            if "raw_egt_f" in s:
                require(s["speed"] == 1 and s["rate"] == 1 and not s["replay"], "Probe clock changed")
            require(s["version"] == self.args.version and not s["paused"] and not s["path_override"],
                    "Unexpected plugin, pause or path override")
            if self.origin:
                require(s["gear"] == [1,1,1] and s["groundspeed"] < .25 and s["drift_m"] < .5
                        and s["applied"] > .97, "Aircraft moved or brakes released")
                require(s["rpm"] < 2600 and s["oil_psi"] <= 115 and s["oil_f"] < 235,
                        "Run-up guard exceeded")
            if self.live:
                require(s["running"] and s["active"] and s["coupled"] and
                        s["throttle_override"] and s["prop_override"] and s["oil_psi"] >= 25
                        and not s["starter"] and self.tank in (None, s["tanks"]), "Lost running conditions")
        return s

    def wait(self, phase, limit, test, interval=.15):
        start = self.trace[-1]["time"] if self.trace else 0.
        checked = start
        deadline = time.monotonic() + 2*limit + 6
        while time.monotonic() < deadline:
            time.sleep(interval)
            s = self.read(phase)
            elapsed = s["time"] - start
            # Batch reads use worker sockets. During longer waits also
            # check the pilot's connection before any control callback.
            # Only GET can reconnect and retry. Never replay a write.
            if limit >= 15. and s["time"] - checked >= 5.:
                require(self.api.get_scalar(t.MOD+"version") == self.args.version,
                        f"Trial changed during {phase}")
                checked = s["time"]
            if test(s, elapsed):
                return s
            if elapsed >= limit:
                break
        raise TimeoutError(f"{phase} did not converge")

    def cmd(self, name):
        self.api.command(name, .15)
        time.sleep(.18)

    def preflight(self):
        api = self.api
        api.require_datarefs([*self.refs.values(), controls.LOCK, *controls.FOREIGN])
        commands = [START, MAG+"both_1", MAG+"right_1", MAG+"left_1", MAG+"off_1",
                    SELECT+"select", SELECT+"off", ground.PUMP+"_boost", ground.PUMP+"_off"]
        if "guard" in self.refs:
            commands.append(t.MOD+"fuel_release")
        for prefix in (BAT+"1_", BAT+"2_", GEN+"1_", GEN+"2_", AV, STROBE):
            commands.extend([prefix+"off", prefix+"on"])
        require(all(k in api.commands for k in commands), f"Missing commands {set(commands)-api.commands.keys()}")
        require(not any(api.get_batch([controls.LOCK, *controls.FOREIGN]).values()), "Conflicting override")
        require(api.get_scalar(t.PAUSED) == 1 and api.get_scalar(t.MOD+"version") == self.args.version,
                "Wrong version or missing pause")
        verify_aircraft(api, self.args.acf)
        t.pause(api, False, 15)
        if self.warm:
            self.warm_shutdown()
            return
        s = self.wait("cold", 45, lambda p, dt: p["time"] >= 18 and p["parked"] and
                      p["field_rpm"] == 0 and p["gear"] == [1,1,1], .35)
        self.log["initial"] = s
        require(s["active"] and s["state_ok"] and s["aircraft_match"] and s["applied"] > .97 and
                s["groundspeed"] < .1 and not any(s["battery"]+s["generators"]) and
                not any(s[k] for k in ("running","pump","key","starter","tanks","avionics","selector",
                                       "coupled","strobe","throttle_override","prop_override")) and
                max(s["throttle"], s["mixture"]) < .01, "Expected stationary cold-and-dark aircraft")
        self.origin = s

    def heat_before_stop(self):
        """Generate hot engine conditions with the running engine in this load."""
        # All three use the same 1,600 RPM controller and engine
        # guards. The long oil warm-up needs more time to cool at
        # idle. No temperature is ever written.
        hot = getattr(self.args, "hot_oil", False)
        if hot:
            oil, head, minimum, cooled = 186., 350., 170., 315.
        elif getattr(self.args, "moderate_heat", False):
            oil, head, minimum, cooled = 150., 296., 140., 292.
        else:
            oil, head, minimum, cooled = 166., 322., 155., 315.
        self.set_rpm(1600)

        def hold(p, dt):
            require(1400 < p["rpm"] < 1800 and p["mixture"] >= .99 and p["key"] == 3
                    and p["generators"] == [1, 1] and not p["pump"]
                    and abs(p["oat_c"]-20.) <= 1.5 and p["oil_f"] < 200.
                    and all(0. < v < 380. for v in p["raw_cht_f"]), "Preheat conditions lost")
            if abs(p["rpm"]-1600) > 20.:
                delta = min(.008, max(-.008, .00006*(1600.-p["rpm"])))
                self.api.set_dataref(t.THROTTLE, max(0., min(.8, p["throttle"]+delta)))
            return dt >= 30 and p["oil_f"] >= oil and fmean(p["raw_cht_f"]) >= head

        self.log["heated"] = self.wait("preheat", 760 if hot else 410, hold, .32)
        self.api.set_dataref(t.THROTTLE, 0.)

        def cool(p, dt):
            require(p["mixture"] >= .99 and p["oil_f"] > minimum and p["key"] == 3
                    and all(0. < v < 380. for v in p["raw_cht_f"]), "Hot idle conditions lost")
            return (dt >= 20. and 680. <= p["rpm"] <= 780. and p["throttle"] < .01
                    and fmean(p["raw_cht_f"]) <= cooled)

        return self.wait("hot_idle", 220 if hot else 105, cool, .25)

    def warm_shutdown(self):
        # Use the same running runway start as the idle diagnostic. Never heat
        # the oil by writing a temperature, and do not reload between phases.
        s = self.wait("warm_initial", 14, lambda p, dt: p["time"] >= 4 and p["gear"] == [1,1,1]
                      and p["groundspeed"] < .1 and p["applied"] > .97)
        self.log["initial"] = s
        require(s["active"] and s["state_ok"] and s["aircraft_match"] and s["running"] and
                s["coupled"] and s["selector"] == s["tanks"] == 1 and s["key"] == 3 and
                s["mixture"] >= .99 and s["battery"] == [1,1] and not s["starter"],
                "Expected a parked, running aircraft with BOTH selected")
        self.origin = s
        self.live = True
        self.cmd(ground.PUMP+"_off")
        self.api.set_dataref(t.THROTTLE, 0.)
        heating = getattr(self.args, "heated_restart", False)
        s = self.wait("warm_idle", 85 if heating else 30, lambda p, dt: dt >= 8 and 500 < p["rpm"] < 1000
                      and p["oil_f"] > 100 and not p["pump"] and p["throttle"] < .01
                      and (not heating or settled_for_heat(self.trace)))
        if heating:
            s = self.heat_before_stop()
        self.log["warm_idle"] = s
        self.shutdown()
        for cmd in (AV+"off", GEN+"1_off", GEN+"2_off", STROBE+"off",
                    MAG+"off_1", BAT+"1_off", BAT+"2_off"):
            self.cmd(cmd)
        # The key and electrical controls must be off. Keep fuel selected as
        # in the normal shutdown procedure. The final cleanup also closes it.
        s = self.wait("warm_stopped", 25, lambda p, dt: p["parked"] and p["field_rpm"] == 0 and
                      p["oil_psi"] < 1 and p["mixture"] < .01 and p["throttle"] < .01 and
                      not any(p["battery"] + p["generators"]) and not any(p[k] for k in
                      ("key","starter","running","pump","avionics","strobe","coupled",
                       "throttle_override","prop_override")))
        if getattr(self.args, "soak_seconds", 0):
            self.log["soak_start"] = s

            def parked(p, dt):
                return soak_parked(p) and dt >= self.args.soak_seconds

            s = self.wait("soak", self.args.soak_seconds+3, parked, .25)
        self.log["warm_stopped"] = s
        require(s["oil_f"] > 100 and s["tanks"] == 1, "Warm restart conditions lost")

    def start(self):
        api = self.api
        self.cmd(SELECT+"select")
        for n in ("1", "2"):
            self.cmd(BAT+n+"_on")
        self.cmd(STROBE+"on")
        api.set_dataref(t.THROTTLE, .05)  # Fractional lever estimate for a cracked throttle.
        api.set_dataref(t.MIXTURE, 0.)
        self.cmd(ground.PUMP+"_boost")
        self.wait("power", 5, lambda s, dt: s["battery"] == [1,1] and not any(s["generators"]) and
                  max(s["volts"]) > 20 and s["strobe"] and s["selector"] == s["tanks"] == 1 and
                  s["pump"] and s["rocker"] == 1 and s["mixture"] < .01 and not s["running"])
        if not self.warm:
            self.prime()
        self.crank()

    def prime(self):
        api = self.api
        api.set_dataref(t.MIXTURE, 1.)
        start_time = self.trace[-1]["time"]
        def primed(s, dt):
            if not 3.4 <= dt <= 5 or s["gph"] <= 0 or s["pressure"] <= 0 or s["running"]:
                return False
            last = [p["gph"] for p in self.trace if p["phase"] == "prime" and s["time"]-p["time"] <= .9]
            return len(last) >= 3 and max(last)-min(last) <= .05
        prime = self.wait("prime", 5, primed)
        api.set_dataref(t.MIXTURE, 0.)
        self.log["prime"] = prime
        self.log["prime_elapsed_sec"] = prime["time"] - start_time
        self.wait("cutoff", 2, lambda s, dt: s["mixture"] < .01 and not s["running"])

    def crank(self):
        api = self.api
        self.cmd(MAG+"both_1")
        if self.args.rich_crank:
            api.set_dataref(t.MIXTURE, 1.)
        before = self.read("ready")
        require(before["key"] == 3 and not before["running"] and not before["starter"], "Unexpected key")
        if self.warm:
            since_stop = [r for r in self.trace if r["time"] >= self.log["warm_stopped"]["time"]]
            require(before["oil_f"] > 100 and before["field_rpm"] == 0 and
                    all(p["mixture"] < .01 and p.get("prime_s", 0.) < .05 for p in since_stop),
                    "Warm or unprimed start condition lost")
            self.log["prime_elapsed_sec"] = 0.
            self.log["warm_ready"] = before
        # One bounded native starter pulse. Never synthesize a running engine.
        # A complete flight can have both a primed cold start and an
        # unprimed restart in this trace. Neither the fuel check nor
        # evidence of starter engagement may cross between attempts.
        first = len(self.trace)
        api.command(START, self.args.crank_sec)
        fired = self.wait("crank", self.args.crank_sec+1, lambda s, dt: s["running"], .025)
        self.log["fired"] = fired
        if self.warm:
            require(all(p["mixture"] < .01 and p.get("prime_s", 0.) < .05
                        for p in self.trace[first:] if p["phase"] == "crank"), "Mixture advanced before restart")
        if not self.args.rich_crank:
            for value in (.35, .70, 1.):
                api.set_dataref(t.MIXTURE, value)
                time.sleep(.08)
        def pressure(row, elapsed):
            pressure_ok = row["running"] and row["oil_psi"] >= 25
            if (getattr(self.args, "prompt_throttle", False) and pressure_ok and row["mixture"] > .99
                    and "advance" not in self.log):
                # Diagnostic only. Separate early power acquisition from
                # changes to the engine or the probe constants. The lever
                # remains cracked until firing and measured oil pressure.
                self.log["advance"] = row
                api.set_dataref(t.THROTTLE, .34)
            return pressure_ok and not row["starter"] and row["rpm"] > 500 and row["coupled"]

        s = self.wait("pressure", 10, pressure, .08)
        run = [r for r in self.trace[first:] if r["phase"] in ("crank", "pressure")]
        self.log["starter_seen"] = any(r["starter"] for r in run)
        self.log["max_crank_sec"] = max((r["crank_s"] for r in run if "crank_s" in r), default=None)
        rise = next(r for r in run if r["time"] >= fired["time"] and r["oil_psi"] >= 25)
        self.log["pressure_25psi_sec_after_fire"] = rise["time"] - fired["time"]
        require(self.log["pressure_25psi_sec_after_fire"] <= 10 and s["mixture"] > .99,
                "Oil pressure or mixture check failed")
        self.live = True
        # Compare the early throttle advance in the recordings without
        # changing starter, fuel, oil pressure or test acquisition guards.
        self.set_rpm(self.args.warmup_rpm if getattr(self.args, "direct_warmup", False) else 1000)
        self.cmd(ground.PUMP+"_off")
        for n in ("1", "2"):
            self.cmd(GEN+n+"_on")
        self.cmd(AV+"on")
        post = self.wait("post_start", 5, lambda p, dt: p["avionics"] and not p["pump"] and
                         p["generators"] == [1,1] and dt > 1)
        self.log["post_start"] = post

    def set_rpm(self, target):
        previous = self.trace[-1]["rpm"]
        stable = 0

        def adjust(s, dt):
            nonlocal previous, stable
            delta = target - s["rpm"]
            stable = stable+1 if abs(delta) < 30 and abs(s["rpm"]-previous) < 15 else 0
            correction = .00012*delta - .00008*(s["rpm"]-previous)
            previous = s["rpm"]
            if not stable:
                lever = s["throttle"] + min(.045, max(-.045, correction))
                self.api.set_dataref(t.THROTTLE, max(0., min(.8, lever)))
            return stable >= 4
        return self.wait(f"acquire_{target}", 26, adjust, .32)

    def warmup(self):
        """Compare a cold start or a separate warm restart at the same RPM."""
        target = self.args.warmup_rpm
        # A separate fixed-lever comparison. Only change the pilot input
        # after a normal start, before settling the requested power.
        mix = .92 if getattr(self.args, "lean_hold", False) else 1.
        if mix != 1.:
            self.api.set_dataref(t.MIXTURE, mix)
        self.set_rpm(target)
        since = self.log["warm_stopped"]["time"] if self.warm else self.log["initial"]["time"]
        start = next(row["time"] for row in self.trace if row["time"] > since and row["rpm"] >= 500.)

        def control(s, mixture):
            require(abs(s["rpm"]-target) < 200 and s["generators"] == [1, 1] and not s["pump"]
                    and s["avionics"] and abs(s["mixture"]-mixture) < .01 and abs(s["oat_c"]-20.) <= 1.5
                    and all(0 < s[f"cht{i}_f"] < 410 for i in range(1, 5)),
                    "Warm-up condition lost")
            if self.args.version >= 138:
                require(25 <= s["eis_oil_psi"] <= 115 and 25 <= s["pump_oil_psi"] <= 115
                        and abs(s["eis_oil_psi"] - s["pump_oil_psi"]) < 2.,
                        "Warm-up oil indications disagree")
            if abs(s["rpm"]-target) > 20:
                delta = min(.008, max(-.008, .00006*(target-s["rpm"])))
                self.api.set_dataref(t.THROTTLE, max(0., min(.8, s["throttle"]+delta)))

        hot = self.args.hot_hold
        warm_since = None

        def settled(s, _):
            nonlocal warm_since
            control(s, mix)
            if s["oil_f"] >= 79.*1.8+32.:
                warm_since = warm_since or s["time"]
            else:
                warm_since = None
            ready = warm_since is not None and s["time"]-warm_since >= 10
            return s["time"]-start >= 124 and (not hot or ready or s["time"]-start >= 420)

        end = self.wait("warmup", 430 if hot else 130, settled, .22)
        if mix != 1.:
            self.api.set_dataref(t.MIXTURE, 1.)
            self.wait("rich_restored", 3, lambda p, dt: dt >= .5 and p["mixture"] > .99)
        if hot:
            self.log["hot_reached"] = warm_since is not None and end["time"]-warm_since >= 10
            print("End of hold", end["time"]-start, "s, oil", end["oil_f"], "F", flush=True)
        if self.args.hot_mixture and self.log["hot_reached"]:
            # Explore the unknown mixture of the recorder comparison. Move
            # only the pilot controls. Return to full rich before reducing RPM.
            for index, fraction in enumerate((1., .9, .8, .7, .6, 1.)):
                self.api.set_dataref(t.MIXTURE, fraction)
                def hold(s, elapsed):
                    control(s, fraction)
                    return elapsed >= 20.
                self.wait(f"thermal_{index}", 22., hold, .22)
        self.idle()

    def runup(self):
        self.set_rpm(2200)
        windows = {}
        for phase, side in (("both_right","both"), ("right","right"), ("both_left","both"),
                            ("left","left"), ("recovery","both")):
            self.cmd(MAG+side+"_1")
            end = self.wait(phase, 6, lambda s, dt: dt >= 4.5)
            rows = windows[phase] = [s for s in self.trace if s["phase"] == phase and
                                     end["time"]-s["time"] <= 1.5]
            require(len(rows) >= 4 and all(s["key"] == end["key"] and s["mixture"] > .99 and
                    abs(s["throttle"] - windows["both_right"][0]["throttle"]) < .002 for s in rows),
                    "Unstable run-up controls")
            print(phase, "key", end["key"], "rpm", round(fmean(s["rpm"] for s in rows)), flush=True)
        checks = self.log["magnetos"] = mag_results(windows)
        checks["oil_psi"] = {k: fmean(x["oil_psi"] for x in rows) for k, rows in windows.items()}
        keys = {name: group[-1]["key"] for name, group in windows.items()}
        checks["keys"] = keys
        require({keys["left"],keys["right"]} == {1,2} and all(keys[k] == 3 for k in
                ("both_left","both_right","recovery")), "Magneto switch readback mismatch")
        require(all(abs(checks["rpm"][k] - 2200) <= 50 for k in ("both_left","both_right","recovery")),
                "Run-up RPM unstable")
        if getattr(self.args,"capture_log",None):
            import capture
            self.log["captures"]={}
            self.cmd(t.MOD+"start_log")
            try:
                time.sleep(.45)
                capture.screenshot(self.api, self.args.capture_log/"Output/screenshots",
                                   self.args.out,"runup",self.log,paused=False)
            finally:
                self.cmd(t.MOD+"start_log")
        if getattr(self.args,"intake",False):
            normal=self.read("intake_normal")
            require(not any(normal[k] for k in ("alt_air","restricted","alt_static")), "Check air controls")
            try:
                self.cmd(t.MOD+"intake_blockage")
                blocked=self.wait("intake_blocked",6,lambda s,dt: dt>=4)
                self.cmd("sim/altair/alternate_air_on_1")
                bypass=self.wait("intake_bypass",6,lambda s,dt: dt>=4)
                # Alternate induction has its own native pressure loss. Compare
                # like with like, then separately check normal inlet recovery.
                require(blocked["restricted"] and bypass["restricted"], "Restriction unavailable")
                self.cmd(t.MOD+"intake_blockage")
                alt=self.wait("alternate_unrestricted",6,lambda s,dt: dt>=4)
                self.cmd("sim/altair/alternate_air_off_1")
                normal2=self.wait("normal_unrestricted",6,lambda s,dt: dt>=4)
                phases={"normal":normal,"blocked":blocked,"bypass":bypass,"alt_open":alt,"normal_return":normal2}
                self.log["intake"]={k:{r:s[r] for r in ("mp","rpm","alt_air","alt_static","throttle","restricted","bypass")}
                                    for k,s in phases.items()}
                require(all(not s["alt_static"] and abs(s["throttle"]-normal["throttle"])<.002
                            for s in phases.values()), "Throttle or static source changed")
                require(not blocked["bypass"] and bypass["bypass"] and alt["alt_air"] and not alt["restricted"]
                        and blocked["mp"] < normal["mp"]-.5 and bypass["mp"] > blocked["mp"]+.5
                        and abs(bypass["mp"]-alt["mp"])<.6 and abs(normal2["mp"]-normal["mp"])<.6,
                        "Intake bypass or primary pressure did not recover")
            finally:
                if self.api.get_scalar(self.refs["restricted"]): self.cmd(t.MOD+"intake_blockage")
                if self.api.get_scalar(self.refs["alt_air"]): self.cmd("sim/altair/alternate_air_off_1")
            restored=self.wait("intake_recovered",4,lambda s,dt: dt>=1)
            require(not any(restored[k] for k in ("alt_air","restricted","bypass","alt_static")), "Air controls")
        self.idle()

    def idle(self):
        if self.ratio is not None:
            self.log["ratios_before"] = self.api.get_batch([LOW, HIGH])
            for ref in (LOW, HIGH):
                self.api.set_dataref(ref, self.ratio)
        self.api.set_dataref(t.THROTTLE, 0.)
        def summarize(end, duration):
            rows = [p for p in self.trace if p["phase"] == "idle" and end["time"]-p["time"] <= duration]
            rpm = [p["rpm"] for p in rows]
            require(len(rpm) >= 8 and rows[-1]["time"]-rows[0]["time"] >= duration-.6,
                    "Short idle measurement window")
            require(all(p["throttle"] < .01 and p["mixture"] > .99 and not p["pump"] for p in rows),
                    "Unexpected idle power controls")
            if self.ratio is not None:
                require(all(abs(p[k]-self.ratio) <= .001 for p in rows for k in ("low_ratio","high_ratio")),
                        "Idle ratio mismatch")
            change = fmean(rpm[len(rpm)//2:])-fmean(rpm[:len(rpm)//2])
            return dict(low=min(rpm), mean=fmean(rpm), high=max(rpm), count=len(rpm),
                        start=rows[0]["time"], end=end["time"], half_delta_rpm=change,
                        oil_f=fmean(p["oil_f"] for p in rows), oil_psi=fmean(p["oil_psi"] for p in rows),
                        stable=max(rpm)-min(rpm) <= 35 and abs(change) <= 8)
        start = self.trace[-1]["time"]
        early = self.wait("idle", 16, lambda s, dt: dt >= 11)
        self.log["idle_early"] = summarize(early, 3)
        print("Idle 11 s", self.log["idle_early"], flush=True)
        end = self.wait("idle", 24, lambda s, dt: s["time"]-start >= 30)
        self.log["idle"] = summarize(end, 4)
        print("Idle 30 s", self.log["idle"], flush=True)

    def shutdown(self):
        self.live = False
        self.api.set_dataref(t.MIXTURE, 0.)
        self.wait("shutdown", 18, lambda p, dt: not p["running"] and not p["coupled"] and
                  not p["throttle_override"] and not p["prop_override"])

    def restore(self):
        self.live = False
        errors = self.log["restore_errors"] = []
        def attempt(action):
            try:
                action()
            except Exception as exc:
                errors.append(repr(exc))
        if self.origin:
            for ref in (t.THROTTLE, t.MIXTURE):
                attempt(lambda: self.api.set_dataref(ref, 0.))
            for cmd in (ground.PUMP+"_off", MAG+"off_1", AV+"off", GEN+"1_off", GEN+"2_off",
                        STROBE+"off", BAT+"1_off", BAT+"2_off"):
                attempt(lambda: self.cmd(cmd))
            def shutoff():
                if self.api.get_scalar(REFS["selector"]) == 1:
                    if "guard" in self.refs:
                        self.cmd(t.MOD+"fuel_release")
                        require(self.api.get_scalar(self.refs["guard"]) == 1, "Fuel guard unavailable")
                    self.cmd(SELECT+"off")
            attempt(shutoff)
            def confirm():
                deadline = time.monotonic()+25
                retried = False
                while time.monotonic() < deadline:
                    time.sleep(.4)
                    s = self.log["restored"] = self.read("restore", check=False)
                    # If a test aborts during a timed START command,
                    # its eventual release can return the key to BOTH
                    # after the first OFF. Retry once at rest and verify.
                    if (not retried and s["key"] == 3 and s["parked"] and s["applied"] > .97
                            and not s["starter"] and not s["running"] and abs(s["field_rpm"]) < 1
                            and max(s["throttle"], s["mixture"]) < .01):
                        self.cmd(MAG+"off_1")
                        self.log["key_off_retry"] = retried = True
                        continue
                    if (s["parked"] and abs(s["field_rpm"]) < 1 and s["applied"] > .97
                        and not s.get("guard") and not any(s["battery"]+s["generators"])
                        and not any(s[k] for k in ("key","starter","avionics","strobe","running","pump",
                                                  "selector","tanks","throttle_override","prop_override"))
                        and max(s["throttle"],s["mixture"]) < .01):
                        return
                raise RuntimeError("Cold controls or stationary engine not restored")
            attempt(confirm)
        attempt(lambda: t.pause(self.api, True, 10))
        if "ratios_before" in self.log:
            for ref, value in self.log["ratios_before"].items():
                attempt(lambda: self.api.set_dataref(ref, value))
            def confirm_ratios():
                restored = self.log["ratios_after"] = self.api.get_batch([LOW, HIGH])
                require(all(abs(restored[k]-v) <= .001 for k,v in self.log["ratios_before"].items()),
                        "Idle ratio restoration failed")
            attempt(confirm_ratios)
        if errors:
            raise RuntimeError(f"Cleanup errors {errors}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--crank-sec", type=float, default=2., help="Single native starter pulse, 1–5 seconds")
    parser.add_argument("--rich-crank", action="store_true", help="Diagnostic only, crank rich after priming")
    parser.add_argument("--warm-restart", action="store_true",
                        help="Shut down a running aircraft, restart without prime, then idle and shut down")
    parser.add_argument("--idle-ratio", type=float, help="Diagnostics only, temporarily set both ratios at idle")
    parser.add_argument("--capture-log", type=Path, help="X-Plane root, for an optional run-up panel image")
    parser.add_argument("--intake", action="store_true", help="Check simulated obstruction and ALT AIR after the run-up")
    parser.add_argument("--warmup", action="store_true",
                        help="Stationary 1,600 RPM thermal comparison at 20 C after a cold start or warm restart")
    parser.add_argument("--probes", action="store_true",
                        help="Record the four native EGT and CHT channels beside the Field display data")
    parser.add_argument("--warmup-rpm", type=int, choices=(1000, 1200, 1600), default=1600,
                        help="Pilot RPM target for the two-minute diagnostic, lower speeds need --probes")
    parser.add_argument("--soak-seconds", type=int, default=0,
                        help="Stopped seconds before restart, up to 90 or 720 with --heated-restart")
    parser.add_argument("--heated-restart", action="store_true",
                        help="Heat the running engine at 1,600 RPM before the shutdown in a direct restart test")
    parser.add_argument("--moderate-heat", action="store_true",
                        help="Use the 150 F oil and 296 F head band for a separate heated restart")
    parser.add_argument("--hot-oil", action="store_true",
                        help="Use the 186 F oil and 350 F head band before the heated restart")
    parser.add_argument("--lean-hold", action="store_true",
                        help="Fixed .92 mixture through a separate cold 1,600 RPM hold")
    parser.add_argument("--prompt-throttle", action="store_true",
                        help="Diagnostic early power after first fire and pressure on a hot restart")
    parser.add_argument("--direct-warmup", action="store_true",
                        help="Acquire the probe test RPM directly after oil pressure is established")
    parser.add_argument("--measure-charge", action="store_true",
                        help="Check post-start battery charge in a separate 1.39 warm-up test")
    parser.add_argument("--hot-hold", action="store_true",
                        help="Extend warm-up on a warm restart until 79 C oil for 10 s, capped at 420 s")
    parser.add_argument("--hot-mixture", action="store_true",
                        help="Measure six 20 s mixture settings after a successful hot hold")
    args = parser.parse_args()
    try:
        check_probe_options(args)
    except ValueError as error:
        parser.error(str(error))
    if args.measure_charge and (not args.warmup or args.hot_mixture or args.version != 139
                                or not t.field_trial(args.acf, 139)):
        parser.error("--measure-charge requires --warmup on a separate 1.39 trial without mixture steps")
    if args.hot_hold and not (args.warmup and args.warm_restart):
        parser.error("A hot hold requires --warmup --warm-restart")
    if args.hot_mixture and not args.hot_hold:
        parser.error("A stationary mixture comparison requires --hot-hold")
    if args.warmup and (args.intake or args.idle_ratio is not None or args.rich_crank
                        or args.version < 137 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
                        or ".." in args.acf or not args.acf.endswith("/SR20_G6.acf")):
        parser.error("Use --warmup with a disposable 1.37+ trial and no engine adjustments")
    if args.idle_ratio is not None and not 1.0 <= args.idle_ratio <= 1.6:
        parser.error("Idle ratio must be 1.0–1.6")
    if args.warm_restart and args.rich_crank:
        parser.error("Warm restart requires cutoff until firing")
    if not 1 <= args.crank_sec <= 5:
        parser.error("Crank duration must be 1–5 seconds")
    args.baseline = False
    args.out.mkdir(parents=True, exist_ok=False)
    request = ground.request(args.acf, oat=20 if args.warmup else None)
    request["data"]["engine_status"]["all_engines"]["running"] = args.warm_restart
    log = dict(status="incomplete", request=request, version=args.version, rich_crank=args.rich_crank,
               warmup=args.warmup, hot_hold=args.hot_hold, hot_mixture=args.hot_mixture,
               probes=args.probes, warmup_rpm=args.warmup_rpm, prompt_throttle=args.prompt_throttle,
               lean_hold=args.lean_hold, moderate_heat=args.moderate_heat, hot_oil=args.hot_oil,
               soak_seconds=args.soak_seconds, direct_warmup=args.direct_warmup, heated_restart=args.heated_restart,
               warm_restart=args.warm_restart, crank_sec=args.crank_sec, idle_ratio=args.idle_ratio,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            try:
                card.preflight()
                card.start()
                if args.warmup:
                    card.warmup()
                elif args.warm_restart:
                    card.idle()
                else:
                    card.runup()
                card.shutdown()
                if args.probes:
                    # Keep collecting before the test pilot switches the
                    # avionics off. Do not extend the earlier warm stop.
                    card.wait("coast", 14, lambda p, dt: dt >= 11 and not p["running"], .04)
            finally:
                card.restore()
        if args.measure_charge:
            log["charge_response"] = charge_response(log)
        passed = ((args.warm_restart or args.warmup or log["magnetos"]["passes"]) and log["idle"]["stable"]
                  and (not args.hot_hold or log["hot_reached"])
                  and 700 <= log["idle"]["mean"] <= 750 and log["starter_seen"])
        log["status"] = ("diagnostic_only" if args.warmup or args.rich_crank or args.idle_ratio is not None else
                         "within_tolerance_pending_log_review" if passed else "out_of_tolerance")
        print(log["status"], log.get("magnetos", "warm-up" if args.warmup else "warm restart"),
              log["idle"], flush=True)
        return 0 if passed else 2
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out/"start.json").write_text(json.dumps(log, indent=2), encoding="utf8")


if __name__ == "__main__":
    raise SystemExit(main())
