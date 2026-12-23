"""Associate each observed tire flag with the brake on that wheel.

Diagnostic supplement for a reviewed landing envelope. Never change a
skid rejection, infer contact from a speed crossing or adjust the pilot.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import landing_envelope as envelope
import runway_repeat
import startup_review
import touchdown_frames


def wheel(trace, index, first, contact):
    if index not in (1, 2):
        raise ValueError("Only the main wheels have independent pedal evidence")
    toe = "left" if index == 1 else "right"
    other = "right" if index == 1 else "left"

    def read(row):
        speed = row["groundspeed"]
        radius, omega = row["radius"][index], row["omega"][index]
        brake, opposite = row["tire_brake"][index], row["tire_brake"][3-index]
        skid = row["skid"][index]
        if (not all(map(math.isfinite, (speed, radius, omega, brake, opposite, row[other], row[toe],
                                       skid, row["time"], contact))) or radius <= 0 or speed < 0
                or any(not -.001 <= b <= 1.001 for b in (skid, brake, opposite, row[other], row[toe]))
                or row["gear"][index] not in (0, 1)):
            raise ValueError("Invalid wheel observation")
        return dict(elapsed_s=row["time"]-contact, loaded=bool(row["gear"][index]), skid=skid,
                    toe=row[toe], other_toe=row[other], brake=brake, other_brake=opposite,
                    speed_mps=speed, tread_mps=abs(omega)*radius,
                    speed_ratio=abs(omega)*radius/speed if speed > 1 else None)

    if not 0 < first < len(trace):
        raise ValueError("Missing contact bracket")
    samples = [read(row) for row in trace[first:]]
    flags = []
    for i, s in enumerate(samples):
        if s["skid"] <= .18:
            continue
        if i == 0 or samples[i-1]["skid"] <= .18:
            flags.append(dict(start=s, observations=[], next_clear=None))
        event = flags[-1]
        event["observations"].append(s)
        if i+1 < len(samples) and samples[i+1]["skid"] <= .18:
            event["next_clear"] = samples[i+1]
    return flags


def evidence(trace, impact):
    touchdown_frames.compare(trace, impact)
    i = next(i for i, r in enumerate(trace) if any(r["gear"][1:3]))
    events = {k: wheel(trace, j, i, impact["t"]) for j, k in enumerate(("left", "right"), 1)}
    flags = [s for group in events.values() for event in group for s in event["observations"]]
    return dict(events=events, samples=len(flags), loaded=sum(s["loaded"] for s in flags),
                after_quarter=sum(s["elapsed_s"] >= .25 for s in flags),
                same_brake=sum(s["brake"] > .01 for s in flags),
                other_brake=sum(s["other_brake"] > .01 for s in flags),
                same_pedal=sum(s["toe"] > .01 for s in flags),
                other_pedal=sum(s["other_toe"] > .01 for s in flags))


def review(root):
    start = startup_review.session(root, require_samples=True)
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    if start["status"] == "conflict":
        raise ValueError("Unresolved ownership")
    cases = {}
    seen = set()
    for name, impact in touchdown_frames.records(root, True).items():
        raw = (root/name/"landing.json").read_bytes()
        card = json.loads(raw)
        if card["acf"] != f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf":
            raise ValueError("Unexpected aircraft")
        previous = envelope.evaluate(name, card, impact)
        detail = evidence(card["trace"], impact)
        fingerprint = runway_repeat.digest(card["trace"])
        if (fingerprint in seen or detail["samples"] != len(previous["skid_history"]["events"])
                or bool(detail["samples"]) != ("Main tire skid" in previous["failures"])):
            raise ValueError("Duplicate flight or conflicting skid history")
        seen.add(fingerprint)
        cases[name] = dict(detail, failures=previous["failures"], input_sha256=hashlib.sha256(raw).hexdigest())
    if not cases:
        raise ValueError("Missing envelope flights")
    return dict(aircraft=start["trial"], log_sha256=start["log_sha256"], cases=cases)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("session", type=Path)
    report = review(p.parse_args().session)
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(2 if any(r["failures"] for r in report["cases"].values()) else 0)
