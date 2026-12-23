"""Check the plugin recorder alongside network samples on 1.35+."""
import math

from runway_limits import LIMITS, outside


def frame_edges(kind, rows):
    """Use the delta over this run, even if other runs preceded it."""
    key = "wheels_off" if kind == "takeoff" else "mains_off"
    values = [r[key] for r in rows]
    if (any(not math.isfinite(v) or v < 0. or v != int(v) for v in values)
            or any(b < a for a, b in zip(values, values[1:]))
            or any(r["brake_phase"] not in (0, 1, 2, 3, 4) for r in rows)):
        raise ValueError("Invalid wheel recorder")
    return int(values[-1] - values[0])


def departure_windows(rows):
    """Bound each liftoff using counter changes, including missed airborne samples.

    A jump of two counts locates both transitions in one interval. It does
    not locate either transition more precisely within that interval.
    """
    if not frame_edges("takeoff", rows):
        return []
    initial = rows[0]["wheels_off"]
    windows = []
    for index, (a, b) in enumerate(zip(rows, rows[1:]), 1):
        if a["wheels_off"] == b["wheels_off"]:
            continue
        if (any(not math.isfinite(r[k]) for r in (a, b) for k in ("ft", "time", "kias"))
                or a["ft"] >= b["ft"] or a["time"] >= b["time"]):
            raise ValueError("Invalid flight-loop departure bracket")
        windows.append(dict(sample=index, first=int(a["wheels_off"] - initial) + 1,
                            last=int(b["wheels_off"] - initial), ft=[a["ft"], b["ft"]],
                            kias=[a["kias"], b["kias"]], seconds=b["time"] - a["time"]))
    return windows


def _record(card, kind):
    edges = frame_edges(kind, card["trace"])
    failures = []
    result = dict(departures=edges, failures=failures)
    # Phase::Invalid is a real rejection from the onboard recorder. Retain
    # the counters and flag the run even if the recorder subsequently rearms.
    if any(r["brake_phase"] == 4 for r in card["trace"]):
        failures.append("invalid frame roll")
    if kind == "takeoff":
        if edges > 1 and "gear_contact_s" in card["trace"][-1]:
            last = card["trace"][-1]
            result.update(last_return_s=last["gear_contact_s"], last_return_peak_n=last["gear_contact_peak_n"])
        if edges != 1:
            failures.append("frame wheel recontact" if edges > 1 else "missing frame departure")
        return result
    if kind != "landing":
        raise ValueError("Invalid card type")
    if edges != 0:
        failures.append("frame bounce")
    rec = card["recorder"]
    roll = rec["brake_roll_ft"]
    if rec["brake_phase"] != 3 or not math.isfinite(roll) or roll <= 0.:
        failures.append("incomplete frame recorder")
    return result


def landing_contact(card):
    """Keep the onboard contact and complete-stop tests on non-distance trials."""
    if not card.get("envelope"):
        raise ValueError("Ordinary landings require the distance gate")
    return _record(card, "landing")


def check(card, kind, roll_limit=None):
    result = _record(card, kind)
    if kind == "takeoff":
        return result
    if roll_limit is None or card.get("envelope"):
        raise ValueError("Missing landing roll limit or invalid card type")
    if "incomplete frame recorder" not in result["failures"]:
        roll = card["recorder"]["brake_roll_ft"]
        target = card["comparison"]["expected"]["roll_ft"]
        result["roll_error_pct"] = 100.*(roll/target-1.)
        error = result["roll_error_pct"]
        if (outside(error, roll_limit) if roll_limit == LIMITS["roll_ft"] else abs(error) > roll_limit):
            result["failures"].append("frame roll_ft")
    return result
