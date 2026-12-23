"""Ground engine diagnostics for the disposable SR20 G6 systems trial.

Accumulate deposits on the running model, then check the transition,
ignition, leaning and clearing. No condition seeding or time compression.
Only simulator evidence. Never use for aircraft operation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean

import start_card as start
from start_card import require
import takeoff as ground
import trial as t
from release import VERSION


def summarize(rows):
    keys = ("rpm", "throttle", "mixture", "gph", "map_inhg", "shaft_pct", "fuel_psi",
            "oil_f", "oil_psi", "fouling", "roughness", "deposit_loss", "power_loss",
            "bsfc_ratio", "ground_map_weight")
    require(len(rows) >= 4, "Too few samples")
    v = {k: fmean(r[k] for r in rows) for k in keys}
    require(all(math.isfinite(x) for x in v.values()), "Nonfinite engine reading")
    v.update(samples=len(rows), duration=rows[-1]["time"]-rows[0]["time"])
    for bank in ("egt", "cht"):
        v[bank] = [fmean(r[f"{bank}{c}_f"] for r in rows) for c in range(1, 5)]
    return v


def runup_response(windows):
    """A steady magneto selection can change combustion without cutting off metered fuel."""
    readings = {}
    positions = {"both_right": 3, "right": 1, "both_left": 3, "left": 2, "recovery": 3}
    last = -math.inf
    for phase, key in positions.items():
        group = windows[phase]
        require(group and group[0]["time"] > last, "Missing or out-of-order magneto window")
        last = group[-1]["time"]
        require(last-group[0]["time"] >= 1.
                and all(0. < b["time"]-a["time"] < .55 for a, b in zip(group, group[1:]))
                and all(p["key"] == key and p["mixture"] > .99 and p["fuel_psi"] > 5.
                        and not p["pump"] and p["running"] and not p["starter"]
                        and .5 < p["gph"] < 20. for p in group), "Unsteady ignition selection")
        readings[phase] = summarize(group)
    rows = [p for phase in positions for p in windows[phase]]
    lever = [p["throttle"] for p in rows]
    require(max(lever)-min(lever) < .002, "Throttle moved during ignition comparison")
    difference = max(abs(p["gph"]-p["native_kg_s"]*3600/(6*t.KG)) for p in rows)
    changes = {}
    for side in ("right", "left", "recovery"):
        before = readings["both_"+side if side != "recovery" else "both_right"]
        after = readings[side]
        changes[side] = dict(gph=after["gph"]-before["gph"],
                             percent=100.*(after["gph"]/before["gph"]-1.),
                             egt_f=[b-a for a, b in zip(before["egt"], after["egt"])])
    passed = (difference < .05 and all(abs(x["percent"]) < 3. for x in changes.values())
              and all(min(changes[side]["egt_f"]) > 0. for side in ("right", "left")))
    return readings, dict(changes=changes, native_error_gph=difference, passed=passed)


def deposit_crossing(rows):
    """Both sides at the same control setting. The first-second jump
    includes every fast sample, not just a difference of averages."""
    index = next((i for i, r in enumerate(rows) if r["fouling"] > .4), None)
    require(index is not None and index > 0, "Missing upward deposit crossing")
    t0 = rows[index]["time"]
    x = [r for r in rows if abs(r["time"]-t0) <= 10.]
    require(x and x[0]["time"] < t0-9.5 and x[-1]["time"] > t0+9.5
            and all(0 < b["time"]-a["time"] < .55 for a, b in zip(x, x[1:])), "Short or gapped crossing")
    require(all(r["key"] == 3 and r["mixture"] > .99 and not r["pump"]
                and r["ground_map_weight"] > .95 and abs(r["rpm"]-1200) < 45
                and abs(r["throttle"]-x[0]["throttle"]) < .002
                and r["fuel_psi"] > 5 and not r["feed_loss"] for r in x),
            "Power setting or feed changed at deposit crossing")
    require(x[0]["deposit_loss"] == x[0]["power_loss"] == 0.
            and x[-1]["deposit_loss"] > 0. and x[-1]["power_loss"] > 0.
            and x[-1]["roughness"] > 0., "Deposits did not change power")
    before = summarize([r for r in x if r["time"] < t0-1])
    after = summarize([r for r in x if r["time"] > t0+1])
    jump = max(abs(b["gph"]-a["gph"]) for a, b in zip(x, x[1:]))
    difference = abs(after["gph"]-before["gph"])
    native_error = max(abs(r["gph"]-r["native_kg_s"]*3600/(6*t.KG)) for r in x)
    passed = (jump < .08 and difference < .08 and native_error < .05
              and all(2.6 < r["gph"] < 3.5 for r in x))
    return dict(before=before, after=after, time=t0, largest_step_gph=jump, difference_gph=difference,
                native_error_gph=native_error, passed=passed)


def balance(rows):
    """Compare native tank mass, native metering and EIS usage at identical endpoints."""
    deltas = [b["time"]-a["time"] for a, b in zip(rows, rows[1:])]
    require(len(rows) >= 25 and min(deltas) > 0 and max(deltas) < 1.8
            and rows[-1]["time"]-rows[0]["time"] > 50., "Short or gapped consumption sample")
    used = sum(.5*(a["gph"]+b["gph"])*dt for a, b, dt in zip(rows, rows[1:], deltas))/3600.
    native = sum(.5*(a["native_kg_s"]+b["native_kg_s"])*dt
                 for a, b, dt in zip(rows, rows[1:], deltas))/(6*t.KG)
    tank = (rows[0]["tank_kg"]-rows[-1]["tank_kg"])/(6*t.KG)
    eis = rows[-1]["eis_used_gal"]-rows[0]["eis_used_gal"]
    require(all(math.isfinite(v) and v > .01 for v in (used, tank, eis, native)), "Consumption did not advance")
    return dict(indicated_gal=used, tank_gal=tank, used_gal=eis, native_gal=native,
                tank_pct=(tank/used-1)*100, eis_pct=(eis/used-1)*100, native_pct=(native/used-1)*100)


def balanced(measured):
    return all(abs(measured[k]) < 3. for k in ("tank_pct", "eis_pct", "native_pct"))


class Card(start.Card):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        for key in ("deposit_loss", "feed_loss", "ignition_loss", "wear", "start_caught", "start_quality",
                    "start_factor", "start_charge_s", "flooded", "underprimed", "feed_surge",
                    "starved", "oil_damage", "warm_film", "seized"):
            if t.MOD+key in api.datarefs:
                self.refs[key] = t.MOD+key
        require("deposit_loss" in self.refs, "Expected AP deposit diagnostics")

    def hold(self, name, seconds, *, target=None, mixture=1., until=None, timeout=None, interval=.16):
        """Keep an established setting. Long holds may trim the lever for RPM."""
        first = len(self.trace)

        def reading(r, dt):
            require(r["active"] and r["running"] and r["key"] == 3 and r["generators"] == [1, 1]
                    and r["avionics"] and not r["pump"] and r["fuel_psi"] > 5
                    and abs(r["mixture"]-mixture) < .01 and 650 < r["rpm"] < 2300
                    and max(r["raw_cht_f"]) < 410. and r["oil_f"] < 215.
                    and not r["starved"] and not r["seized"], "Lost ground engine conditions")
            if target and abs(target-r["rpm"]) > 18.:
                delta = max(-.007, min(.007, .00006*(target-r["rpm"])))
                self.api.set_dataref(t.THROTTLE, max(0., min(.55, r["throttle"]+delta)))
            return dt >= seconds and (until is None or until(r))

        last = self.wait(name, timeout or seconds+3., reading, interval)
        rows = self.trace[first:]
        self.log.setdefault("holds", {})[name] = dict(initial=rows[0]["fouling"], final=last["fouling"],
                                                     tail=summarize([r for r in rows if last["time"]-r["time"] <= 4.]))
        print(name, "end", round(last["time"], 2), "deposits", round(last["fouling"], 5),
              "flow", round(last["gph"], 3), flush=True)
        return rows

    def ignition_check(self, label):
        first = len(self.trace)
        self.runup()
        check = self.log.pop("magnetos")
        phases = {}
        for name in ("both_right", "right", "both_left", "left", "recovery"):
            rows = [r for r in self.trace[first:] if r["phase"] == name]
            phases[name] = [r for r in rows if rows[-1]["time"]-r["time"] <= 1.5]
        check["samples"], check["response"] = runup_response(phases)
        self.log[label] = check
        return check

    def deposits(self):
        require(self.trace[-1]["fouling"] < .36, "Start the accumulation test in a fresh trial")
        self.set_rpm(980)
        rich = self.hold("rich_idle", 15., target=980, until=lambda r: r["fouling"] >= .382,
                         timeout=820., interval=.38)
        self.set_rpm(1200)
        fixed = self.hold("fixed_control", 25., until=lambda r: r["fouling"] >= .416, timeout=335., interval=.1)
        self.log["crossing"] = deposit_crossing(fixed)
        self.log["balance"] = dict(rich=balance(rich), fixed=balance(fixed))
        loaded = self.ignition_check("deposited_mags")
        self.set_rpm(1200)
        for i, mix in enumerate((1., .94, .88, .82, .76, .70, 1.)):
            self.api.set_dataref(t.MIXTURE, mix)
            self.hold(f"lean_{i}", 9., mixture=mix)
        self.set_rpm(1700)
        self.api.set_dataref(t.MIXTURE, .8)
        recovery = self.hold("clear", 125., target=1700, mixture=.8)
        self.log["balance"]["recovery"] = balance(recovery)
        self.api.set_dataref(t.MIXTURE, 1.)
        self.hold("full_rich", 6.)
        clean = self.ignition_check("cleared_mags")
        holds = self.log["holds"]
        loaded_loss = min(loaded["samples"][k]["deposit_loss"] for k in ("right", "left"))
        final_loss = max(clean["samples"][k]["deposit_loss"] for k in ("right", "left"))
        self.log["checks"] = dict(
            smooth=self.log["crossing"]["passed"], deposits=loaded_loss > 0,
            leaning=holds["lean_5"]["tail"]["gph"] < holds["lean_0"]["tail"]["gph"],
            clearing=holds["clear"]["final"] < .18 and final_loss == 0.,
            metering=loaded["response"]["passed"] and clean["response"]["passed"],
            balance=all(balanced(b) for b in self.log["balance"].values()),
            magnetos=all(loaded["drops"][k] > clean["drops"][k] + 3. for k in ("right","left")),
            recovery=clean["passes"] and self.log["idle"]["stable"])

    def runup_range(self):
        """Use normal controls and fixed throttle after each acquisition."""
        self.set_rpm(1200)
        self.hold("warm_range", 45., target=1200, until=lambda r: r["oil_f"] >= 100.,
                  timeout=450., interval=.28)
        check = self.ignition_check("range_mags")
        self.log["runup_idle"] = self.log["idle"]
        first = len(self.trace)
        targets = (1600, 1700, 1800, 1900, 2000, 2100, 2200)
        for rpm in reversed(targets):
            self.set_rpm(rpm)
            self.hold(f"range_{rpm}", 16., interval=.14)
        self.log["balance"] = balance(self.trace[first:])
        self.idle()
        blocks = [self.log["holds"][f"range_{rpm}"]["tail"] for rpm in targets]
        self.log["checks"] = dict(
            stable=all(abs(end["rpm"]-rpm) < 40 for rpm, end in zip(targets, blocks)),
            ordered=all(a["rpm"] < b["rpm"] and a["throttle"] < b["throttle"]
                        and a["gph"] < b["gph"] for a, b in zip(blocks, blocks[1:])),
            balance=balanced(self.log["balance"]),
            metering=check["response"]["passed"],
            runup=check["passes"] and self.log["runup_idle"]["stable"], idle=self.log["idle"]["stable"])

    def mixture(self):
        self.set_rpm(1600)
        for i, mix in enumerate((1., .96, .92, .88, .84, .80, .76, .72, .80, .88, .96, 1.)):
            self.api.set_dataref(t.MIXTURE, mix)
            self.hold(f"mix_{i}", 45. if i else 110., target=1600, mixture=mix, interval=.24)
        # Separate warm pairs. The preceding sweep includes low oil
        # temperatures, small flow changes and transient head temperatures.
        for i, mix in enumerate((.90, .78, .90, 1., .86, 1.)):
            self.api.set_dataref(t.MIXTURE, mix)
            self.hold(f"pair_{i}", 40., target=1600, mixture=mix, interval=.22)
        self.log["balance"] = balance([p for p in self.trace if p["phase"].startswith(("mix_", "pair_"))])
        self.idle()
        holds = self.log["holds"]
        self.log["checks"] = dict(
            sorted_flow=all(a["tail"]["gph"] > b["tail"]["gph"] for a,b in
                            zip(list(holds.values())[:7], list(holds.values())[1:8])),
            stable=all(abs(v["tail"]["rpm"]-1600) < 30. for v in holds.values()),
            warm=all(v["tail"]["oil_f"] >= 145. and fmean(v["tail"]["cht"]) >= 250.
                     for k, v in holds.items() if k.startswith("pair_")),
            balance=balanced(self.log["balance"]),
            idle=self.log["idle"]["stable"])


def configure(args):
    if args.version != 139 or not t.field_trial(args.acf, 139):
        raise ValueError("Requires a separate 1.39 Field Trial")
    args.baseline = args.rich_crank = args.warm_restart = False
    args.probes = args.warmup = True
    args.crank_sec = 2.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("exercise", choices=("deposits", "mixture", "runup_range"))
    args = parser.parse_args()
    configure(args)
    request = ground.request(args.acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    log = dict(request=request, version=args.version, exercise=args.exercise, status="incomplete",
               scripts={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (Path(__file__), Path(start.__file__))})
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            try:
                card.preflight()
                card.start()
                getattr(card, args.exercise)()
                card.shutdown()
                card.wait("coast", 14, lambda p, dt: dt >= 11 and not p["running"], .04)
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
        (args.out/"engine_ground.json").write_text(json.dumps(log, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    raise SystemExit(main())
