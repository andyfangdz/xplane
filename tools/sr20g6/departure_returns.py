"""Resolve wheel returns missed by the slower takeoff trace.

The plugin's cumulative wheels-off counter is authoritative. For returns
fully enclosed in a logged half-second window, the same recorder gives
the individual frames. Keep partial windows separate from full intervals.
This account cannot change the flight score or remove any return.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import departure_log
import rebound_replay
import runway_gate
import runway_limits
import runway_repeat
import startup_review
import touchdown_frames
import wheel_log


def closed_intervals(windows, count):
    """Number each return by the liftoff that ended it, starting at two."""
    observed = {}
    number = 0
    for event in windows:
        frames = event["frames"]
        # New trace means a new liftoff. Preceding support may have spanned
        # the gap between windows, or have begun after the earlier one ended.
        if not frames or frames[-1]["t"] < .49999:
            raise ValueError("Incomplete release trace")
        summary = departure_log.summarize(frames)
        if (event["lift"] != summary["lift"] or event["returns"] != summary["returns"]):
            raise ValueError("Changed release trace")
        number += 1
        for contact in event["returns"]:
            first, last = contact["first"], contact["last"]
            if last == len(frames)-1:
                # Count the ending departure at the next window start.
                continue
            number += 1
            rows = frames[first:last+1]
            sides = [side for j, side in enumerate(("nose", "left", "right")) if any(r["ground"][j] for r in rows)]
            force = max(r["gear_N"] for r in rows)
            if not sides or not math.isfinite(force) or force < 0:
                raise ValueError("Invalid closed contact")
            observed[number] = dict(frames=len(rows), wheels=sides, seconds=contact["duration_s"],
                                    peak_n=force, first_s=frames[first]["t"], last_s=frames[last]["t"])
    if number != count+1 or not windows or any(windows[-1]["frames"][-1]["ground"]):
        raise ValueError("Release count or last airborne state disagrees")
    return observed


def reconcile(windows, count, counters):
    complete = closed_intervals(windows, count)
    saved = {r["departure"]: r for r in counters["recorded_returns"]}
    if (len(saved) != len(counters["recorded_returns"]) or len(saved)+counters["unresolved_returns"] != count
            or any(k not in range(2, count+2) for k in saved)):
        raise ValueError("Inconsistent return numbers")
    result = []
    for number in range(2, count+2):
        frame, counter = complete.get(number), saved.get(number)
        if counter:
            if (not math.isfinite(counter["seconds"]) or counter["seconds"] <= 0
                    or counter["peak_n"] is not None and not 0 <= counter["peak_n"] < math.inf):
                raise ValueError("Invalid stored wheel return")
            if frame:
                # Frame times and loads are printed to six and three decimals.
                if (abs(frame["seconds"]-counter["seconds"]) > frame["frames"]*.00000051+.0000001
                        or counter["peak_n"] is not None and
                        abs(frame["peak_n"]-counter["peak_n"]) > .00051+1e-7*frame["peak_n"]):
                    raise ValueError("Frame and airborne return readings disagree")
        result.append(dict(departure=number, frame=frame, airborne=counter,
                           seconds=counter["seconds"] if counter else frame["seconds"] if frame else None,
                           peak_n=counter["peak_n"] if counter and counter["peak_n"] is not None
                           else frame["peak_n"] if frame else None))
    return result


def impact_span(event):
    """Bound the first recontact using the independent main-wheel clock.

    Only the interval up to the first clear sample belongs to that
    recontact. The rest of the one-second record can contain other
    touchdowns. The measured span is distinct from the plugin dt sum.
    """
    frames = event["trace"]
    if (not frames or not frames[0]["mains"] or frames[0]["elapsed"] != 0.
            or any(not 0. < b["elapsed"]-a["elapsed"] <= .1 for a, b in zip(frames, frames[1:]))):
        raise ValueError("Incomplete independent impact trace")
    end = next((i for i, f in enumerate(frames) if not f["mains"]), None)
    loaded = frames[:end]
    sides = [side for bit, side in ((1, "left"), (2, "right")) if any(r["mains"] & bit for r in loaded)]
    return dict(seconds=frames[end]["elapsed"] if end is not None else None, frames=len(loaded),
                wheels=sides, observed_peak_n=max(r["gear_N"] for r in loaded))


def flight(card, init, windows, impacts=()):
    count = rebound_replay.verify_departure(card, init, windows)
    trace = card["trace"]
    if ("frame wheel recontact" in card["frame_review"]["failures"]) != bool(count):
        raise ValueError("Lost or spurious return failure")
    counters = runway_gate.return_loads(trace, count+1)
    rows = reconcile(windows, count, counters)
    for event in impacts:
        prior = event["preceding_departures"]
        if not 1 <= prior <= count or "impact" in rows[prior-1]:
            raise ValueError("Unassigned independent contact")
        rows[prior-1]["impact"] = impact_span(event)
    departures = wheel_log.departure_windows(trace)
    final = departures[-1]
    target = card["target"]["roll_ft"]
    a, b = final["ft"]
    if (final["last"] != count+1 or not 0 < target < math.inf or not 0 < a < b
            or not math.isfinite(card["error_pct"]["roll_ft"])):
        raise ValueError("Invalid distance bracket")
    errors = [100*(x/target-1) for x in (a, b)]
    return dict(returns=rows, counted=count, initially_unresolved=counters["unresolved_returns"],
                still_unresolved=sum(r["seconds"] is None or r["peak_n"] is None for r in rows),
                first_roll_pct=card["error_pct"]["roll_ft"], final_counter_ft=[a, b], final_counter_pct=errors,
                final_counter_outside=errors[0]*errors[1] > 0 and all(
                    runway_limits.outside(x, runway_limits.LIMITS["roll_ft"]) for x in errors))


def review(root):
    start = startup_review.session(root, require_samples=True)
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    if start["status"] == "conflict":
        raise ValueError("Startup conflict")
    expected = f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf"
    cases, seen = {}, set()
    impacts = {}
    touchdown_frames.records(root, required=True, takeoff_impacts=impacts)
    for path, init, windows in rebound_replay.assignments(root):
        if path.stem != "takeoff":
            continue
        raw = path.read_bytes()
        card = json.loads(raw)
        if (card.get("error") or card["acf"] != expected or card["restore_errors"]
                or card["request"]["data"]["aircraft"]["path"] != expected):
            raise ValueError("Invalid takeoff capture")
        digest = runway_repeat.digest(card["trace"])
        if digest in seen:
            raise ValueError("Repeated departure trace")
        seen.add(digest)
        result = flight(card, init, windows, impacts.pop(path.parent.name, []))
        cases[path.parent.name] = dict(result, capture_sha256=hashlib.sha256(raw).hexdigest(),
                                       trace_sha256=digest, screen=bool(card.get("screen")))
    if not cases or impacts:
        raise ValueError("Missing departures or unassigned impact")
    return dict(session=root.name, log_sha256=start["log_sha256"], cases=cases, release_eligible=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    data = review(parser.parse_args().session)
    print(json.dumps(data, indent=2, allow_nan=False))
    raise SystemExit(2 if any(r["counted"] for r in data["cases"].values()) else 0)
