"""Check X-Plane's discrete tank updates in stable cruise and climb windows.

Read existing trial.py results only. The engine flow and elapsed-time integral
remain independent of the observed tank quantity. This comparison never
changes a flight score or fills a missing fuel sample.
"""
import argparse
import json
import math
from pathlib import Path
import re

REFS = dict(fuel="sim/flightmodel/weight/m_fuel", time="sim/time/total_flight_time_sec",
            fuel_kg_s="sim/flightmodel/engine/ENGN_FF_")


def compare(log):
    rows = log["samples"]
    version = log["args"]["version"]
    if (version < 137 or not re.fullmatch(rf"Aircraft/SR20 G6 Field Trials/r{version}[a-z]/SR20_G6\.acf",
                                          log["acf"])
            or any(log["refs"][k] != v for k, v in REFS.items()) or log["settings_before"]
            or len(rows) != 15 or log["measurement_rejections"]
            or any(not r["active"] or not r["running"] or r["paused"] or r["path_override"]
                   or r["version"] != version or not all(math.isfinite(r[k]) for k in
                       ("time", "fuel_kg_s", "fuel_0", "fuel_1"))
                   or min(r["fuel_0"], r["fuel_1"], r["fuel_kg_s"]) <= 0 for r in rows)):
        raise ValueError("Expected a complete stabilized climb or cruise window")
    flow = [s["fuel_kg_s"] for s in rows]
    if max(flow)/min(flow) > 1.04:
        raise ValueError("Unsteady flow")
    if any(r["fuel_1"] != rows[0]["fuel_1"] for r in rows):
        raise ValueError("Other tank changed during flight")
    elapsed = rows[-1]["time"] - rows[0]["time"]
    delivered = charged = 0.
    drops = []
    for a, b in zip(rows, rows[1:]):
        dt = b["time"]-a["time"]
        change = a["fuel_0"]-b["fuel_0"]
        if not .5 <= dt <= 1.5 or change < 0:
            raise ValueError("Inconsistent time or fuel increased")
        rate = (a["fuel_kg_s"]+b["fuel_kg_s"])/2
        delivered += rate*dt
        if change > 0:
            drops.append(100*(change/rate-1.))
            charged += rate
    if not drops:
        raise ValueError("No measured tank draws")
    mass = rows[0]["fuel_0"]-rows[-1]["fuel_0"]
    # These are observed changes. A gap covering two draws produces one
    # large difference. Preserve it as unresolved, never infer two events.
    peak = max(map(abs, drops))
    resolved = (abs(elapsed-len(drops)) <= 1.05 and abs(mass-delivered) <= 1.05*max(flow)
                and peak <= 1.)
    return dict(version=version, elapsed_s=elapsed, changes=len(drops), tank_loss_kg=mass,
                integrated_kg=delivered, raw_difference_pct=100*(mass/delivered-1.),
                per_change_kg_total=charged, per_change_difference_pct=100*(mass/charged-1.),
                peak_single_change_pct=peak, consistent_with_one_second_steps=resolved)


def review(paths):
    rows = []
    seen = set()
    aircraft = set()
    for path in paths:
        log = json.loads(path.read_bytes())
        error = compare(log)
        signature = tuple((r["time"], r["fuel_0"], r["fuel_kg_s"]) for r in log["samples"])
        if signature in seen:
            raise ValueError("Duplicate flight")
        seen.add(signature)
        aircraft.add(log["acf"])
        rows.append(dict(flight=path.parent.name, flight_score=log["status"], **error))
    if len(aircraft) != 1:
        raise ValueError("Expected one aircraft build")
    return dict(aircraft=aircraft.pop(), flights=rows, changes=sum(q["changes"] for q in rows),
                unresolved=[q["flight"] for q in rows if not q["consistent_with_one_second_steps"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", help="Individual trial.py results")
    results = review(parser.parse_args().files)
    print(json.dumps(results, indent=2, allow_nan=False))
    return 2 if results["unresolved"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
