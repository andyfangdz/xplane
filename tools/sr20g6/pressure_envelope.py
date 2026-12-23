"""Measure the stopped MAP error at different ambient pressures.

Use the same stationary test and restoration as rest_pressure. No assumed
ratio between stopped MAP and ambient. A comparison outside the display
tolerance is a recorded failure (exit 2). Invalid setup aborts the queue.
"""
import argparse
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median
import sys

import rest_pressure as p


class PressureNotReached(ValueError):
    """Weather readback did not establish the requested comparison."""


def sources():
    return p.sources() | {Path(__file__).name: hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def measure(log):
    """Apply the same setup checks to a preserved run even when its original gate failed."""
    field, qnh = log["field"], log["qnh"]
    if (log["version"] != 138 or not p.restrict(log["acf"]) or log["cycle"] or log["panels"]
            or log["captures"] or field not in ("KCDW", "KSLC") or not 980 <= qnh <= 1045
            or log["request"] != p.request(log["acf"], field, qnh)
            or any(log["sample_refs"].get(k) != v for k, v in p.REFS.items())
            or log["restore_errors"] or not log["paused_after"] or not log["restored"]["parked"]
            or log["restored"]["running"] or log["restored"]["mp_fault"] or any(log["restored"]["battery"])):
        raise ValueError("Unexpected pressure comparison or incomplete restoration")
    if qnh != p.STD and any(not abs(log["weather_before"][k]-log["weather_after"][k]) <= 2
                            for k in p.WEATHER):
        raise ValueError("Pressure controls not restored")
    field_ft = p.sc.ground.RUNWAYS[field][-1]
    expected = p.sc.ground.pressure_altitude(qnh, field_ft)
    rest = [r for r in log["trace"] if r["phase"] == "rest"]
    if not rest or rest[-1]["time"]-rest[0]["time"] < 11.:
        raise ValueError("Missing stationary hold")
    tail = [r for r in rest if rest[-1]["time"]-r["time"] <= 4.]
    if (len(tail) < 12 or tail[-1]["time"]-tail[0]["time"] < 3.4
            or any(not 0 < b["time"]-a["time"] < .8 for a, b in pairwise(tail))):
        raise ValueError("Insufficient steady pressure data")
    errors, ratios, differences = [], [], []
    for r in tail:
        if (not all(math.isfinite(r[k]) for k in p.VALUES)
                or r["paused"] or r["path_override"] or r["starter"] or r["version"] != 138
                or any(r[k] != 1 for k in ("state_ok", "active", "aircraft_match", "eis_registered",
                                           "eis_selected", "parked"))
                or r["gear"] != [1, 1, 1] or abs(r["groundspeed"]) >= .25 or not 0 <= r["drift_m"] < .5
                or r["applied"] <= .97 or r["battery"] != [1, 1] or not r["volts"][2] > 12
                or r["running"] or r["coupled"] or abs(r["rpm"]) >= 1 or r["mp_fault"] or r["gea_fault"]
                or abs(r["elev_m"]/.3048-field_ft) > 70):
            raise ValueError("Invalid aircraft or weather state")
        local = r["ambient_pa"]/p.PA_PER_INHG
        raw = r["map_inhg"]
        if (not 20 < local < 33 or abs(local-p.reference_pressure.pressure(r["pressure_alt_ft"])) > .025
                or not 10 < raw < 35 or abs(r["field_map_inhg"]-raw) > .002
                or abs(r["gauge_map_inhg"]-raw) > .02):
            raise ValueError("Invalid local or native reading")
        errors.append(r["eis_map_inhg"]-local)
        differences.append(raw-local)
        ratios.append(raw-local*28.92/29.92)
    if any(abs(r["pressure_alt_ft"]-expected) > 100 for r in tail):
        raise PressureNotReached("Requested pressure altitude was not achieved")
    fields = ("pressure_alt_ft", "elev_m", "map_inhg", "field_map_inhg", "gauge_map_inhg", "eis_map_inhg", "rpm")
    result = {k: median(r[k] for r in tail) for k in fields}
    return dict(result, samples=len(tail), ambient_inhg=median(r["ambient_pa"] for r in tail)/p.PA_PER_INHG,
                raw_minus_local=median(differences), raw_minus_ratio=median(ratios),
                indicated_minus_local=median(errors), max_error=max(map(abs, errors)),
                within_tolerance=max(map(abs, errors)) <= .005)


def outcome(result):
    return "within_tolerance_pending_log_review" if result["within_tolerance"] else "outside_tolerance"


def review(log):
    if log["sources"] != sources() or log.get("error"):
        raise ValueError("Source or execution changed")
    result = measure(log)
    if log["status"] != outcome(result) or log["result"] != result:
        raise ValueError("Pressure result changed on replay")
    return result


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "review":
        for path in sys.argv[2:]:
            print(json.dumps(review(json.loads(Path(path).read_bytes())), indent=1, allow_nan=False))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, required=True, choices=[138])
    parser.add_argument("--acf", required=True)
    parser.add_argument("--qnh", type=float, default=p.STD)
    parser.add_argument("--field", choices=["KCDW", "KSLC"], default="KCDW")
    a = parser.parse_args()
    if not p.restrict(a.acf) or not 980 <= a.qnh <= 1045:
        parser.error("Use a separate 1.38 trial and valid weather")
    a.baseline = a.rich_crank = a.intake = a.hot_mixture = a.warm_restart = False
    a.warmup = True
    a.hot_hold, a.crank_sec, a.idle_ratio = False, 2., None
    a.shots, a.cycle = None, False
    a.out.mkdir(parents=True)
    log = dict(status="incomplete", version=138, field=a.field, qnh=a.qnh, sources=sources(),
               request=p.request(a.acf, a.field, a.qnh), panels=False, cycle=False, captures={})
    with (a.out/"pressure-envelope.json").open("x", encoding="utf8") as stream:
        try:
            with p.t.XPlaneApi(a.port, timeout=25, workers=12) as api:
                p.run(api, a, log)
            result = log["result"] = measure(log)
            log["status"] = outcome(result)
            print(log["status"], result, flush=True)
            return 0 if result["within_tolerance"] else 2
        except PressureNotReached as exc:
            log.update(status="rejected", error=repr(exc))
            print(str(exc), flush=True)
            return 2
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    raise SystemExit(main())
