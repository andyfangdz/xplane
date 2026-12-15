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
        if self.ratio is not None:
            self.refs.update(low_ratio=LOW, high_ratio=HIGH)
        if getattr(args,"intake",False):
            self.refs.update(restricted=t.MOD+"intake_restricted",bypass=t.MOD+"intake_bypassed",
                             mp=t.MOD+"map_inhg",alt_air="laminar/sr22/alt_air_pull",
                             alt_static="sim/cockpit2/switches/alternate_static_air_ratio")

    def read(self, phase, check=True):
        raw = self.api.get_batch(self.refs.values())
        s = {k: raw[r] for k, r in self.refs.items()}
        for k, v in s.items():
            if isinstance(v, list):
                s[k] = v[:2] if k in ("battery", "generators") else v[:3] if k in ("gear", "volts") else v[0]
        s.update(phase=phase, gph=s["kg_s"]*3600/(6*t.KG))
        if self.origin:
            s["drift_m"] = math.hypot(*(s[k] - self.origin[k] for k in ("local_x", "local_z")))
        if not self.trace or phase != self.trace[-1]["phase"]:
            print(phase, *(f"{k}={s[k]:.2f}" for k in
                          ("time","rpm","oil_psi","oil_f","gph","throttle","mixture","key")), flush=True)
        self.trace.append(s)
        if check:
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
        deadline = time.monotonic() + 2*limit + 6
        while time.monotonic() < deadline:
            time.sleep(interval)
            s = self.read(phase)
            elapsed = s["time"] - start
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
        s = self.wait("warm_idle", 30, lambda p, dt: dt >= 8 and 500 < p["rpm"] < 1000
                      and p["oil_f"] > 100 and not p["pump"] and p["throttle"] < .01)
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
        api.command(START, self.args.crank_sec)
        fired = self.wait("crank", self.args.crank_sec+1, lambda s, dt: s["running"], .025)
        self.log["fired"] = fired
        if self.warm:
            require(all(p["mixture"] < .01 and p.get("prime_s", 0.) < .05
                        for p in self.trace if p["phase"] == "crank"), "Mixture advanced before restart")
        if not self.args.rich_crank:
            for value in (.35, .70, 1.):
                api.set_dataref(t.MIXTURE, value)
                time.sleep(.08)
        s = self.wait("pressure", 10, lambda s, dt: s["running"] and s["oil_psi"] >= 25
                      and not s["starter"] and s["rpm"] > 500 and s["coupled"], .08)
        run = [r for r in self.trace if r["phase"] in ("crank", "pressure")]
        self.log["starter_seen"] = any(r["starter"] for r in run)
        self.log["max_crank_sec"] = max((r["crank_s"] for r in run if "crank_s" in r), default=None)
        rise = next(r for r in run if r["time"] >= fired["time"] and r["oil_psi"] >= 25)
        self.log["pressure_25psi_sec_after_fire"] = rise["time"] - fired["time"]
        require(self.log["pressure_25psi_sec_after_fire"] <= 10 and s["mixture"] > .99,
                "Oil pressure or mixture check failed")
        self.live = True
        self.set_rpm(1000)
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
                while time.monotonic() < deadline:
                    time.sleep(.4)
                    s = self.log["restored"] = self.read("restore", check=False)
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
    args = parser.parse_args()
    if args.idle_ratio is not None and not 1.0 <= args.idle_ratio <= 1.6:
        parser.error("Idle ratio must be 1.0–1.6")
    if args.warm_restart and args.rich_crank:
        parser.error("Warm restart requires cutoff until firing")
    if not 1 <= args.crank_sec <= 5:
        parser.error("Crank duration must be 1–5 seconds")
    args.baseline = False
    args.out.mkdir(parents=True, exist_ok=False)
    request = ground.request(args.acf)
    request["data"]["engine_status"]["all_engines"]["running"] = args.warm_restart
    log = dict(status="incomplete", request=request, version=args.version, rich_crank=args.rich_crank,
               warm_restart=args.warm_restart, crank_sec=args.crank_sec, idle_ratio=args.idle_ratio,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            try:
                card.preflight()
                card.start()
                if args.warm_restart:
                    card.idle()
                else:
                    card.runup()
                card.shutdown()
            finally:
                card.restore()
        passed = ((args.warm_restart or log["magnetos"]["passes"]) and log["idle"]["stable"]
                  and 700 <= log["idle"]["mean"] <= 750 and log["starter_seen"])
        log["status"] = ("diagnostic_only" if args.rich_crank or args.idle_ratio is not None else
                         "within_tolerance_pending_log_review" if passed else "out_of_tolerance")
        print(log["status"], log.get("magnetos", "warm restart"), log["idle"], flush=True)
        return 0 if passed else 2
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out/"start.json").write_text(json.dumps(log, indent=2), encoding="utf8")


if __name__ == "__main__":
    raise SystemExit(main())
