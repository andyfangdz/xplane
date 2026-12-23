"""Review frame peaks in a numbered session recorded with touchdown_probe.cpp."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runway_gate
from runway_limits import pilot_id
import touchdown_frames as frames


def time_window(trace, end):
    """Integrate observed load from first main contact to an exact elapsed time.

    Interpolate only across the enclosing step. Also retain each adjacent
    sample hold to show sensitivity to integration at the observer cadence.
    These are descriptive checks and never substitute for the raw peak.
    """
    if (not 0 < end <= 1 or len(trace) < 2 or trace[0]["elapsed"] != 0.
            or trace[-1]["elapsed"] < end or not trace[0]["mains"]):
        raise ValueError("Incomplete touchdown window")
    spans = []
    for a, b in zip(trace, trace[1:]):
        dt = b["elapsed"] - a["elapsed"]
        if not (0 < dt <= .100002 and all(math.isfinite(row[k]) for row in (a, b)
                                          for k in ("elapsed", "gear_N", "g"))):
            raise ValueError("Invalid frame or clock")
        if a["elapsed"] < end:
            spans.append((a, b, dt, min(dt, end-a["elapsed"])))

    def integral(key, fraction):
        return math.fsum((a[key]+(b[key]-a[key])*fraction(h/dt))*h for a, b, dt, h in spans)

    def measure(fraction):
        return dict(mean_g=integral("g", fraction)/end, gear_impulse_Ns=integral("gear_N", fraction))

    return dict(through_s=end, intervals=len(spans), largest_step_s=max(v[2] for v in spans),
                left_hold=measure(lambda x: 0.), right_hold=measure(lambda x: 1.),
                **measure(lambda x: .5*x))


def response(impact):
    if "trace" not in impact:
        return None
    if len(impact["trace"]) != impact["frames"]:
        raise ValueError("Missing frames")
    return [time_window(impact["trace"], t) for t in (.05, .10, .25, .50, 1.)]


def review(folder, *continuations):
    rows = []
    cards = runway_gate.load_session(folder, *continuations, screens=[], require_impacts=True)
    for name, kind, card in cards:
        if kind != "landing":
            continue
        result = runway_gate.evaluate([(name, kind, card)])["runs"][0]
        peak = result["impact"]
        rows.append(dict(peak, run=name, aircraft=card["acf"], version=card["version"],
                         flaps=card["flaps_pct"], oat=card["requested_oat_c"],
                         pilot=card["script_sha256"], profile=card["pilot_profile"],
                         brakes=card.get("brake_profile", "standard"), technique=card["technique"],
                         day=result["day"], field=result["field"], failures=result["failures"],
                         response=response(peak),
                         observer_over_2_2g=peak["peak_g"] > frames.LIMIT_G))
    if not rows:
        raise ValueError("No recorded landings")
    return rows


def pair_rows(rows, reference):
    """Use adjacent pairs in either order. Preserve repeats and rejected flights."""
    if (not rows or len(rows) % 2 or len({r["aircraft"] for r in rows}) != 2
            or len({(r["version"], r["aircraft"]) for r in rows}) != 2):
        raise ValueError("Expected complete pairs of two aircraft")
    pairs = []
    for i in range(0, len(rows), 2):
        a, b = rows[i:i+2]
        if b["version"] == reference:
            a, b = b, a
        if a["version"] != reference or b["version"] == reference or (
                pilot_id("landing", a["pilot"]) != pilot_id("landing", b["pilot"])) or any(
                a[k] != b[k] for k in ("profile", "brakes", "technique", "flaps", "oat", "day", "field")):
            raise ValueError(f"Unmatched landings {a['run']} and {b['run']}")
        pairs.append(dict(reference=a["run"], candidate=b["run"],
                          delta_g=b["peak_g"]-a["peak_g"],
                          trace_delta_g=b["external_g"]-a["external_g"],
                          delta_gear_N=b["peak_gear_N"]-a["peak_gear_N"],
                          delta_sink_fpm=b["sink_fpm"]-a["sink_fpm"]))
    return pairs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("--continuation", action="append", default=[], type=Path,
                        help="Append a numbered session in chronological order")
    parser.add_argument("--pair-against", type=int, metavar="VERSION",
                        help="Also compare consecutive matched pairs to the named reference version")
    args = parser.parse_args()
    records = review(args.session, *args.continuation)
    result = records if args.pair_against is None else dict(
        flights=records, pairs=pair_rows(records, args.pair_against))
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(2 if any(r["failures"] or r["observer_over_2_2g"] for r in records) else 0)
