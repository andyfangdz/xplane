"""Cross-check departure counters and compare G, Y, Z and U on the same recorded motion.

Diagnostic only. X-Plane decides wheel contact. The first logged frame lacks
the preceding coefficient and both histories. Show two speed seeds separately.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from departure_log import departures, PREFIX
from gear_screen import curve, reaction
from wheel_log import frame_edges

TAU = 771. / 3131.84
KNEE = .04


def leg(rows, wheel, values, revised, initial, *, rate_history=False, applied=False,
        double_travel=False, fast_memory=False):
    """The two extra terms are offline sensitivity tests only."""
    if (double_travel or fast_memory) and not applied:
        raise ValueError("Travel and fast-extension checks require U")
    if applied and not rate_history:
        raise ValueError("U requires the Z rate correction")
    if rate_history and not revised:
        raise ValueError("The Z rate correction uses Y's travel limit")
    h, previous, scale, fast = initial, None, 1., 0.
    for r in rows:
        x = r["def_m"][wheel]
        v = r["rate_mps"][wheel]
        # A callback cannot adjust a force X-Plane has already measured.
        yield reaction((*values[:4], values[4]*scale), x, v), scale
        if x <= 0 or v >= 0:
            h, previous, fast = 0., None, 0.
            speed = v if x > 0 else -r["vy_mps"]
            scale = 1. if speed <= .12 else (290. + (771.-290.)*.12/speed)/771.
            continue
        s = -v
        rate = min(s, KNEE)
        relaxation = TAU * max(1., scale) if applied else TAU
        decay = math.exp(-r["dt"]/relaxation)
        h = rate + max(0., h-rate)*decay
        p = x if previous is None else previous
        previous = x - max(x-p, 0.)*decay
        limit = TAU * max(s, KNEE if revised else h)
        travel = max(0., min(x, limit)-p)
        lag = max(0., h-max(rate, previous/TAU)) if rate_history else 0.
        transient = travel/(TAU*max(s, KNEE))
        if double_travel:
            transient *= 2
        if fast_memory:
            # Extend the rate history from the rebound knee up to the
            # 120 mm/s compression breakpoint with the nominal time constant.
            above = min(.12-KNEE, max(0., s-KNEE))
            fast = above + max(0., fast-above)*math.exp(-r["dt"]/TAU)
            transient += 1.5*(fast-above)/max(s, KNEE)
        scale = min(2., (h+lag)/rate + transient)


def replay(event, values, revised, initial, *, rate_history=False, applied=False):
    rows = event["frames"]
    lift = event["lift"]
    if any(r["ground"][0] for r in rows):
        raise ValueError("Nose wheel in takeoff measurement window")
    legs = [list(leg(rows, i, values, revised, initial, rate_history=rate_history,
                     applied=applied)) for i in (1, 2)]
    loads = [a[0]+b[0] for a, b in zip(*legs)]
    if not loads[0] or loads[-1]:
        return dict(bracketed=False)
    first = loads.index(0.)
    returns = [i for i in range(first+1, len(rows)) if loads[i] and not loads[i-1]]
    return dict(bracketed=True, first_zero_s=rows[first]["t"], returns=len(returns),
                peak_after_zero_n=max(loads[first:]), peak_from_recorded_lift_n=max(loads[lift:]),
                at_returns=[dict(frame=i, observed_n=r["gear_N"], estimate_n=loads[i],
                                 left_ratio=legs[0][i][1], right_ratio=legs[1][i][1])
                            for i, r in enumerate(rows) if i > lift and any(r["ground"])],
                max_error_n=max(abs(r["load_N"][wheel]-result[i][0])
                                for wheel, result in enumerate(legs, 1)
                                for i, r in enumerate(rows) if i))


def starts(lines):
    groups = []
    for line in lines:
        if "I/FLT: Init dat_p0 type:" in line:
            groups.append((line, []))
        if PREFIX in line:
            if not groups:
                raise ValueError("Unassigned departure")
            groups[-1][1].append(line)
    if not groups or groups[0][1]:
        raise ValueError("Missing or moving initial start")
    return groups[1:]


def assignments(folder):
    """Pair each simulator start with one numbered card, including approach repositions."""
    groups = starts((folder/"Log.txt").read_text(encoding="utf8", errors="replace").splitlines())
    flights = sorted(p for p in folder.glob("????-*/*.json") if p.stem in ("landing", "takeoff"))
    if not flights or len(groups) != len(flights):
        raise ValueError("Check all starts against runway cards")
    for path, (init, trace) in zip(flights, groups, strict=True):
        events = list(departures(trace))
        if path.stem == "landing":
            if "'lle_air_start'" not in init or any(not all(e["frames"][0]["ground"]) for e in events):
                raise ValueError("Unexpected departure at approach start")
        elif (not events or "'runway_start'" not in init or any(events[-1]["frames"][-1]["ground"])
              or any(e["frames"][-1]["t"] < .49999 for e in events)):
            raise ValueError("Incomplete or missing departure window")
        yield path, init, events


def verify_departure(card, init, events):
    start = card["request"]["data"]["runway_start"]
    field = card["field"]
    if field != start["airport_id"] or f" apt:{field} rwy:{start['runway']} " not in init:
        raise ValueError("Takeoff start mismatch")
    count = frame_edges("takeoff", card["trace"])
    # Each window starts at one departure. If contact is still in progress
    # at the end of that window, the next window contains its release.
    recorded = sum(1 + sum(r["last"] < len(e["frames"])-1 for r in e["returns"]) for e in events)
    if not events or count != card["frame_review"]["departures"] or count != recorded:
        raise ValueError("Mismatch with full-run recorder")
    return count-1


def session(folder, values):
    rows = []
    reposition = 0
    for path, init, events in assignments(folder):
        if path.stem == "landing":
            reposition += len(events)
            continue
        card = json.loads(path.read_bytes())
        e = events[0]
        returns = verify_departure(card, init, events)
        results = {law: {seed: replay(e, values, law != "G", h, rate_history=law in ("Z", "U"),
                                     applied=law == "U")
                         for seed, h in (("cold", 0.), ("knee", KNEE))} for law in ("G", "Y", "Z", "U")}
        rows.append(dict(run=path.parent.name, aircraft=card["acf"], field=card["field"],
                         screen=bool(card.get("screen")), observed_returns=returns,
                         status=card["status"], events=e["returns"], replay_window=1,
                         windows=[dict(returns=a["returns"], frames=len(a["frames"])) for a in events],
                         **results))
    return dict(session=folder.name, reposition=reposition, runs=rows)


def review(roots, aircraft):
    payload = aircraft.read_bytes()
    values = curve(payload.decode("latin1"))
    if values[-1] != 771. or not math.isclose(values[2]/values[0], 3131.84, abs_tol=.1):
        raise ValueError("Expected the K spring and rebound coefficient")
    if len(set(root.resolve() for root in roots)) != len(roots):
        raise ValueError("Duplicate session")
    results = [session(folder, values) for folder in roots]
    if not any(s["runs"] for s in results):
        raise ValueError("No takeoff flights")
    return dict(diagnostic_only=True, motion_fixed=True, parameters=values,
                curve_sha256=hashlib.sha256(payload).hexdigest(), sessions=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    parser.add_argument("--acf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = review(args.sessions, args.acf)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False, indent=2)
    for s in result["sessions"]:
        print(s["session"], len(s["runs"]), "flights,",
              sum(r["observed_returns"] for r in s["runs"]), "observed returns")
