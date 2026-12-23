"""Review governor ownership on closed, single-load Field trial sessions.

Read only archived harness evidence. Report a suspension even if the
governor resumed and every subsequent performance check passed.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re


PREFIX = "[SR20 G6] "
RETRY = re.compile(r"Both overrides cleared at startup\. Reacquired and verified at rest "
                   r"\(t=(\d+\.\d+), dt=(\d+\.\d+)\)\.")
LOSS = re.compile(r"Override readback lost \(pitch=(-?\d+), throttle=(-?\d+), "
                  r"t=(\d+\.\d+), ground=(-?\d+), speed=(-?\d+\.\d+)\)\.")


def events(lines, version):
    """Read one plugin lifetime. A later success cannot erase a conflict."""
    loaded = f"Field Edition {version // 100}.{version % 100:02} loaded"
    messages = [s[len(PREFIX):] for s in lines if s.startswith(PREFIX)]
    if (not messages or messages[0] != loaded
            or sum(s.startswith("Field Edition ") for s in messages) != 1):
        raise ValueError("Expected one Field plugin load of the requested version")
    retries, losses, errors = [], [], []
    for s in messages[1:]:
        if m := RETRY.fullmatch(s):
            t, dt = map(float, m.groups())
            if not (0 < dt <= 1 and dt <= t and math.isfinite(t)):
                raise ValueError("Invalid startup clock")
            retries.append(dict(t=t, dt=dt))
        elif m := LOSS.fullmatch(s):
            pitch, throttle, t, ground, speed = m.groups()
            if not all(math.isfinite(float(v)) for v in (t, speed)):
                raise ValueError("Invalid readback loss")
            losses.append(dict(t=float(t), ground=int(ground), speed=float(speed),
                               pitch=int(pitch), throttle=int(throttle)))
        elif any(word in s.lower() for word in ("override", "governor")):
            errors.append(s)
    if len(retries) > 1:
        errors.append("More than one immediate retry in a single-load session")
    status = "conflict" if losses or errors else "verified" if retries else "no_reset_observed"
    return dict(status=status, retries=retries, losses=losses, messages=errors)


def dispatch(raw):
    """Recheck the optional parked interval. Keep every early interruption."""
    sample = json.loads(raw)
    rows = sample["samples"]
    if sample["ready"] is not True or not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("Missing initial dispatch evidence")
    since, previous = None, 0.
    conflicts = incomplete = 0
    for r in rows:
        if (not all(type(r[k]) in (int, float) and math.isfinite(r[k])
                    for k in ("time", "paused", "ground", "gs", "pitch", "throttle", "active", "coupled", "conflict"))
                or r["time"] < previous or r["ground"] != 1 or abs(r["gs"]) >= .25
                or any(r[k] not in (0, 1) for k in ("paused", "pitch", "throttle", "active", "coupled"))):
            raise ValueError("Invalid clock or parked state before dispatch")
        previous = r["time"]
        held = all(r[k] == 1 for k in ("pitch", "throttle", "active", "coupled"))
        conflicts += int(bool(r["conflict"]))
        incomplete += int(not held)
        if not held or r["conflict"] or r["paused"]:
            since = None
        elif since is None:
            since = previous
    if since is None or previous < 6.25 or previous-since < .25:
        raise ValueError("Unverified ownership at dispatch")
    return dict(samples=len(rows), first_s=rows[0]["time"], last_s=previous,
                healthy_s=previous-since, conflict_samples=conflicts, incomplete_samples=incomplete,
                max_speed_mps=max(abs(r["gs"]) for r in rows), sha256=hashlib.sha256(raw).hexdigest())


def session(root, *, require_samples=False):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    meta = read("session")
    quit_state = read("quit")
    restored = read("restoration")
    if (not all(quit_state.get(k) is True for k in ("clean", "exited"))
            or any(quit_state.get(k) is not False for k in ("forced_stop", "identity_mismatch"))
            or not all(restored.get(k) is True for k in ("restored", "source_hashes_match",
                                                         "helpers_removed", "exact_name_sets_verified"))
            or read("protected-state-verification").get("verified") is not True):
        raise ValueError("Unverified shutdown or restoration")
    acf = PureWindowsPath(meta["aircraft"])
    trial = acf.parent.name
    if (not re.fullmatch("[a-z][0-9]{3}[a-z]", trial) or acf.name != "SR20_G6.acf"
            or acf.parent.parent.name != "SR20 G6 Field Trials"):
        raise ValueError("Expected a separate aircraft trial")
    plugin = acf.parent / "plugins/SR20Field/64/win.xpl"

    def recorded(path):
        hashes = [h["sha256"].lower() for h in meta["source_hashes"] if PureWindowsPath(h["path"]) == path]
        if len(hashes) != 1 or not re.fullmatch("[a-f0-9]{64}", hashes[0]):
            raise ValueError("Missing or ambiguous trial identity")
        return hashes[0]

    log = (root / "Log.txt").read_bytes()
    lines = log.decode("utf8", "replace").splitlines()
    paths = [PureWindowsPath(s.removeprefix("Loaded: ").split(" (org.xplane.community.sr20g6.field)")[0])
             for s in lines if s.startswith("Loaded: ") and " (org.xplane.community.sr20g6.field)" in s]
    if paths != [plugin] or not any("X-Plane has shut down" in s for s in lines[-3:]):
        raise ValueError("Missing shutdown or unexpected loaded plugin")
    result = events(lines, int(trial[1:4]))
    path = root / "startup-sample.json"
    if require_samples or path.exists():
        result["dispatch"] = dispatch(path.read_bytes())
        if result["dispatch"]["conflict_samples"]:
            result["status"] = "conflict"
    return dict(name=root.name, trial=trial, acf=recorded(acf), plugin=recorded(plugin),
                log_sha256=hashlib.sha256(log).hexdigest(), **result)


def review(roots, *, require_samples=False):
    sessions = [session(r, require_samples=require_samples) for r in roots]
    if not sessions or len({s["log_sha256"] for s in sessions}) != len(sessions):
        raise ValueError("Expected distinct sessions")
    if len({(s["acf"], s["plugin"]) for s in sessions}) != 1:
        raise ValueError("Separate the results by aircraft and plugin build")
    conflicts = [s["name"] for s in sessions if s["status"] == "conflict"]
    clears = [s["retries"][0]["t"] for s in sessions if s["status"] == "verified"]
    return dict(sessions=sessions, conflicts=conflicts, verified=len(clears),
                dispatches=sum("dispatch" in s for s in sessions),
                no_reset_observed=len(sessions)-len(clears)-len(conflicts),
                latest_verified_s=max(clears, default=None))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sessions", type=Path, nargs="+", help="Closed harness result directories")
    p.add_argument("--require-samples", action="store_true",
                   help="Require the initial parked interval from standby --observe-startup in every session")
    args = p.parse_args()
    try:
        result = review(args.sessions, require_samples=args.require_samples)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if result["conflicts"] or not result["verified"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
