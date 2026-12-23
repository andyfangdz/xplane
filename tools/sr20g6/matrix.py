"""POH validation matrix for the SR20 G6 Field Edition.

`run` flies the selected cards one at a time through trial.py in a dedicated
Field session. `report` merges one or more result folders into a table.

The historical "fit" and "hold" labels are retained for comparison. Some
hold cases informed later tuning. The separate "coverage" group adds the
other standard-day cruise rows and the remaining interior ISA climb rows.
The default "all" still selects the 31 original regression flights.
A card flown with --set is a tuning diagnostic and is reported separately.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time

import trial as t
from release import VERSION

HERE = Path(__file__).resolve().parent
WING_M2 = 144.9 * .09290304
G = 9.80665


def cruise(alt, map_inhg, rpm=2500, isa=0, group="hold"):
    name = f"cr{alt // 1000:02d}-{rpm // 100}-{round(map_inhg * 10)}" + (f"-isa{isa:+d}" if isa else "")
    argv = ["--case", "cruise", "--alt", alt, "--map", map_inhg, "--rpm", rpm, "--isa", isa]
    return dict(name=name, group=group, argv=argv)


def climb(alt, weight, flaps=0, isa=0, group="hold"):
    name = f"cl{alt // 1000:02d}-{weight}-f{flaps}" + (f"-isa{isa:+d}" if isa else "")
    argv = ["--case", "climb", "--alt", alt, "--weight", weight, "--flaps", flaps, "--isa", isa]
    return dict(name=name, group=group, argv=argv)


# Cruise rows are POH 5-22 to 5-25 at 2,600 lb. Climb rows are POH 5-17 to
# 5-20 and the balked-landing table. Fit cards span the corners of each table.
CARDS = [
    cruise(2000, 24.9, group="fit"),
    cruise(6000, 22.3, group="fit"),            # the only cruise fit point up to 1.19
    cruise(6000, 17.9, group="fit"),
    cruise(10000, 20.0, group="fit"),
    cruise(6000, 23.4, rpm=2700, group="fit"),
    climb(2000, 3150, group="fit"),
    climb(8000, 3150, group="fit"),
    climb(6000, 2600, group="fit"),
    climb(2000, 3150, flaps=50, group="fit"),
    climb(2000, 3150, flaps=100, group="fit"),
    cruise(4000, 25.2), cruise(4000, 19.7),
    cruise(8000, 21.6), cruise(8000, 17.2),
    cruise(12000, 18.5), cruise(12000, 15.2),
    cruise(14000, 17.1),
    cruise(2000, 27.1, rpm=2700), cruise(10000, 20.0, rpm=2700),
    cruise(6000, 22.3, isa=30), cruise(6000, 22.3, isa=-30),
    climb(4000, 3150), climb(12000, 3150),
    climb(2000, 2600), climb(10000, 2600),
    climb(6000, 2600, flaps=50), climb(6000, 2600, flaps=100),
    climb(6000, 3150, isa=20),
    # Added after the ISA +20 climb exposed the warm-day manifold-pressure loss.
    cruise(6000, 23.4, rpm=2700, isa=30),
    climb(2000, 3150, isa=20), climb(10000, 2600, isa=-15),
]
def standard_day():
    for r in t.rows("cruise"):
        if r["isa_delta_c"] == 0:
            yield cruise(int(r["pa_ft"]),r["map_inhg"],int(r["rpm"]),group="coverage")
    # A moving climb window needs a tabulated reference on both sides
    # of the target. Leave the end rows to a separate one-sided test.
    climbs = [r for r in t.rows("climb") if r["oat_c"] == "ISA"]
    for r in climbs:
        mass, flaps = int(r["weight_lb"]), int(r["flaps_pct"])
        levels = [s["pa_ft"] for s in climbs if s["weight_lb"] == mass and s["flaps_pct"] == flaps]
        if min(levels) < r["pa_ft"] < max(levels):
            yield climb(int(r["pa_ft"]),mass,flaps,group="coverage")


ORIGINAL = {c["name"] for c in CARDS}
COVERAGE = [c for c in standard_day() if c["name"] not in ORIGINAL]
BY_NAME = {c["name"]: c for c in CARDS+COVERAGE}
assert len(BY_NAME) == len(CARDS)+len(COVERAGE)


def group_cards(group):
    if group == "coverage":
        return COVERAGE
    return [c for c in CARDS if group in ("all",c["group"])]


def density(pa_ft, oat_c):
    pressure = 101325 * (1 - 6.87535e-6 * pa_ft) ** 5.2561
    return pressure / (287.05 * (oat_c + 273.15))


def physics(mean):
    """Propeller efficiency and the drag polar point realised in the sample window."""
    v = mean["tas_mps"]
    q = .5 * density(mean["pa_ft"], mean["oat_c"]) * v * v
    weight = mean["kg"] * G
    gamma = math.asin(max(-1., min(1., mean["fpm"] * .00508 / v)))
    alpha = math.radians(mean["alpha"])
    drag = mean["thrust_n"] * math.cos(alpha) - weight * math.sin(gamma)
    lift = weight * math.cos(gamma) - mean["thrust_n"] * math.sin(alpha)
    return dict(eta=mean["thrust_n"] * v / mean["shaft_w"], cl=lift / (q * WING_M2),
                cd=drag / (q * WING_M2), hp=mean["shaft_w"] / 745.7,
                j=v / (mean["rpm"] / 60 * 74 * .0254))


def summarise(folder, card=None):
    path = folder / "trial.json"
    if not path.exists():
        return dict(name=folder.name, status="no_record", folder=str(folder))
    log = json.loads(path.read_text(encoding="utf-8"))
    row = dict(name=card["name"] if card else folder.name.split("__")[0],
               group=card["group"] if card else BY_NAME.get(folder.name.split("__")[0], {}).get("group"),
               status=log["status"], folder=str(folder), error=log.get("error"),
               rejections=log.get("measurement_rejections"), settings=log.get("settings"),
               tunables=log.get("tunables"), version=log["args"].get("version"), acf=log.get("acf"),
               seconds=round(log.get("finished", 0) - log.get("started", 0)))
    if row["settings"]:
        row["changes"] = {name.rsplit("/", 1)[-1]: value for name, value in row["settings"].items()
                          if value != (row["tunables"] or {}).get(name)}
    comparison = log.get("comparison")
    if comparison:
        # Recompute the POH value from the stored sample means, so a later
        # correction to the table lookup applies to flights already made.
        mean = {k: v["mean"] for k, v in log["stats"].items()}
        metric, flags = comparison["metric"], log["args"]
        if metric == "fpm":
            expected = t.climb_targets(log["target"]["weight_lb"], mean["pa_ft"], mean["oat_c"],
                                       flags.get("flaps", 0))
        else:
            expected = t.cruise_at_sample(log["target"], mean)
        delta = mean[metric] - expected[metric]
        power = mean["power_pct"] - expected["power_pct"] if metric == "ktas" else None
        miss = abs(delta) > comparison["limit"] or (power is not None and abs(power) > 1.5)
        if accepted(row):
            row["status"] = row["status"].replace("within_tolerance_pending_log_review", "x").replace(
                "out_of_tolerance", "x").replace("x", "out_of_tolerance" if miss else "within_tolerance_pending_log_review")
        row.update(metric=metric, observed=mean[metric], expected=expected[metric], delta=delta,
                   error_pct=100 * delta / expected[metric], limit=comparison["limit"],
                   power_delta_pp=power, edges=expected.get("boundary_checks"),
                   pa_ft=mean["pa_ft"], isa_delta=mean["isa_delta"], lb=mean["kg"] / .45359237,
                   kias=mean["kias"], ktas=mean["ktas"], fpm=mean["fpm"], rpm=mean["rpm"],
                   map_inhg=mean["map_inhg"], gph=mean["gph"], power_pct=mean["power_pct"],
                   blade_deg=mean["blade_deg"], alpha=mean["alpha"], **physics(mean))
        row.update({key: mean[key] for key in t.OPTIONAL if key in mean})
    elif log.get("acquisition"):
        last = log["acquisition"][-1]
        row.update(last={k: round(last[k], 3) for k in (
            "pa_ft", "kias", "ktas", "fpm", "map_inhg", "rpm", "gph", "throttle", "mixture", "power_pct")})
    return row


def accepted(row):
    return row["status"].endswith(("within_tolerance_pending_log_review", "out_of_tolerance"))


def table(rows):
    lines = ["| Card | Set | Result | Sim | POH | Error | Power pp | Eta | CL | CD | L/D |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        if "observed" not in r:
            note = r.get("error") or r.get("rejections") or ""
            lines.append(f"| {r['name']} | {r.get('group')} | {r['status']} | | | | | | | | | {note} {r.get('last', '')}")
            continue
        unit = "kt" if r["metric"] == "ktas" else "fpm"
        power = "" if r["power_delta_pp"] is None else f"{r['power_delta_pp']:+.1f}"
        result = ("pass" if r["status"].endswith("within_tolerance_pending_log_review")
                  else "miss" if accepted(r) else "rejected")
        if r.get("settings"):
            result += " (diag)"
        lines.append(f"| {r['name']} | {r['group']} | {result} | {r['observed']:.1f} | {r['expected']:.1f} | "
                     f"{r['delta']:+.1f} {unit} | {power} | {r['eta']:.3f} | {r['cl']:.3f} | {r['cd']:.4f} | "
                     f"{r['cl'] / r['cd']:.2f} |" + (f" {r['rejections']}" if not accepted(r) else "")
                     + (f" {json.dumps(r['changes'])}" if r.get("changes") else ""))
    if len({(r.get("version"),r.get("acf")) for r in rows if accepted(r)}) > 1:
        lines.append("Mixed versions or aircraft paths. Report each build separately for error statistics.")
        return "\n".join(lines)
    for group in ("fit", "hold", "coverage"):
        for metric, unit in (("ktas", "kt"), ("fpm", "fpm")):
            errors = [r["delta"] for r in rows if accepted(r) and not r.get("settings")
                      and r.get("group") == group and r.get("metric") == metric]
            if errors:
                rms = math.sqrt(statistics.fmean(e * e for e in errors))
                lines.append(f"{group} {metric}: n={len(errors)} mean {statistics.fmean(errors):+.1f} {unit}, "
                             f"rms {rms:.1f}, worst {max(errors, key=abs):+.1f}")
    return "\n".join(lines)


def run(args):
    names = [n for n in (args.cards.split(",") if args.cards else
                         [c["name"] for c in group_cards(args.group)])]
    unknown = [n for n in names if n not in BY_NAME]
    if unknown:
        raise SystemExit(f"Unknown cards {unknown}. Known: {sorted(BY_NAME)}")
    args.out.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + args.budget_min * 60
    if args.deadline:
        deadline = min(deadline, time.monotonic() + args.deadline - time.time())
    rows, pending = [], list(names)
    attempts = {n: 0 for n in names}
    while pending:
        name = pending[0]
        remaining = deadline - time.monotonic()
        if remaining < 270:
            break
        pending.pop(0)
        attempts[name] += 1
        folder = args.out / name
        suffix = 1
        while folder.exists():
            suffix += 1
            folder = args.out / f"{name}__{suffix}"
        card = BY_NAME[name]
        command = [sys.executable, str(HERE / "trial.py"), "--port", str(args.port), "--out", str(folder),
                   "--version", str(args.version), "--acf", args.acf, *map(str, card["argv"])]
        for item in args.set or []:
            command += ["--set", item]
        started = time.monotonic()
        with (args.out / (folder.name + ".log")).open("w", encoding="utf-8") as stream:
            try:
                code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                      timeout=min(300, remaining - 20)).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
        row = summarise(folder, card)
        row.update(exit=code, wall_s=round(time.monotonic() - started))
        rows.append(row)
        with (args.out / "matrix.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row) + "\n")
        print(name, row["status"], row.get("delta"), row.get("error") or row.get("rejections") or "", flush=True)
        if not accepted(row) and attempts[name] <= args.retry:
            pending.append(name)
    print(table(rows))
    if pending:
        print("NOT FLOWN (session budget):", ",".join(pending))
    return 3 if pending else 0


def report(args):
    best, attempts = {}, []
    for folder in args.folders:
        for path in sorted(folder.glob("*/trial.json"), key=lambda p: p.stat().st_mtime):
            row = summarise(path.parent)
            attempts.append(row)
            key = (row["name"],row.get("version"),row.get("acf"),json.dumps(row.get("settings"), sort_keys=True))
            if key not in best or accepted(row) or not accepted(best[key]):
                best[key] = row
    order = {c["name"]: i for i, c in enumerate(CARDS+COVERAGE)}
    rows = sorted(attempts if getattr(args,"attempts",False) else best.values(),
                  key=lambda r: (order.get(r["name"], 99), str(r.get("settings"))))
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1), encoding="utf-8", newline="\n")
    print(table(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    fly = sub.add_parser("run")
    fly.add_argument("--port", type=int, required=True)
    fly.add_argument("--out", type=Path, required=True)
    fly.add_argument("--group", choices=["fit", "hold", "all", "coverage"], default="all")
    fly.add_argument("--cards", help="Comma-separated card names instead of a group")
    fly.add_argument("--budget-min", type=float, default=36., help="Stop starting cards near the session limit")
    fly.add_argument("--deadline", type=float, help="Unix time of the session limit, shared by a job's steps")
    fly.add_argument("--retry", type=int, default=1, help="Repeats of a rejected or failed card")
    fly.add_argument("--version", type=int, default=VERSION)
    fly.add_argument("--acf", default="Aircraft/SR20 G6 Field Edition/SR20_G6.acf")
    fly.add_argument("--set", action="append", metavar="DATAREF=VALUE")
    show = sub.add_parser("report")
    show.add_argument("folders", type=Path, nargs="+")
    show.add_argument("--json", type=Path)
    show.add_argument("--attempts",action="store_true",help="Retain all repetitions and rejected attempts")
    listing = sub.add_parser("list")
    listing.add_argument("--group", choices=["fit","hold","all","coverage"], default="all")
    args = parser.parse_args()
    if args.action == "list":
        for card in group_cards(args.group):
            print(card["name"], card["group"], *card["argv"])
        return 0
    return run(args) if args.action == "run" else report(args)


if __name__ == "__main__":
    raise SystemExit(main())
