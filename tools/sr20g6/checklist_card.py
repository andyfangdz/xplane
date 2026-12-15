"""Cold and dark to shut down by the handbook's ground checklists, in order.

Extends start_card.py (POH 11934-005 Reissue A pp 4-10 to 4-14, 4-22, 4-23):
batteries and priming, start, before taxiing (flaps, other tank), run-up with
the alternator load check and both magnetos, the takeoff checks, after
landing, and shutdown with the ignition grounding check. The crew alerting
messages are read at every stage: nothing but the parking brake may stand at
the takeoff check, and the messages a pilot expects must appear before the
start and after the shutdown. The aircraft never moves.

    --auto-start   instead, press the simulator's own automatic start on the
                   cold aircraft and record whether the engine model lets an
                   unprimed engine run. A finding, not a pass or a fail.

Pass --acf for a trial copy. Ends shut down, cold and paused.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import capture
import cas_card as cas
import start_card as sc
import takeoff as ground
import trial as t
from release import VERSION

RIGHT = "laminar/sr22/fuel_sel_right_select"
PITOT = "sim/ice/pitot_heat0_"
NAV = "sim/lights/nav_lights_"
LANDING = "sim/lights/landing_lights_"
FLAPS = "sim/flight_controls/flaps_"
AUTO = "sim/operation/auto_start"
PFD = cas.PFD
LEFT_TANK, RIGHT_TANK = 1, 3
EXTRA = ("m1_volts", "m2_volts", "ess_volts", "alt1_online", "alt2_online", "breakers_open", "start_caught",
         "start_factor", "start_quality", "feed_loss", "oil_damage", "conflict", "cas_chimes", "cas_unacked")
# What stands at the takeoff check with the parking brake set (POH 4-14 item 27).
ALLOWED = {"PARK BRAKE"}


class Card(sc.Card):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update({k: t.MOD + k for k in EXTRA})
        self.refs.update({f"line_{i}": t.MOD + f"cas_line_{i}" for i in range(cas.LINES)})
        self.refs["flaps"] = t.REFS["flaps"]
        self.stages = log["stages"] = {}
        self.errors = log["errors"] = []
        log["captures"] = {}

    def need(self, ok, what):
        if not ok:
            self.errors.append(what)
            print("FAIL", what, flush=True)

    def stage(self, name, settle=2.0, shot=False):
        """Let the aircraft settle, then record the messages and voltages."""
        start = self.trace[-1]["time"]
        s = self.wait(name, settle + 4, lambda p, dt: p["time"] - start >= settle)
        shown = cas.lines(s)
        self.stages[name] = dict(
            messages=shown, **{k: s[k] for k in ("rpm", "oil_psi", "oil_f", "m1_volts", "m2_volts", "ess_volts", "flaps",
                                                 "tanks", "pump", "cas_chimes", "conflict", "breakers_open")})
        print(f"{name}: {shown}", flush=True)
        if shot:
            self.shot(name)
        return s, {text for text, *_ in shown}

    def shot(self, name):
        self.cmd(PFD)
        try:
            time.sleep(.8)
            capture.screenshot(self.api, self.args.xplane / "Output/screenshots", self.args.out, name, self.log,
                               paused=False)
        except Exception as exc:  # a lost picture does not void the measurements
            self.log.setdefault("shot_errors", []).append(f"{name}: {exc!r}")
        finally:
            self.cmd(PFD)

    def prime(self):
        # Batteries on, engine stopped: alternators off, no oil pressure.
        _, names = self.stage("batteries_on", 6, shot=True)
        self.need("OIL PRESS" in names, "no OIL PRESS with the engine stopped")
        super().prime()

    def select(self, command, tank):
        self.cmd(command)
        self.tank = None  # either tank while the valve moves
        s = self.wait("tank", 6, lambda p, dt: p["tanks"] == tank and dt >= 1)
        self.tank = tank
        return s

    def before_taxi(self):
        for _ in range(2):
            self.cmd(FLAPS + "up")
        self.select(RIGHT, RIGHT_TANK)
        s, _ = self.stage("before_taxi", 8)
        self.need(s["flaps"] < .01, f"flaps {s['flaps']}")
        self.need(s["feed_loss"] < .001, "power lost after the tank change")

    def before_takeoff(self):
        self.select(sc.SELECT + "select", LEFT_TANK)
        self.cmd(FLAPS + "down")
        self.wait("flaps_50", 12, lambda p, dt: abs(p["flaps"] - .5) < .02)
        self.set_rpm(2200)
        before, _ = self.stage("alternators_unloaded", 2)
        for name in (PITOT, NAV, LANDING):
            self.cmd(name + "on")
        loaded, _ = self.stage("alternators_loaded", 4)
        for s, what in ((before, "unloaded"), (loaded, "loaded")):
            self.need(s["alt1_online"] and s["alt2_online"], f"alternator off line {what}")
            for bus in ("m1_volts", "m2_volts", "ess_volts"):
                self.need(27 <= s[bus] <= 29.2, f"{bus} {s[bus]:.1f} {what}")
        for name in (PITOT, NAV, LANDING):
            self.cmd(name + "off")
        self.runup()  # both magnetos at 2,200 RPM, then idle
        self.cmd(ground.PUMP + "_boost")
        for _ in range(4):
            if not self.api.get_scalar(t.MOD + "cas_unacked"):
                break
            self.cmd(t.MOD + "cas_ack")
        if self.api.get_scalar(t.MOD + "cas_window"):
            self.cmd(t.MOD + "cas_ack")  # the first press also opened the Alerts window
        s, names = self.stage("takeoff_check", 3, shot=True)
        self.need(not names - ALLOWED, f"messages at the takeoff check: {sorted(names - ALLOWED)}")
        self.need(not s["conflict"] and not s["breakers_open"], "conflict or open breaker at the takeoff check")

    def idle(self):
        """The idle check with the oil at the handbook's least for full power (POH 4-24)."""
        warm = self.wait("warm_up", 150, lambda p, dt: p["oil_f"] >= 100)
        self.log["warm_up_oil_f"] = warm["oil_f"]
        super().idle()

    def after_landing(self):
        self.set_rpm(1000)
        self.cmd(ground.PUMP + "_off")
        for _ in range(2):
            self.cmd(FLAPS + "up")
        self.wait("flaps_up", 12, lambda p, dt: p["flaps"] < .01)
        self.stage("after_landing", 2)

    def stop(self):
        self.api.set_dataref(t.THROTTLE, 0.)
        s = self.wait("shutdown_idle", 15, lambda p, dt: dt >= 6 and p["rpm"] < 1000)
        # Grounding check: the engine must falter as the switch passes OFF and
        # run on when it is back on BOTH.
        start, low = s["rpm"], s["rpm"]
        self.live = False
        self.api.command(sc.MAG + "off_1", .05)
        for _ in range(4):
            time.sleep(.05)
            low = min(low, self.read("ignition_off")["rpm"])
        self.cmd(sc.MAG + "both_1")
        try:
            back = self.wait("ignition_back", 8, lambda p, dt: dt >= 4 and p["running"] and p["rpm"] > .9 * start)
        except TimeoutError:
            back = self.trace[-1]
        self.stages["ignition_cycle"] = dict(before=start, lowest=low, after=back["rpm"])
        self.need(low < start - 15, f"no hesitation through OFF ({start:.0f} to {low:.0f} RPM)")
        self.need(back["running"] and back["rpm"] > .9 * start, "engine lost in the grounding check")
        self.shutdown()
        self.wait("stopped", 20, lambda p, dt: abs(p["field_rpm"]) < 1)
        _, names = self.stage("stopped_batteries_on", 3, shot=True)
        self.need("OIL PRESS" in names, "no OIL PRESS after the shutdown")

    def auto(self):
        """The simulator's automatic start on the cold aircraft."""
        self.api.command(AUTO, .2)
        begun = self.trace[-1]["time"]
        fired = caught = None
        while self.trace[-1]["time"] - begun < 75:
            time.sleep(.25)
            s = self.read("auto_start", check=False)
            fired = fired or (s["time"] - begun if s["running"] else None)
            if s["running"] and s["start_caught"] and s["rpm"] > 500:
                caught = s["time"] - begun
                break
        last = self.trace[-1]
        self.log["auto_start"] = dict(
            simulator_fired_s=fired, runs_after_s=caught, last={k: last[k] for k in (
                "rpm", "running", "key", "mixture", "pump", "oil_f", "start_factor", "start_quality", "prime_s")})
        print("auto start", self.log["auto_start"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--auto-start", action="store_true", help="Record what the simulator's automatic start does")
    args = parser.parse_args()
    args.baseline = args.rich_crank = args.warm_restart = args.intake = False
    args.crank_sec, args.idle_ratio, args.capture_log = 2., None, None
    args.out.mkdir(parents=True, exist_ok=False)
    request = ground.request(args.acf)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    log = dict(status="incomplete", version=args.version, request=request,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            missing = {c for c in (RIGHT, AUTO, PFD, t.MOD + "cas_ack", FLAPS + "up", FLAPS + "down",
                                   *(p + e for p in (PITOT, NAV, LANDING) for e in ("on", "off")))} - api.commands.keys()
            if missing:
                raise RuntimeError(f"Missing commands {sorted(missing)}")
            try:
                card.preflight()
                if args.auto_start:
                    card.auto()
                else:
                    card.start()
                    card.stage("engine_started", 3)
                    card.before_taxi()
                    card.before_takeoff()
                    card.after_landing()
                    card.stop()
            finally:
                if card.origin:  # only an aircraft that passed the preflight
                    for command in (PITOT + "off", NAV + "off", LANDING + "off", FLAPS + "up", FLAPS + "up"):
                        card.cmd(command)
                card.restore()
        if args.auto_start:
            runs = log["auto_start"]["runs_after_s"]
            card.need(runs is not None and runs < 15, f"automatic start: engine runs after {runs} s")
            log["status"] = "fail" if log["errors"] else "pass"
            print(log["status"], log["errors"], flush=True)
            return 1 if log["errors"] else 0
        idle, mags = log["idle"], log["magnetos"]
        card.need(mags["passes"], f"magnetos {mags['drops']}")
        card.need(idle["stable"] and 700 <= idle["mean"] <= 750, f"idle {idle['mean']:.0f} RPM")
        log["status"] = "fail" if log["errors"] else "pass"
        print(log["status"], log["errors"], flush=True)
        return 1 if log["errors"] else 0
    except Exception as exc:
        log["exception"] = repr(exc)
        raise
    finally:
        (args.out / "checklist.json").write_text(json.dumps(log, indent=1), encoding="utf8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
