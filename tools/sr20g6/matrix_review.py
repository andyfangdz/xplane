"""Replay matched POH trials offline, including missed targets and rejected attempts.

This stricter companion to matrix.py report requires the flight script used
to collect the evidence. It never opens a simulator connection.
"""
import argparse
import contextlib
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace

import matrix
import trial


PILOT = sha256(Path(trial.__file__).read_bytes()).hexdigest()
PASS = "within_tolerance_pending_log_review"


def replay(name, log):
    """Recreate the target and every scored quantity from the recorded samples."""
    a = SimpleNamespace(**log["args"])
    card = matrix.BY_NAME[name]
    expected = dict(zip(card["argv"][::2], card["argv"][1::2], strict=True))
    if (any(getattr(a, k[2:]) != v for k, v in expected.items())
            or a.climbing is not (a.case == "climb") or (not a.climbing and a.flaps)
            or a.set or a.baseline or a.wb_route or a.bug_offset or a.throttle is not None
            or a.mixture is not None or log.get("settings") or log.get("settings_before")
            or log["script_sha256"] != PILOT):
        raise ValueError("Wrong pilot, settings or card")
    target = trial.targets(a)
    if log["target"] != target or log["request"] != trial.request(a, target):
        raise ValueError("Target or flight setup changed")
    if (log["status"] not in (PASS, "out_of_tolerance") or log.get("error")
            or log.get("pause_error") or a.acf != log["acf"]):
        raise ValueError(log.get("pause_error") or log.get("error") or "Incomplete flight")
    samples = log["samples"]
    if len(samples) != 15 or any(s.keys() != samples[0].keys() for s in samples):
        raise ValueError("Missing samples or channels")
    for s in samples:
        if not all(math.isfinite(v) for v in s.values()) or s["mixture_override"]:
            raise ValueError("Invalid sample or mixture override")
        trial.safety(s, a)
    rebuilt = dict(target=target, samples=samples)
    with contextlib.redirect_stdout(io.StringIO()):
        trial.score(a, rebuilt)
    if rebuilt["measurement_rejections"] or any(
            rebuilt[k] != log[k] for k in ("stats", "comparison", "measurement_rejections", "status")):
        raise ValueError("Reported result differs from replay")
    c = rebuilt["comparison"]
    return dict(name=name, result="pass" if rebuilt["status"] == PASS else "miss",
                metric=c["metric"], delta=c["delta"], limit=c["limit"],
                power_delta_pp=c.get("power_delta_pp"), samples=len(samples),
                boundaries=c["expected"].get("boundary_checks", []))


def review(attempts, cards):
    """Account for every attempt. A repeat cannot erase an earlier result."""
    expected = {card["name"] for card in cards}
    identity = None
    rows, seen, names = [], set(), set()
    for source, name, log in attempts:
        if name not in expected:
            raise ValueError("Unexpected card " + name)
        here = log["args"]["acf"], log["args"]["version"], log["script_sha256"]
        if identity is not None and here != identity:
            raise ValueError("Mixed aircraft, versions or scripts")
        identity = here
        try:
            row = replay(name, log)
        except (ArithmeticError, AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            row = dict(name=name, result="rejected", reason=str(exc))
        else:
            digest = sha256(json.dumps(log["samples"], sort_keys=True).encode()).digest()
            if digest in seen:
                raise ValueError("Duplicate sample record")
            seen.add(digest)
            names.add(name)
        rows.append(dict(source=source, **row))
    return dict(identity=identity, attempts=rows, missing=sorted(expected-names),
                points=len(names), samples=sum(r.get("samples", 0) for r in rows),
                passed=names == expected and all(r["result"] == "pass" for r in rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+", type=Path, help="One or more matrix output folders")
    p.add_argument("--group", choices=("original", "coverage", "both"), default="both")
    a = p.parse_args()
    cards = {"original": matrix.CARDS, "coverage": matrix.COVERAGE,
             "both": matrix.CARDS + matrix.COVERAGE}[a.group]
    def attempts():
        for folder in a.folders:
            files = sorted(folder.glob("*/trial.json"))
            if not files:
                raise ValueError(f"No recordings in {folder}")
            for f in files:
                yield str(f.parent), f.parent.name.split("__")[0], json.loads(f.read_bytes())
    try:
        result = review(attempts(), cards)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (KeyError, OSError, TypeError, ValueError) as e:
        p.error(str(e))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
