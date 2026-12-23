"""Independent references for static_power.py. Keep the schedules separate.

Compare by RPM with CAFUC2 and, only for the upper end of this sweep,
read the local sea-level curves in the Lycoming IO-390-C IOM. Never infer
a pilot's mixture selection from a recording. This is simulator development
data, unsuitable for engine adjustment or flight planning.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median

import reference_fleet as fleet
import static_power as card

LYCOMING = "https://www.lycoming.com/sites/default/files/attachments/IOM-IO-390-C%2520Series%2520-%25201-31-17.pdf"


def lycoming(rpm, manifold, oat_c, shaft_hp):
    """Approximate 2,000–2,500 RPM region of Figs C-1 and C-3.

    The near-sea-level comparison ignores 171 feet of pressure altitude
    and assumes the chart's sea-level inlet temperature correction.
    C-3 is indexed by measured shaft power, independently of C-1.
    No full-rich curve on C-3. Retain the two manual-mixture readings.
    """
    result = {}
    if (not all(map(math.isfinite, (rpm, manifold, oat_c, shaft_hp)))
            or not 2000 <= rpm <= 2500 or not 18 <= oat_c <= 22):
        return result
    # Local estimates at 100 RPM intervals, interpolated between lines.
    # In C-1 use 22 inHg and the slope in the vicinity of 20–24 inHg.
    # For C-3 use 130 hp, and the separate slopes in lb/(hp h).
    at = (rpm-2000)/100
    index = min(4, math.floor(at))

    def between(row):
        return row[index] + (row[index+1]-row[index])*(at-index)

    if 19 <= manifold <= 26:
        hp = (between([98.8, 105.5, 111.8, 119., 126., 132.])
              + between([8.05, 8.45, 8.6, 8.45, 8.6, 9.])*(manifold-22))
        result["sea_level_hp"] = hp * math.sqrt(288.15/(273.15+oat_c))
    if .45*215 <= shaft_hp <= 140:
        rich = between([60.2, 61.1, 62., 63., 64., 65.])
        lean = between([52.7, 53.5, 54.3, 55.1, 56., 56.9])
        result.update(best_power_gph=(rich + .40*(shaft_hp-130))/6,
                      best_economy_gph=(lean + .35*(shaft_hp-130))/6)
    return result


def compare(log, reference):
    """Recompute the sweep and report misses, even when one row is unstable."""
    if (reference["sha256"] != fleet.SHA256 or reference["files"] != 30
            or reference["source"] != fleet.SOURCE):
        raise ValueError("Unexpected fleet")
    if log["request"]["data"]["runway_start"]["airport_id"] != "KCDW":
        raise ValueError("The pressure approximation is only for the Caldwell sweep")
    results = []
    for p in card.review(log):
        rpm, manifold = p["rpm"], p["map_inhg"]
        shaft = p["shaft_w"] / 745.699872
        r = dict(target=p["target"], rpm=rpm, steady=p["steady"], map_inhg=manifold,
                 shaft_hp=shaft, fuel=p["delivered_gph"], instrument=p["gph"],
                 oil_f=p["oil_f"], **{k: mean(p[f"{k}{n}_f"] for n in range(1, 5))
                                      for k in ("cht", "egt")})
        results.append(r)
        if not p["steady"]:
            continue
        r.update(lycoming(rpm, manifold, p["oat_c"], shaft))
        if log.get("series", "standard") not in card.FLEET:
            continue
        f = reference["static"][str(p["target"])]
        if not f["files"]:
            continue
        r["files"] = f["files"]
        for key, name in [("fuel", "gph"), ("cht", "cht_f"), ("egt", "egt_f")]:
            ref = f[name]
            r[key+"_error"] = r[key] - ref["median"]
            r[key+"_in_range"] = ref["low"] <= r[key] <= ref["high"]
    rows = [r for r in results if r.get("files", 0) >= 3 and r["oil_f"] >= 140]
    summary = dict(used=[r["target"] for r in rows])
    for key in ("fuel", "cht", "egt"):
        if rows:
            values = [r[key+"_error"] for r in rows]
            summary[key] = dict(mean_absolute=mean(map(abs, values)), median_signed=median(values),
                                inside=sum(r[key+"_in_range"] for r in rows))
    return dict(version=log["version"], mixture=log["mixture"], points=results, summary=summary,
                series=log.get("series", "standard"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fleet", type=Path, help="Original CAFUC2.zip")
    p.add_argument("traces", type=Path, nargs="+", help="static_power.json files")
    args = p.parse_args()
    reference = fleet.summarize([fleet.observe(r) for r in fleet.flights(args.fleet)])
    print(json.dumps(dict(source=fleet.SOURCE, manufacturer=LYCOMING,
                          trials=[compare(json.loads(x.read_bytes()), reference) for x in args.traces]),
                     allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
