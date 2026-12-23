"""Recheck coupled VS power recoveries from saved observations.

Supply one or more usp.json paths. Prints CSV, one result per log,
including rejected or unfinished flights. This does not start X-Plane.
"""
import argparse
import csv
import json
from pathlib import Path
import sys

import afcs_usp as usp


def trim_interval(trace, onset, power):
    """Report the fixed-trim interval that contains the initial speed crossing.

    Compare with the actual sample at the event. Do not join widely spaced
    observations or infer actuator torque, a fault, or continuous motor time.
    The optional native annunciators and wall clock are collected separately.
    """
    if not trace:
        return {}
    index = min(range(len(trace)), key=lambda k: abs(trace[k]["time"]-onset))
    initial = trace[index]
    if abs(initial["time"]-onset) > .18:
        return {}
    def same(a, b):
        return (0. <= b["time"]-a["time"] <= .45
                and abs(b["trim"]-initial["trim"]) <= 1e-6
                and abs(a["trim"]-initial["trim"]) <= 1e-6)

    first = last = index
    while first and same(trace[first-1], trace[first]):
        first -= 1
    while last+1 < len(trace) and same(trace[last], trace[last+1]):
        last += 1
    samples = trace[first:last+1]
    a, b = samples[0], samples[-1]
    duration = b["time"]-a["time"]
    if duration < .5:
        return {}
    result = dict(still_s=round(duration, 3), still_start_s=round(a["time"]-power, 3),
                  still_end_s=round(b["time"]-power, 3), still_kt=round(a["kias"], 3))
    if "servo_pitch" in a:
        servo = [s["servo_pitch"] for s in samples]
        result.update(servo_min=round(min(servo), 4), servo_max=round(max(servo), 4))
    if "running_s" in a:
        result["sim_running_s"] = round(b["running_s"]-a["running_s"], 3)
    if "wall_elapsed_s" in a and "wall_elapsed_s" in b:
        result["wall_s"] = round(b["wall_elapsed_s"]-a["wall_elapsed_s"], 3)
    for key in ("trim_ann_up", "trim_ann_down", "trim_ann_fail", "trim_ann_off", "trim_external"):
        if key in a:
            result["any_"+key] = int(any(s[key] for s in samples))
    return result


def metrics(log):
    """Report all samples up to the recovery photograph, even after handback."""
    power = log["power_time"]
    onset = log["event"]["time"]
    trace = [s for s in log["trace"] if s["phase"] != "restored"]
    low = [s for s in trace if onset <= s["time"] <= power]
    high = [s for s in trace if s["time"] >= power]
    if not low or not high or any(a["time"] > b["time"] for a, b in zip(trace, trace[1:])):
        raise ValueError("Incomplete or unordered observation")
    edge = high[0]
    # The threshold is a displacement of 0.3% of full nose-up travel,
    # not a measurement of a real motor's switch-on time.
    lower = next((s for s in high if s["trim"] < edge["trim"]-.003), None)
    back = next((s for s in high if not s["usp"]), None)

    def excess(s):
        return s["fpm"]-s["vvi_dial_fpm"]

    peak = max(high, key=excess)
    end = high[-1]

    def seconds(s):
        return round(s["time"]-power, 3) if s is not None else ""

    return dict(rate=edge["vvi_dial_fpm"], settle_s=log.get("settle", 0),
                entry_ft=log.get("entry_ft", 6000),
                establish_s=log.get("establish", 0), ramp_s=log.get("ramp", 0),
                wait_s=log.get("wait_s", 7), observed_wait_s=round(power-onset, 3),
                turn=log.get("turn") or "", follow=int(log.get("follow", False)),
                min_idle_kt=round(min(s["kias"] for s in low), 3), trim=round(edge["trim"], 4),
                trim_lower_s=seconds(lower), back_s=seconds(back), peak_s=seconds(peak),
                min_all_kt=round(min(s["kias"] for s in low+high), 3),
                end_s=seconds(end), peak_error_fpm=round(excess(peak), 2),
                end_error_fpm=round(excess(end), 2), **trim_interval(trace, onset, power))


def evaluate(path, follow=False, mistrim=False):
    row = dict(session=path.parent.parent.name, flight=path.parent.name, status="", result="PASS")
    try:
        log = json.loads(path.read_text(encoding="utf8"))
        row["status"] = log["status"]
        if log["mode"] != "vs" or log.get("exit", "power") != "power":
            raise ValueError("Expected a VS power recovery")
        if "power_time" in log:
            row.update(metrics(log))
        failures = []
        if log["status"] not in ("passed", "observed"):
            failures.append(log.get("error", "Incomplete observation"))
        if follow and not log.get("follow"):
            failures.append("No extended observation")
        if mistrim:
            try:
                usp.check_mistrim(log, path.parent)
            except (ValueError, KeyError, RuntimeError) as error:
                failures.append("ELE "+str(error))
        try:
            usp.assess(log, path.parent)
        except (ValueError, KeyError, RuntimeError) as error:
            failures.append(str(error))
        if failures:
            row["result"] = " | ".join(failures)
    except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError) as error:
        row["result"] = repr(error)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--follow", action="store_true", help="Require the extended observation")
    parser.add_argument("--mistrim", action="store_true", help="Also compare ELE in all pilot captures")
    args = parser.parse_args()
    rows = [evaluate(path, args.follow, args.mistrim) for path in args.logs]
    fields = list(dict.fromkeys(k for row in rows for k in row if k != "result"))
    writer = csv.DictWriter(sys.stdout, fieldnames=fields+["result"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return int(any(r["result"] != "PASS" for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
