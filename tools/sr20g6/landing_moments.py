"""Check the optional moment_probe.cpp stream on isolated landing trials.

Read frame-level moments in X-Plane's aircraft axes. Positive M is nose up.
Neither these data nor their integrals alter the independent landing score.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath

import runway_repeat
import startup_review
import touchdown_frames


FIELDS = ("time pitch q qdot kias stick flap vy g normal axial gear aero prop mass plug total "
          "elev_l elev_r brake_l brake_r skid_l skid_r omega_l omega_r normal_l normal_r").split()
COMPONENTS = ("gear", "aero", "prop", "mass", "plug")
MARK = "[SR20 moment] "
HEADER = "[SR20 moment run] "


def records(lines):
    lines = iter(lines)
    for line in lines:
        if MARK in line:
            raise ValueError("Orphan moment frame")
        if HEADER not in line:
            continue
        version, count, main, invalid = map(int, line.partition(HEADER)[2].split())
        if version != 1 or invalid or not 1 < main < count <= 60000:
            raise ValueError("Invalid moment header")
        rows = []
        for index in range(count):
            _, tag, payload = next(lines, "").partition(MARK)
            values = payload.split()
            if not tag or len(values) != 3+len(FIELDS) or int(values[0]) != index:
                raise ValueError("Missing or out-of-order moment frame")
            cycle, gear = map(int, values[1:3])
            row = dict(zip(FIELDS, map(float, values[3:]), strict=True))
            if (not all(map(math.isfinite, row.values())) or cycle < 0 or gear not in range(8)
                    or not -1.001 <= row["stick"] <= 1.001
                    or any(not -25.05 <= row[k] <= 15.05 for k in ("elev_l", "elev_r"))
                    or any(not -.001 <= row[k] <= 1.001
                           for k in ("brake_l", "brake_r", "skid_l", "skid_r", "flap"))):
                raise ValueError("Invalid moment sample")
            row.update(wheels=gear, cycle=cycle, residual=row["total"]-sum(row[k] for k in COMPONENTS))
            rows.append(row)
        start = rows[main]["time"]
        # The offline host advances once per cycle. X-Plane may advance twice.
        step = rows[1]["cycle"]-rows[0]["cycle"]
        if (step not in (1, 2) or start-rows[0]["time"] < 2.9999
                or rows[-1]["time"]-start < 2.4999 or any(r["wheels"] for r in rows[:main])
                or not rows[main]["wheels"] & 3 or rows[main]["wheels"] & 4
                or any(b["cycle"]-a["cycle"] != step or not 0 < b["time"]-a["time"] <= .100001
                       for a, b in zip(rows, rows[1:]))):
            raise ValueError("Incomplete or misaligned moment window")
        yield main, rows


def align(main, rows, impact):
    """Match every independently captured frame to its printed precision."""
    start = rows[main]["time"]
    trace = impact["trace"]
    if (abs(start-impact["t"]) > .000001 or abs(rows[main-1]["vy"]-impact["vy"]) > .000006
            or len(trace) != impact["frames"] or not trace or main+len(trace) > len(rows)):
        raise ValueError("Wrong main contact or frame count")
    for f, s in zip(rows[main:main+len(trace)], trace, strict=True):
        if (abs(f["time"]-start-s["elapsed"]) > .000001 or f["wheels"] & 3 != s["mains"]
                or abs(f["vy"]-s["vy"]) > .000006 or abs(f["g"]-s["g"]) > .000006
                or abs(f["normal"]-s["gear_N"]) > .0051):
            raise ValueError("Independent frame mismatch")
    return len(trace)


def window(rows, first, last):
    """Integrate after-step samples over the intervals ending in first..last.

    Report the trapezoid result alongside the right sum so the result's
    dependence on the impact frame is visible. These are sampled moments,
    not internal substep integrals. Keep any unaccounted component explicit.
    """
    if not 1 <= first <= last < len(rows):
        raise ValueError("Unbracketed moment interval")
    before, end = rows[first-1], rows[last]
    data = rows[first:last+1]
    dt = [b["time"]-a["time"] for a, b in zip(rows[first-1:last], data, strict=True)]
    duration = end["time"]-before["time"]

    def right(k):
        return math.fsum(x[k]*d for d, x in zip(dt, data, strict=True))

    def trap(k):
        return math.fsum(d*(a[k]+b[k])*.5 for d, a, b in zip(dt, rows[first-1:last], data, strict=True))

    keys = (*COMPONENTS, "total", "residual")
    means = ("stick", "elev_l", "elev_r", "normal", "axial", "flap", "brake_l", "brake_r")
    return dict(seconds=duration, frames=len(data), pitch_delta_deg=end["pitch"]-before["pitch"],
                q_delta_dps=end["q"]-before["q"], qdot_integral_dps=right("qdot"),
                impulse_nms={k: right(k) for k in keys}, trapezoid_nms={k: trap(k) for k in keys},
                mean={k: right(k)/duration for k in means})


def analyze(main, rows, impact):
    n = align(main, rows, impact)
    start = rows[main]["time"]

    def elapsed(i):
        return rows[i]["time"]-start

    def first(test):
        return next((i for i in range(main, len(rows)) if test(rows[i])), None)

    nose = first(lambda s: s["wheels"] & 4)
    brake = first(lambda s: max(s["brake_l"], s["brake_r"]) > .01)
    aft = first(lambda s: max(s["elev_l"], s["elev_r"]) <= -24.95)
    quarter = max(i for i in range(main, len(rows)) if elapsed(i) <= .25)
    pre = next(i for i in range(main) if elapsed(i) >= -.5)
    if nose is None or nose <= quarter or nose+1 >= len(rows):
        raise ValueError("No distinct main and nose windows")
    post = max(i for i in range(nose, len(rows)) if elapsed(i)-elapsed(nose) <= .25)
    peak = max(range(main), key=lambda i: rows[i]["pitch"])
    fastest = min(range(main, nose+1), key=lambda i: rows[i]["q"])
    skid = {}
    for side in ("l", "r"):
        ids = [i for i in range(main, len(rows)) if rows[i]["skid_"+side] > .18]
        skid[side] = dict(count=len(ids), first_s=elapsed(ids[0]) if ids else None,
                          last_s=elapsed(ids[-1]) if ids else None,
                          peak=max(s["skid_"+side] for s in rows[main:]),
                          with_brake=sum(rows[i]["brake_"+side] > .01 for i in ids),
                          after_quarter=sum(elapsed(i) >= .25 for i in ids))
    events = dict(peak=peak, before=main-1, main=main, quarter=quarter, min_q=fastest,
                  last_before_nose=nose-1, nose=nose, brake=brake, full_elevator=aft)
    return dict(frames=len(rows), corroborated_frames=n,
                max_gap_s=max(b["time"]-a["time"] for a, b in zip(rows, rows[1:])),
                events={k: dict(rows[i], seconds=elapsed(i)) if i is not None else None
                        for k, i in events.items()}, skid=skid,
                mains_airborne=sum(not f["wheels"] & 3 for f in rows[main:]),
                windows=dict(before=window(rows, pre, main-1), initial=window(rows, main, quarter),
                             later=window(rows, quarter+1, nose-1), mains=window(rows, main, nose-1),
                             nose=window(rows, nose, post)))


def review(root):
    startup = startup_review.session(root, require_samples=True)
    meta = json.loads((root/"session.json").read_bytes())
    runway_repeat.validate_session(meta, startup)
    path = PureWindowsPath(meta["aircraft"]).parent/"plugins/MomentProbe/64/win.xpl"
    hashes = [item["sha256"].lower() for item in meta["source_hashes"] if PureWindowsPath(item["path"]) == path]
    if len(hashes) != 1 or len(bytes.fromhex(hashes[0])) != 32 or startup["status"] == "conflict":
        raise ValueError("Unverified observer or controls")
    log = (root/"Log.txt").read_bytes()
    cases = {}
    impacts = touchdown_frames.records(root, True)
    runs = records(log.decode("utf8", errors="replace").splitlines())
    for (name, impact), (main, rows) in zip(impacts.items(), runs, strict=True):
        raw = (root/name/"landing.json").read_bytes()
        card = json.loads(raw)
        if (card.get("error") or card["restore_errors"] or not (card.get("pilot_variant") or card.get("envelope"))
                or PureWindowsPath(card["acf"]).parent.name != startup["trial"]):
            raise ValueError("Expected a completed diagnostic landing")
        touchdown_frames.compare(card["trace"], impact)
        cases[name] = dict(analyze(main, rows, impact), card_sha256=hashlib.sha256(raw).hexdigest())
    if not cases:
        raise ValueError("No moment data")
    return dict(trial=startup["trial"], observer_sha256=hashes[0], log_sha256=hashlib.sha256(log).hexdigest(),
                plugin_sha256=startup["plugin"], cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(review(parser.parse_args().root), indent=2, allow_nan=False))
