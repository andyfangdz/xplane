"""Match departure speed histories before comparing pitch at each sampling phase."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import reference_rotation as rotation


FIELDS = ("pitch_0_deg", "pitch_2_deg", "pitch_5_deg", "drop_deg", "rpm")


def templates(card):
    record = rotation.rotation_review.examine(card)
    if (record["pilot_variant"] or record["field"] != "KCDW" or record["oat"] != 22
            or record["status"] != "within_tolerance_pending_log_review"
            or record["frame_review"]["failures"] or record["rejections"]
            or any(r["wind_mps"] > .5 for r in card["trace"])):
        raise ValueError("Expected a clean, calm standard Caldwell departure at 22 C")
    speed = {3150: 71, 2600: 63}[record["weight_lb"]]
    points = []
    for i in range(25):
        rows = rotation.runway.grid(card["trace"], i/25)
        for j, row in enumerate(rows):
            row["new_run"] = j == 0
        point, = (p for name, p in rotation.for_speed(rows, Counter(), speed) if name == "low_22")
        points.append(point)
    return speed, points


def match(target, group, rpm=False):
    """Keep only simultaneous hits. Give each contributing file one median."""
    retained = [p for p in group if abs(p["to_cue_s"]-target["to_cue_s"]) <= 1
                and abs(p["gain_5_kt"]-target["gain_5_kt"]) <= 1
                and (not rpm or abs(p["rpm"]-target["rpm"]) <= 50)]
    if not retained:
        return
    return {k: target[k]-median(p[k] for p in retained) for k in FIELDS}


def summarize(points, files, rpm):
    estimates = []
    for target in points:
        gaps = [r for group in files if (r := match(target, group, rpm)) is not None]
        if not all(math.isfinite(x) for g in gaps for x in g.values()):
            raise ValueError("Nonfinite paired outcome")
        estimates.append(dict(files=len(gaps), medians={
            k: median(p[k] for p in gaps) for k in FIELDS} if gaps else {}))
    return estimates


def analyze(roots, cards):
    targets = {}
    for path in cards:
        data = path.read_bytes()
        card = json.loads(data)
        speed, points = templates(card)
        if speed in targets:
            raise ValueError("One flight per loading")
        targets[speed] = dict(points=points, weight_lb=card["weight_lb"], aircraft=card["acf"],
                              sha256=hashlib.sha256(data).hexdigest())
    if targets.keys() != {63, 71} or len({v["aircraft"] for v in targets.values()}) != 1:
        raise ValueError("Require both weights on the same aircraft")
    for target in targets.values():
        target["aircraft"] = Path(target["aircraft"]).parent.name
    counts = Counter()
    statistics = defaultdict(Counter)
    tally = defaultdict(Counter)
    groups = defaultdict(lambda: defaultdict(list))
    for number, rows in rotation.gifd.recordings(roots, counts, statistics, tally):
        collected = defaultdict(list)
        for label, point in rotation.windows(rows, statistics[number]):
            if label in ("ias63_low_22", "ias71_low_22"):
                collected[int(label[3:5])].append(point)
        for speed, records in collected.items():
            groups[number][speed].append(records)
    if not statistics:
        raise ValueError("No files")
    result = {}
    for key in statistics:
        result[key] = {}
        for speed, target in targets.items():
            files = groups[key][speed]
            result[key][speed] = dict(files=len(files), events=sum(map(len, files)),
                                      speed_only=summarize(target["points"], files, False),
                                      with_rpm=summarize(target["points"], files, True))
    return dict(templates=targets, devices=result, counts=dict(counts), records_by_folder_and_device=dict(tally),
                statistics=dict(statistics), diagnostic_only=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folders", nargs="+", type=Path, required=True)
    parser.add_argument("--takeoffs", nargs=2, type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.folders, args.takeoffs)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False, indent=2)
