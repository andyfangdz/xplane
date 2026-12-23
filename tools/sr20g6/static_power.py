"""Parked SR20 G6 speed sweep in a hidden trial. Pilot controls only.

Use separate warm restarts for full rich and the reduced-mixture diagnostic.
Keep all comparison cases separate from normal checklist and flight scores.
"""
import argparse
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

import start_card as sc
import trial as t
from release import VERSION

TARGETS = (1000, 900, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000, 2100, 2200)
# A descending run after the initial 1,000 RPM check spreads the heat
# differently. Keep the original schedule and both scores distinct.
FLEET = {"standard": TARGETS, "descending": (1000, *range(2200, 1000, -100), 900)}
SERIES = {**FLEET, "lower": (1000, 2200, 2250, 2300), "upper": (1000, 2350, 2400, 2450)}
EQUIPMENT = "shaft_pct blade_deg deck deck_pct deck_gph governor_rpm bsfc_ratio power_trim"
FIELDS = ("rpm map_inhg throttle shaft_w thrust_n thro_use gph delivered_gph oil_f oil_psi m1_volts "
          "alt1_amps alt2_amps bat1_amps oat_c " + EQUIPMENT).split()
TEMPS = [f"{name}{i}_f" for name in ("egt", "cht") for i in range(1, 5)]


def verify(s, mixture):
    if (not all(math.isfinite(s[k]) for k in FIELDS + TEMPS)
            or not 600 <= s["rpm"] < 2500 or s["key"] != 3 or s["pump"]
            or not s["avionics"] or s["generators"] != [1, 1] or s["battery"] != [1, 1]
            or not 0 <= s["throttle"] <= .8 or abs(s["mixture"] - mixture) > .002
            or abs(s["oat_c"]-20.) > 1.5 or s["oil_f"] < 100 or s["oil_f"] > 235
            or not 25. < s["oil_psi"] < 115 or not all(0 < s[f"cht{i}_f"] <= 410 for i in range(1, 5))
            or s["path_override"] or s["paused"] or not s["active"] or not s["coupled"]
            or not s["throttle_override"] or not s["prop_override"] or not s["running"]
            or s["applied"] <= .97 or s["drift_m"] >= .5 or s["groundspeed"] >= .25
            or s["gear"] != [1, 1, 1]):
        raise ValueError("Lost static power conditions")


def point(rows, target, mixture):
    if (len(rows) < 30 or rows[-1]["time"] - rows[0]["time"] < 11.4
            or any(not 0 < q["time"]-p["time"] <= .65 for p, q in zip(rows, rows[1:]))):
        raise ValueError("Incomplete or discontinuous power step")
    for row in rows:
        verify(row, mixture)
    tail = [s for s in rows if rows[-1]["time"]-s["time"] <= 6.]
    if len(tail) < 20 or tail[-1]["time"]-tail[0]["time"] < 5.6:
        raise ValueError("Missing steady interval")
    out = {name: median(s[name] for s in tail) for name in FIELDS + TEMPS}
    out["target"] = target
    out["range_rpm"] = max(s["rpm"] for s in tail) - min(s["rpm"] for s in tail)
    out["steady"] = (abs(out["rpm"]-target) <= 40 and out["range_rpm"] <= 35
                     and max(abs(s["throttle"]-out["throttle"]) for s in tail) < .006)
    return out


def fuel_balance(rows, targets=TARGETS):
    """Check actual consumption across the sweep, including transitions."""
    start = next(i for i, s in enumerate(rows) if s["phase"] == "step_1000")
    end = max(i for i, s in enumerate(rows) if s["phase"] == f"step_{targets[-1]}")
    a = rows[start:end+1]
    keys = ("left_kg", "right_kg")
    if (len(a) < 2 or a[-1]["time"] - a[0]["time"] < 11.1*len(targets)
            or any(not 0 < y["time"] - x["time"] < .85 for x, y in zip(a, a[1:]))
            or not all(math.isfinite(s[k]) and s[k] >= 0 for s in a
                       for k in (*keys, "delivered_gph", "gph"))):
        raise ValueError("Incomplete fuel observation")
    def integrate(field):
        return sum(.5 * (s[field]+p[field]) * (s["time"]-p["time"])
                   for p,s in zip(a, a[1:])) * (6*t.KG/3600)
    left, right = [a[0][k] - a[-1][k] for k in keys]
    delivered = integrate("delivered_gph")
    if (delivered < .15 or left < .15 or abs(right) > .001
            or any(r["tanks"] != 1 or abs(r["right_kg"]-a[0]["right_kg"]) > .001 for r in a)):
        raise ValueError("Expected fuel from the selected left tank only")
    change = (left+right) / delivered - 1
    return dict(left_kg=left, right_kg=right, delivered_kg=delivered,
                gauge_kg=integrate("gph"), error_pct=100*change, within_2pct=abs(change) <= .02)


def review(log):
    name = log.get("series", "standard")
    if name not in SERIES or (name not in FLEET and log.get("warm_oil")):
        raise ValueError("Unknown power schedule")
    targets = SERIES[name]
    allowed = (1., .8) if name in FLEET else (1., .8, .66)
    if (not log["starter_seen"] or log["restore_errors"] or log["version"] < 137
            or log["mixture"] not in allowed or not log["idle"]["stable"]):
        raise ValueError("Missing start, shutdown, mixture control or idle check")
    idle = [s for s in log["trace"] if s["phase"] == "idle"]
    if not idle or not all(s["mixture"] > .99 for s in idle):
        raise ValueError("Did not restore full rich")
    heat = [s for s in log["trace"] if s["phase"] == "warmup"]
    if log.get("warm_oil"):
        if (not heat or heat[-1]["time"]-heat[0]["time"] < 90
                or min(s["oil_f"] for s in heat if heat[-1]["time"]-s["time"] < 9) < 140.
                or any(s["mixture"] < .99 or not 1400 < s["rpm"] < 1800 for s in heat)
                or any(not 0 < b["time"] - a["time"] < .8 for a, b in zip(heat, heat[1:]))):
            raise ValueError("Missing full-rich warm hold")
    start = next(s for s in log["trace"] if s["phase"] == "post_start")
    if any(s["interruptions"] != start["interruptions"] for s in log["trace"]
           if start["time"] <= s["time"] <= idle[-1]["time"]):
        raise ValueError("Lost electrical continuity during the sweep")
    points = []
    last = heat[-1]["time"] if heat else -1.
    actual = {s["phase"] for s in log["trace"] if s["phase"].startswith("step_")}
    if actual != {f"step_{v}" for v in targets}:
        raise ValueError("Unexpected power steps")
    for target in targets:
        rows = [s for s in log["trace"] if s["phase"] == f"step_{target}"]
        result = point(rows, target, log["mixture"])
        if rows[0]["time"] <= last or any(s["version"] != log["version"] for s in rows):
            raise ValueError("Mixed build or step order")
        last = rows[-1]["time"]
        points.append(result)
    if idle[-1]["time"] <= last:
        raise ValueError("Missing idle after the final step")
    if log.get("watch_tanks"):
        fuel_balance(log["trace"], targets)
    return points


def sweep(card, mixture):
    card.api.set_dataref(t.MIXTURE, mixture)
    for target in SERIES[card.args.series]:
        card.set_rpm(target)
        phase = f"step_{target}"
        checked = card.trace[-1]["time"]

        def hold(s, elapsed):
            nonlocal checked
            verify(s, mixture)
            if s["time"] - checked >= 4.:
                sc.verify_aircraft(card.api, card.args.acf)
                checked = s["time"]
            error = target-s["rpm"]
            if abs(error) > 15 and elapsed < 5.5:
                step = min(.01, max(-.01, .00006*error))
                card.api.set_dataref(t.THROTTLE, max(0., min(.8, s["throttle"]+step)))
            return elapsed >= 12.

        card.wait(phase, 14., hold, .2)
        p = point([s for s in card.trace if s["phase"] == phase], target, mixture)
        print("steady", p["steady"], *[round(p[k], 2) for k in ("rpm", "map_inhg", "gph", "delivered_gph",
                                                              "shaft_pct", "oil_f")], flush=True)
    card.api.set_dataref(t.MIXTURE, 1.)
    card.set_rpm(1000)
    card.idle()


def main():
    if sys.argv[1:2] == ["review"]:
        log = json.loads(Path(sys.argv[2]).read_bytes())
        rows = review(log)
        print(json.dumps(rows, indent=1))
        ok = all(r["steady"] for r in rows)
        if log.get("watch_tanks"):
            result = fuel_balance(log["trace"], SERIES[log.get("series", "standard")])
            print("Integrated sweep", result, file=sys.stderr)
            ok = ok and result["within_2pct"]
        return 0 if ok else 2
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--mixture", type=float, choices=(1., .8, .66), default=1.)
    p.add_argument("--series", choices=tuple(SERIES), default="standard",
                   help="Standard or descending for the fleet, lower and upper for transition probes")
    p.add_argument("--warm-oil", action="store_true",
                   help="Preheat at 1,600 RPM for the fleet comparison at or above 140 F oil")
    p.add_argument("--acf", required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if (args.series in FLEET and args.mixture == .66) or (args.series not in FLEET and args.warm_oil):
        p.error("Choose a fleet sweep at 1.0 or .8, or a short transition sweep without the heat soak")
    if args.version < 137 or not re.fullmatch(r"Aircraft/SR20 G6 Field Trials/[\w-]+/SR20_G6\.acf", args.acf):
        p.error("Select a separate trial")
    args.crank_sec, args.idle_ratio = 2., None
    args.rich_crank = args.intake = args.baseline = False
    args.warm_restart = args.warmup = True
    args.hot_mixture = args.hot_hold = False
    args.out.mkdir(parents=True)
    request = sc.ground.request(args.acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = True
    log = dict(status="incomplete", request=request, version=args.version, mixture=args.mixture,
               warm_oil=args.warm_oil, watch_tanks=True, series=args.series)
    with (args.out/"static_power.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=30, workers=12) as api:
                t.load(api, args, log)
                card = sc.Card(api, args, log)
                card.refs.update({k: t.REFS[k] for k in ("thro_use", "shaft_w", "thrust_n")})
                card.refs.update({k: t.MOD+k for k in EQUIPMENT.split()})
                card.refs.update(delivered_gph=t.MOD+"gph", interruptions=t.MOD+"electrics_interruptions")
                card.refs.update(left_kg="sim/flightmodel/weight/m_fuel1",
                                 right_kg="sim/flightmodel/weight/m_fuel2")
                try:
                    card.preflight()
                    card.start()
                    if args.warm_oil:
                        card.warmup()
                        if card.trace[-1]["oil_f"] < 140:
                            raise RuntimeError("Oil cold for the warm stationary comparison")
                    sweep(card, args.mixture)
                    card.shutdown()
                finally:
                    card.restore()
            rows = log["summary"] = review(log)
            result = log["fuel_check"] = fuel_balance(log["trace"], SERIES[args.series])
            print("Integrated sweep", result, flush=True)
            log["status"] = "diagnostic_only"
            return 0 if all(r["steady"] for r in rows) and result["within_2pct"] else 2
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
