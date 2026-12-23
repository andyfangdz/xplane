"""Screen trials, queue normal-speed runway checks and review development flights."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import time
import uuid

import runway_gate
import takeoff
from release import VERSION


def variant(xp, trial):
    if not re.fullmatch(r"[a-z][0-9]{3}[a-z]", trial) or int(trial[1:4]) != VERSION:
        raise ValueError(f"Expected a trial identifier for version {VERSION}")
    folder = Path("Aircraft/SR20 G6 Field Trials") / trial
    directory = xp / folder
    manifest = directory / "field-build.json"
    targets = ["SR20_G6.acf", "plugins/SR20Field/64/win.xpl"]
    for path in (manifest, *(directory / name for name in targets)):
        if path.resolve(strict=True) != path.absolute() or not path.is_file():
            raise ValueError(f"Linked or missing trial file {path}")
    build = json.loads(manifest.read_bytes())
    if build["baseline"]:
        raise ValueError("Expected a plugin-equipped trial")
    hashes = {}
    for name in targets:
        actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        if build["files"][name] != actual:
            raise ValueError(f"Build mismatch for {trial}/{name}")
        hashes[name] = actual
    return (folder / targets[0]).as_posix(), hashes


def verification_cases(fields, pilot, brake_profile="standard", light_rotation="standard"):
    """Schedule runway_gate's primary matrix or independent fields at normal speed."""
    if brake_profile == "gradual" and (pilot != "later" or "KCDW" not in fields):
        raise ValueError("Gradual braking requires the later pilot and a Caldwell series")
    if light_rotation == "whole" and pilot != "later":
        raise ValueError("Whole-knot rotation requires the later pilot")
    for field in fields:
        days = (None, 30, 5, 22) if field == "KCDW" and pilot != "original" else (None, 30)
        for oat in days:
            day = str(oat or "isa")
            weather = [] if oat is None else ["--oat", day]
            for weight in ("2600", "3150"):
                yield f"{field}-{weight}-{day}", [
                    "takeoff.py", "--field", field, "--weight", weight, "--light-rotation", light_rotation, *weather]
            if field == "KCDW":
                for flaps in ("100", "50"):
                    yield f"{field}-land-{flaps}-{day}", [
                        "landing.py", "--maximum", "--flaps", flaps, "--brake-profile", brake_profile, *weather]


def enqueue(args):
    queue = args.queue
    if (queue / "stop").exists() or not 1 <= args.port <= 65535 or args.first < 1:
        raise ValueError("Stopped queue or invalid port or sequence number")
    jobs = []
    start = time.monotonic()
    if args.mode == "verify":
        flights = verification_cases(args.fields, args.pilot, args.brake_profile, args.light_rotation)
        cases = ((args.trial, label, cmd) for label, cmd in flights)
    else:
        if args.light_rotation == "whole" and args.pilot != "later":
            raise ValueError("Whole-knot rotation requires the later pilot")
        screen = ["takeoff.py", "--field", args.field, "--weight", str(args.weight),
                  "--screen", str(args.rate), "--light-rotation", args.light_rotation]
        if args.oat is not None:
            screen.extend(["--oat", str(args.oat)])
        cases = ((name, args.field, screen) for name in args.trials)
    builds = {}
    for n, (name, label, flight) in enumerate(cases, args.first):
        if name not in builds:
            builds[name] = variant(args.xp, name)
        acf, hashes = builds[name]
        stem = f"{n:04d}-{name}-{label}"
        if any(queue.glob(f"{n:04d}-*")):
            raise ValueError(f"Sequence number {n} already used")
        cmd = [*flight, "--port", str(args.port), "--version", str(VERSION), "--acf", acf,
               "--out", "{run}/"+stem, "--pilot", args.pilot]
        if args.interpolate_cue and cmd[0] == "takeoff.py":
            cmd.append("--interpolate-cue")
        jobs.append((stem, cmd, hashes))
    queue.mkdir(parents=True, exist_ok=True)
    for stem, cmd, hashes in jobs:
        # Publish only complete commands. The queue may already be polling.
        with (queue / (stem+".hashes")).open("x", encoding="utf8") as f:
            json.dump(hashes, f)
        tmp = queue / (uuid.uuid4().hex+".tmp")
        tmp.write_text(json.dumps(cmd), encoding="utf8")
        os.rename(tmp, queue / (stem+".json"))
    return dict(queued=[s for s, _, _ in jobs], prepare_s=time.monotonic()-start)


def rotation_rate(card):
    """Integrate the final segment. Instantaneous speed varies with frame pacing."""
    rows = [r for r in card["trace"] if r["kias"] >= 50.]
    if len(rows) < 2 or "wall_s" not in rows[0]:
        return None
    a, b = rows[0], rows[-1]
    wall = b["wall_s"] - a["wall_s"]
    if wall <= 0 or b["time"] <= a["time"]:
        raise ValueError("Invalid clock interval")
    return (b["time"] - a["time"]) / wall


def report(run, timing, queue=None):
    times = {}
    if timing:
        for line in timing.read_text(encoding="utf-8-sig").splitlines():
            match = re.search(r" (\S+)\.json exit (\d+) wall=([\d.]+)s", line)
            if match:
                times[match[1]] = float(match[3])
    results, in_progress = [], []
    for path in sorted(run.glob("*/takeoff.json")):
        name = path.parent.name
        if queue and (queue/(name+".running")).is_file():
            # Drivers reserve their output file before starting the flight.
            # Never infer an active flight from a corrupt or empty file alone.
            in_progress.append(name)
            continue
        card = json.loads(path.read_bytes())
        if not card.get("screen"):
            continue
        if card.get("error") or card.get("restore_errors"):
            raise ValueError(f"{name}: runner or restoration error")
        item = runway_gate.evaluate([(name, "takeoff", card)], screen_only=True)["runs"][0]
        results.append(dict(run=name, aircraft=card["acf"], field=item["field"], weight=card["weight_lb"],
                            pilot=card["pilot_profile"], pilot_variant=card.get("pilot_variant", False),
                            settings=card["pilot"],
                            runner_s=times[name] if timing else None, wall_s=card["wall_s"],
                            handoff_kias=card["screen"]["handoff_kias"], errors=item["errors"],
                            rotation_rate=rotation_rate(card),
                            departures=item["contact"]["flight_loop_departures"], failures=item["failures"]))
    if not results:
        raise ValueError("No completed takeoff screens")
    return dict(release_eligible=False, screens=results, in_progress=in_progress,
                failed=sum(bool(r["failures"]) for r in results),
                median_runner_s=statistics.median(r["runner_s"] for r in results) if timing else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--xp", type=Path, required=True)
    common.add_argument("--queue", type=Path, required=True)
    common.add_argument("--port", type=int, required=True)
    common.add_argument("--first", type=int, required=True)
    common.add_argument("--pilot", choices=takeoff.PILOTS, required=True)
    common.add_argument("--light-rotation", choices=("standard", "whole"), default="standard")
    common.add_argument("--interpolate-cue", action="store_true",
                        help="Use the measured speed crossing as the rotation time origin")
    q = sub.add_parser("queue", parents=[common], help="Accelerated takeoff screens")
    q.add_argument("--field", choices=sorted(takeoff.RUNWAYS), required=True)
    q.add_argument("--weight", type=int, choices=sorted(takeoff.LOADINGS), required=True)
    q.add_argument("--oat", type=float)
    q.add_argument("--rate", type=int, choices=(2, 4), default=4)
    q.add_argument("trials", nargs="+")
    v = sub.add_parser("verify", parents=[common], help="Normal-speed runway series for a single build")
    v.add_argument("--brake-profile", choices=("standard", "gradual"), default="standard")
    v.add_argument("trial")
    v.add_argument("fields", nargs="+", choices=sorted(takeoff.RUNWAYS))
    r = sub.add_parser("report")
    r.add_argument("run", type=Path)
    r.add_argument("--timing", type=Path)
    r.add_argument("--queue", type=Path, help="Report any takeoff still marked .running as in progress")
    args = parser.parse_args()
    result = report(args.run, args.timing, args.queue) if args.mode == "report" else enqueue(args)
    print(json.dumps(result, allow_nan=False, indent=2))
    raise SystemExit(2 if result.get("failed") else 0)
