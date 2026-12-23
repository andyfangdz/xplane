"""Review interrupted opposite-order rate tests, retaining every partial run.

Resume only at whole-pair boundaries. Never splice a contact window, combine
logs, replace a failed flight, or call a split result an uninterrupted test.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import departure_returns
import rotation_rate as rate
import rotation_timing_match as match


def choose(groups):
    """Pick the longest available prefix at each restart, earliest in a tie.

    Use case numbers and order only. Keep the annotations for every trace.
    Each part starts with the first member of a reversed pair. A solitary
    last member of an incomplete pair can never enter the comparison.
    """
    schedule = list(rate.schedule(True))
    ranges = []
    for rows in groups:
        if not rows:
            raise ValueError("Empty partial run")
        lo = 2*(rows[0]["case"]-1)
        order = [(r["case"], r["profile"]) for r in rows]
        if lo < 0 or schedule[lo:lo+len(rows)] != order:
            raise ValueError("Gap or wrong order within a reverse run")
        ranges.append((lo, lo+len(rows)//2*2))
    begin = offset = 0
    picked = {}
    while offset < len(schedule):
        options = [(b, -i) for i, (a, b) in enumerate(ranges) if i >= begin and a == offset and b > a]
        if not options:
            raise ValueError("Missing whole reverse pair")
        end, neg = max(options)
        picked[-neg] = end-offset
        offset, begin = end, 1-neg
    return picked


def review(first, parts):
    roots = [first, *parts]
    starts = rate.runway_repeat.startup_review.review(roots, require_samples=True)["sessions"]
    original = rate.review(first)
    if original["reverse"] or any(s["losses"] or s["status"] == "conflict" for s in starts):
        raise ValueError("Wrong first order or startup")
    trace_hashes = set()
    tick, hz = 0, None
    by_session = []
    for index, (root, start) in enumerate(zip(roots, starts, strict=True)):
        meta = json.loads((root/"session.json").read_bytes())
        if (not json.loads((root/"quit.json").read_bytes())["clean"]
                or not json.loads((root/"restoration.json").read_bytes())["restored"]
                or meta["launch_qpc"] <= tick or hz is not None and hz != meta["launch_qpc_frequency"]):
            raise ValueError("Sessions not restored or out of order")
        tick, hz = meta["launch_qpc"], meta["launch_qpc_frequency"]
        acf = f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf"
        evidence = departure_returns.review(root)
        cases = evidence["cases"]
        rows = []
        if (acf not in rate.timing.TRIALS or start["log_sha256"] != evidence["log_sha256"]
                or list(cases) != sorted(p.parent.name for p in root.glob("????-*/*.json"))):
            raise ValueError("Unexpected aircraft or files")
        for name, contact in cases.items():
            path = root/name/"takeoff.json"
            card = json.loads(path.read_bytes())
            row = rate.examine(name, card, acf)
            if (row["trace_sha256"] in trace_hashes or row["trace_sha256"] != contact["trace_sha256"]
                    or rate.timing.file_hash(path) != contact["capture_sha256"]
                    or contact["counted"] and "frame wheel recontact" not in row["failed_checks"]):
                raise ValueError("Duplicate trace or inconsistent contact")
            trace_hashes.add(row["trace_sha256"])
            rows.append(dict(row, session=root.name, contact=contact, reverse=bool(index)))
        by_session.append(rows)
    picked = choose(by_session[1:])
    selected, additional = [], []
    for i, rows in enumerate(by_session):
        use = len(rows) if i == 0 else picked.get(i-1, 0)
        selected.extend(rows[:use])
        additional.extend(rows[use:])
    if ([(r["case"], r["profile"]) for r in selected] != list(rate.schedule())+list(rate.schedule(True))
            or len({r["aircraft"] for r in selected+additional}) != 1):
        raise ValueError("Incomplete or mixed rate comparison")
    return dict(release_eligible=False, sessions=starts, selected=selected, additional=additional,
                selected_counts=dict(Counter(r["session"] for r in selected)))


def templates(timing, roots):
    """Use exactly the selected flights in the recorder match, retaining flags."""
    result = match.templates(timing)
    review_data = review(roots[0], roots[1:])
    folders = {r.name: r for r in roots}
    if len(folders) != len(roots):
        raise ValueError("Repeated session")
    cases = result["cases"]
    for row in review_data["selected"]:
        case = row["case"]
        if case not in cases:
            continue
        path = folders[row["session"]]/row["name"]/"takeoff.json"
        card = json.loads(path.read_bytes())
        digest = rate.timing.file_hash(path)
        if (digest != row["contact"]["capture_sha256"] or row["aircraft"] != result["aircraft"]
                or any(not 0 <= r["wind_mps"] <= .3 for r in card["trace"])):
            raise ValueError("Different capture or excessive wind")
        cases[case][row["profile"]].append(dict(
            capture=digest, reverse=row["reverse"], points=match.samples(card["trace"], case),
            flags=row["failed_checks"], returns=row["contact"]["counted"]))
    labels = set(rate.timing.PROFILES) | set(rate.RATES)
    if (any(set(profiles) != labels for profiles in cases.values())
            or any([r["reverse"] for r in pair] != [False, True]
                   for profiles in cases.values() for pair in profiles.values())
            or len({r["capture"] for profiles in cases.values() for pair in profiles.values() for r in pair})
            != len(cases)*len(labels)*2):
        raise ValueError("Incomplete sample coverage")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("first", type=Path)
    parser.add_argument("parts", nargs="+", type=Path)
    args = parser.parse_args()
    data = review(args.first, args.parts)
    print(json.dumps(data, allow_nan=False, indent=2))
    raise SystemExit(2 if any(r["failed_checks"] for r in data["selected"]+data["additional"]) else 0)
