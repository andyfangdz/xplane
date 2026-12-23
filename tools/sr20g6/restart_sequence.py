"""Bounded failed-start and recovery checks for a parked Field Trial.

Deliberately exercises simulator failure paths. The only actuator commands
are cockpit controls. Never use these test sequences as flight procedures.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import engine_ground
import start_card as start
from start_card import require
import takeoff as ground
import trial as t
from release import VERSION


def summarize_attempt(rows):
    """Separate weak native firing from a self-sustaining restart."""
    turning = [r for r in rows if r["starter"]]
    require(len(turning) >= 3 and turning[-1]["time"]-turning[0]["time"] > 1.,
            "Starter not observed")
    require(not rows[0]["running"] and not rows[0]["starter"] and abs(rows[0]["field_rpm"]) < 1
            and rows[0]["starter_cooldown_s"] <= .01 and rows[0]["mixture"] < .01,
            "Invalid pre-crank state")
    require(all(0 < b["time"]-a["time"] < 1.5 for a,b in zip(rows,rows[1:])),
            "Attempt timing gap")
    require(all(r["crank_s"] <= 10. and r["version"] == 139 and r["active"]
                and r["speed"] == 1 and r["rate"] == 1 and not r["replay"]
                and not r["paused"] and r["gear"] == [1,1,1] and r["applied"] > .97 for r in rows),
            "Unexpected crank or aircraft state")
    bank = [.25*sum(r[f"egt{i}_f"] for i in range(1, 5)) for r in rows]
    require(all(-90. < v < 1750. for v in bank), "Invalid EGT")
    final = rows[-1]
    fired = next((r for r in rows if r["running"]), None)
    caught = next((r for r in rows if r["start_caught"] and r["running"]), None)
    sustained = (not final["starter"] and bool(final["running"]) and bool(final["start_caught"])
                 and final["rpm"] > 650 and final["oil_psi"] >= 25. and final["start_factor"] == 1)
    stopped = (not final["starter"] and not final["running"] and final["parked"]
               and abs(final["field_rpm"]) < 1. and not final["failure"])
    # Separate web API reads can span different frames at starter
    # release. Compare the flight-loop maximum and actual shaft power.
    weak = [r["start_factor"] for r in rows if r["running"] and not r["start_caught"]]
    return dict(oil_f=rows[0]["oil_f"], prime_s=rows[0]["prime_s"], film=rows[0]["warm_film"],
                starter_s=max(r["crank_s"] for r in turning), warm_charge=max(r["warm_charge"] for r in turning),
                intake=max(r["intake_fuel"] for r in turning), wet=any(r["wet_reserve"] for r in turning),
                flooded=any(r["flooded"] for r in turning), short=any(r["underprimed"] for r in turning),
                fired=fired is not None, caught=caught is not None,
                firing_s=None if not fired else fired["time"]-rows[0]["time"],
                caught_s=None if not caught else caught["time"]-rows[0]["time"],
                queried_factor=max(weak, default=None), weak_factor=final["start_weak_peak"],
                weak_s=final["start_weak_s"], peak_shaft_pct=max(r["shaft_pct"] for r in rows),
                cooldown=max(r["starter_cooldown_s"] for r in rows), peak_egt_rise_f=max(bank)-bank[0],
                stopped=bool(stopped), sustained=bool(sustained), peak_rpm=max(r["rpm"] for r in rows),
                min_rpm=min(r["rpm"] for r in rows),
                release_s=next(r["time"] for r in rows if not r["starter"] and r["time"]>turning[-1]["time"]))


class Recovery(engine_ground.Card):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update(wet_reserve=t.MOD+"wet_reserve", warm_film=t.MOD+"warm_film",
                         start_weak_s=t.MOD+"start_weak_s", start_weak_peak=t.MOD+"start_weak_peak",
                         failure="sim/operation/failures/rel_engfai0")
        self.released = None
        self.log["attempts"] = {}

    def arm(self):
        api = self.api
        self.cmd(start.SELECT+"select")
        for n in ("1", "2"):
            self.cmd(start.BAT+n+"_on")
        self.cmd(start.STROBE+"on")
        api.set_dataref(t.THROTTLE, .05)
        api.set_dataref(t.MIXTURE, 0.)
        self.cmd(ground.PUMP+"_boost")
        self.wait("boost", 7, lambda r,dt: r["battery"] == [1,1] and not any(r["generators"])
                  and max(r["volts"]) > 20 and r["selector"] == r["tanks"] == 1 and r["pump"]
                  and r["rocker"] == 1 and r["mixture"] < .01 and not r["running"]
                  and r["fuel_psi"] > 5 and not r["failure"])

    def measured_prime(self, name, seconds):
        self.cmd(ground.PUMP+"_boost")
        self.api.set_dataref(t.MIXTURE, 1.)
        self.wait(name, seconds+2, lambda r,dt: dt >= seconds and r["mixture"]>.99
                  and r["pump"] and r["gph"] > .4 and not r["running"])
        self.api.set_dataref(t.MIXTURE, 0.)
        return self.wait(name+"_cutoff", 3, lambda r,dt: dt >= .35 and r["mixture"] < .01
                         and not r["running"] and r["prime_s"] > .3)

    def attempt(self, name, *, recover=False, clearing=False):
        self.api.set_dataref(t.THROTTLE, .5 if clearing else .05)
        self.cmd(start.MAG+"both_1")
        i = len(self.trace)
        r = self.read(name+"_ready")
        require(r["key"] == 3 and r["battery"] == [1,1] and not r["starter"] and not r["failure"]
                and r["mixture"] < .01 and not r["running"] and r["parked"] and abs(r["field_rpm"])<1.
                and r["starter_cooldown_s"] <= .01 and abs(r["throttle"]-(.5 if clearing else .05)) < .01,
                "Attempt not ready")
        if self.released is not None:
            require(r["time"]-self.released >= 30., "Starter cooldown incomplete")
        pulse = 4.0 if clearing else 2.3
        self.api.command(start.START, pulse)
        advanced = False

        def crank(row, dt):
            nonlocal advanced
            if recover and not advanced and row["start_caught"] and row["running"]:
                if clearing:
                    self.api.set_dataref(t.THROTTLE, .05)
                for value in (.35, .70, 1.):
                    self.api.set_dataref(t.MIXTURE, value)
                    time.sleep(.07)
                advanced = True
            return dt >= pulse+.15 and not row["starter"]

        self.wait(name, pulse+2., crank, .035)
        if not recover:
            self.cmd(ground.PUMP+"_off")
            self.api.set_dataref(t.THROTTLE, 0.)
            # Observe compression rebound at the same rate as cranking.
            # Keep the same cooling interval from release.
            began = self.trace[-1]["time"]
            self.wait(name+"_coast", 5., lambda p,dt: dt >= 3., .035)
            self.wait(name+"_cool", 48., lambda p,dt: p["time"] - began >= 31.
                      and p["parked"] and not p["running"]
                      and abs(p["field_rpm"])<1. and not p["failure"] and p["starter_cooldown_s"]<=.01, .28)
        else:
            require(advanced, "Engine did not catch on the recovery attempt")
            self.wait("pressure", 8., lambda p,dt: p["running"] and not p["starter"] and p["coupled"]
                      and p["oil_psi"] >= 25 and p["rpm"] >= 650 and p["mixture"]>.99, .09)
        result = summarize_attempt(self.trace[i:])
        self.log["attempts"][name] = result
        self.released = result["release_s"]
        print(name, result, flush=True)
        return result

    def recovery(self, wet):
        self.arm()
        checks = self.log["checks"] = {}
        if wet:
            self.measured_prime("excess", 10. if self.warm else 13.)
            bad = self.attempt("overprimed")
            checks["no_start"] = bad["flooded"] and bad["wet"] and bad["stopped"] and not bad["caught"]
            checks["no_warm_top_up"] = bad["warm_charge"] == 0.
            # Short crank-and-stop events in the reference set rose by at
            # most 49 F. This is a regression guard, not a flooding limit.
            checks["pulse_heat"] = bad["peak_egt_rise_f"] < 50.
            checks["cooldown"] = 29. <= bad["cooldown"] <= 30.
            checks["weak"] = (bad["peak_rpm"] < 450 and bad["peak_shaft_pct"] < 3. and
                              (.019 <= bad["weak_factor"] <= .121 and bad["weak_s"] > 0.
                               if bad["fired"] else bad["weak_factor"] <= .121))
        else:
            if self.warm:
                missed = self.attempt("missed_mixture")
                checks["film_spent"] = (missed["warm_charge"] > 0 and missed["fired"] and missed["stopped"]
                                        and missed["intake"] <= missed["warm_charge"]+.01)
                checks["missed_cooldown"] = 29. <= missed["cooldown"] <= 30.
                self.cmd(ground.PUMP+"_boost")
            dry = self.attempt("dry")
            checks["no_start"] = dry["stopped"] and not dry["caught"] and dry["warm_charge"] == 0.
            checks["no_added_fuel"] = dry["intake"] < .01 and not dry["wet"]
            checks["dry_heat"] = dry["peak_egt_rise_f"] < 3.
            checks["cooldown"] = 29. <= dry["cooldown"] <= 30.
            if not self.warm:
                checks["underprimed"] = dry["short"]
            self.measured_prime("recover_prime", 2. if self.warm else 3.6)
        good = self.attempt("recovery", recover=True, clearing=wet)
        checks["recovery"] = good["caught"] and good["sustained"] and good["warm_charge"] == 0.
        checks["clear"] = not self.trace[-1]["wet_reserve"] and not self.trace[-1]["failure"]
        self.live = True
        self.set_rpm(1000)
        self.cmd(ground.PUMP+"_off")
        for n in ("1","2"):
            self.cmd(start.GEN+n+"_on")
        self.cmd(start.AV+"on")
        self.hold("recovered", 18., target=1000)
        self.idle()
        checks["stable"] = self.log["idle"]["stable"] and 700 < self.log["idle"]["mean"] < 755


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("exercise", choices=("hot_wet", "hot_dry", "cold_wet", "cold_dry"))
    args = parser.parse_args()
    engine_ground.configure(args)
    args.warm_restart = args.heated_restart = args.exercise.startswith("hot_")
    args.soak_seconds = 40 if args.warm_restart else 0
    request = ground.request(args.acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = args.warm_restart
    log = dict(request=request, version=args.version, exercise=args.exercise, status="incomplete",
               scripts={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (Path(__file__),Path(start.__file__), Path(engine_ground.__file__))})
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            t.load(api, args, log)
            card = Recovery(api, args, log)
            try:
                card.preflight()
                card.recovery(args.exercise.endswith("_wet"))
                card.shutdown()
                card.wait("coast", 14, lambda p, dt: dt >= 11 and not p["running"], .05)
            finally:
                card.restore()
        passed = all(log["checks"].values())
        log["status"] = "checks_passed_pending_log_review" if passed else "out_of_tolerance"
        print(log["status"], log["checks"], flush=True)
        return 0 if passed else 2
    except Exception as exc:
        log["error"] = repr(exc)
        raise
    finally:
        (args.out/"restart.json").write_text(json.dumps(log, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    raise SystemExit(main())
