"""Compare complete rotation trials, including every return and diagnostic miss."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import rotation_trial
import runway_limits


def digest(data):
    return hashlib.sha256(data).hexdigest()


def capture(root):
    result = rotation_trial.review(root)
    if result["release_eligible"] or len(result["cases"]) != len(rotation_trial.CASES):
        raise ValueError("Expected a complete diagnostic rotation trial")
    rows = []
    for name, entry in result["cases"].items():
        data = (root/name/"takeoff.json").read_bytes()
        card = json.loads(data)
        trace = json.dumps(card["trace"], sort_keys=True, allow_nan=False, separators=(",", ":"))
        rows.append(dict(name=name, capture_sha256=digest(data), trace_sha256=digest(trace.encode()),
                         **entry))
    return dict(session=result["session"], log_sha256=digest((root/"Log.txt").read_bytes()), rows=rows)


def summarize(sessions):
    if (len(sessions) < 2 or len({s["log_sha256"] for s in sessions}) != len(sessions)
            or len({s["session"] for s in sessions}) != len(sessions)
            or any(len(s["rows"]) != len(rotation_trial.CASES) for s in sessions)):
        raise ValueError("Repeat requires independent, complete sessions")
    rows = [r for s in sessions for r in s["rows"]]
    if len({r["trace_sha256"] for r in rows}) != len(rows) or len({r["aircraft"] for r in rows}) != 1:
        raise ValueError("Repeated trace or mixed aircraft")
    groups = {}
    for s in sessions:
        for case, r in zip(rotation_trial.CASES, s["rows"], strict=True):
            field, runway, weight, temp = case
            if ((r["field"], r["runway"], r["weight_lb"]) != case[:3]
                    or not r["pilot_variant"] or r["distances"] != runway_limits.compare(r["error_pct"])
                    or r["distance_limits_pct"] != runway_limits.LIMITS
                    or r["count_returns"] < 0 or r["count_returns"] and not r["failed_checks"]
                    or not set(r["distances"]["current_misses"]).issubset(r["failed_checks"])):
                raise ValueError("Inconsistent case, pilot, distance or contact review")
            key = f"{field}-{runway}-{weight}-{temp if temp is not None else 'ISA'}"
            groups.setdefault(key, []).append(r)

    def scores(batch):
        def span(values):
            numbers = list(values)
            if not all(map(math.isfinite, numbers)):
                raise ValueError("Nonfinite result")
            return [min(numbers), max(numbers)]
        clear = [r for r in batch if not r["failed_checks"]]
        return dict(flights=len(batch), clear=len(clear),
                    previous_distance_misses=sum(bool(r["distances"]["previous_misses"]) for r in batch),
                    current_distance_misses=sum(bool(r["distances"]["current_misses"]) for r in batch),
                    newly_clear=sum(bool(r["distances"]["previous_misses"]) for r in clear),
                    flights_with_returns=sum(bool(r["count_returns"]) for r in batch),
                    returns=sum(r["count_returns"] for r in batch),
                    flags=dict(Counter(flag for r in batch for flag in dict.fromkeys(r["failed_checks"]))),
                    crossing_kias=span(r["measured"]["crossing_kias"] for r in batch),
                    lift_kias=span(r["measured"]["liftoff_kias"] for r in batch),
                    roll_pct=span(r["error_pct"]["roll_ft"] for r in batch),
                    total_pct=span(r["error_pct"]["total_ft"] for r in batch))

    return dict(release_eligible=False, aircraft=rows[0]["aircraft"], totals=scores(rows),
                conditions={k: scores(v) for k, v in groups.items()}, sessions=sessions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", type=Path, nargs="+")
    result = summarize([capture(root) for root in parser.parse_args().sessions])
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["totals"]["clear"] == result["totals"]["flights"] else 2)
