"""Diagnose pitch release after the first main wheel touches in the simulator.

Run only in the dedicated, observed trials. Each process uses the same
landing setup, flare and braking rules. A pilot variant may change the
timing of nosewheel contact, which starts braking and flap retraction.
All results are diagnostic. Preserve the original distance and load gates.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import time

import landing
import reference_slowdown as slow
import trial as t
import touchdown_frames as frames


OPTIONS = ("original", "ease", "hold", "full")
TRIALS = {f"Aircraft/SR20 G6 Field Trials/q138{k}/SR20_G6.acf" for k in "kv"}
Standard = landing.Pilot


def stick(profile, entry, seconds, normal):
    """Vary only the minimum aft input during the first seconds after contact."""
    if (profile not in OPTIONS or not all(math.isfinite(x) for x in (entry, seconds, normal))
            or seconds < 0 or not -1 <= normal <= 1 or not -1 <= entry <= 1):
        raise ValueError("Unexpected pilot input")
    if profile == "original":
        return normal
    # The original pilot ramps back to full aft over 1.5 s after
    # nosewheel contact. Continue to honor that request in each case.
    if profile == "ease":
        floor = entry - .4*seconds
    else:
        # Bound the hold even in a case without nosewheel contact.
        floor = (entry if profile == "hold" else 1.) - .5*max(0., seconds-4.)
    return max(normal, floor)


class PostContact(Standard):
    def __init__(self, *args, profile, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile
        self.entry = None

    def step(self, s, dt):
        command = super().step(s, dt)
        if self.contact is None:
            return command
        if self.entry is None:
            self.entry = s["pitch_in"]
        pitch = stick(self.profile, self.entry, s["time"]-self.contact, command[0])
        s["normal_pitch"] = command[0]
        return pitch, *command[1:]


@contextmanager
def use_pilot(profile):
    """Supply a pilot for one private landing.py run in this process."""
    if landing.Pilot is not Standard or profile not in OPTIONS:
        raise RuntimeError("Invalid or occupied pilot")
    try:
        landing.Pilot = lambda *args, **kw: PostContact(*args, profile=profile, **kw)
        yield
    finally:
        landing.Pilot = Standard


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def configure(args):
    if args.version != 138 or args.acf not in TRIALS or args.profile not in OPTIONS:
        raise ValueError("Requires a monitored K or V trial")
    args.baseline = False
    args.offset, args.runway_ft, args.oat, args.flaps = 0., 173.7, 22., 100
    return dict(request=landing.request(args), version=args.version, runway_ft=args.runway_ft,
                trace=[], flaps_pct=args.flaps, qnh_hpa=None, requested_oat_c=args.oat,
                pilot_profile="later", roundout_ft=landing.roundout_height("later", 100),
                brake_profile="gradual", pedal_rate=landing.pressure_rate(100, "gradual"),
                pilot_variant=True, post_contact=args.profile, distance_eligible=False,
                isa_dev_c=args.oat - (15-.00198*args.runway_ft), brake_limit=1., technique="maximum",
                script_sha256=digest(__file__), landing_sha256=digest(landing.__file__),
                telemetry=landing.telemetry(args.version), started=time.time(), status="setup_failed")


def run(args):
    log = configure(args)
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"landing.json").open("x", encoding="utf8") as stream:
        try:
            with use_pilot(args.profile), t.XPlaneApi(args.port, timeout=45, workers=24) as api:
                landing.run(api, args, log)
            log["frame_review"] = landing.check_recorder(log, "landing", landing.LIMITS["roll_ft"])
        except Exception as exc:
            log.update(error=repr(exc), status="rejected")
            raise
        finally:
            log["finished"] = time.time()
            json.dump(log, stream, allow_nan=False)
    failed = log["frame_review"]["failures"]
    print(log["status"], failed, flush=True)
    return 0 if log["status"] == "diagnostic_only" and not failed else 2


def verify_commands(log):
    """Replay every pilot decision on the observations that were actually available."""
    pilot = PostContact(1., False, 78., True, landing.roundout_height("later", 100),
                        landing.pressure_rate(100, "gradual"), False, profile=log["post_contact"])
    last, count = 0., 0
    for s in log["trace"]:
        dt = s["time"]-last
        if dt <= 0 and "command" not in s:
            continue
        if dt <= 0 or "command" not in s:
            raise ValueError("Unexpected pilot timestamp")
        observed = s["command"]
        want = pilot.step(s.copy(), min(dt, .15))
        if len(observed) != len(want) or not all(abs(a-b) < 1e-7 for a, b in zip(observed, want)):
            raise ValueError("Pilot replay mismatch")
        count += 1
        last = s["time"]
    if not count or not pilot.contact or not pilot.nose:
        raise ValueError("Missing touchdown")
    return count


def samples(trace):
    """Apply the same paired speed crossings as in the private recorder analysis."""
    profiles = []
    for offset in range(25):
        rows = slow.runway.grid(trace, offset/25)
        i = next((n for n in range(1, len(rows)) if rows[n-1]["kias"] >= 52 > rows[n]["kias"]), None)
        pair = slow.paired(rows, i) if i is not None else None
        if not pair:
            continue
        ref, segment = pair
        _, change = slow.observed(segment, ref["approach_deg"], ref["rollout_deg"])
        if change:
            profiles.append(change)
    return dict(offsets=len(profiles),
                medians={k: median(p[k] for p in profiles) for k in profiles[0]} if profiles else {})


def review(log, impact):
    if (log["acf"] not in TRIALS or log["version"] != 138 or log["post_contact"] not in OPTIONS
            or log["status"] not in ("diagnostic_only", "rejected") or log.get("error")
            or not log["pilot_variant"] or log["distance_eligible"] or log["restore_errors"]
            or log["started"] >= log["finished"] or log["set"] or log["perturbations"]
            or log["script_sha256"] != digest(__file__) or log["landing_sha256"] != digest(landing.__file__)
            or log["pump_before"] != log["pump_after"]
            or any(abs(log["after"][k]-v)>.01 for k, v in log["before"].items())):
        raise ValueError("Wrong trial or incomplete run")
    args = argparse.Namespace(version=138, acf=log["acf"], profile=log["post_contact"])
    config = configure(args)
    for key, value in config.items():
        if key not in ("status", "trace", "started") and log[key] != value:
            raise ValueError("Setup changed at "+key)
    count = verify_commands(log)
    replay = log.copy()
    landing.score(replay)
    frame = landing.check_recorder(log, "landing", landing.LIMITS["roll_ft"])
    if (any(replay[k] != log[k] for k in ("status", "comparison", "measurement_rejections"))
            or frame != log["frame_review"]):
        raise ValueError("Changed measurement gates")
    trace = log["trace"]
    obs = frames.compare(trace, impact)
    td = next(i for i, s in enumerate(trace) if any(s["gear"][1:]))
    main = trace[td]
    roll = trace[td:]
    nose = next(s for s in roll if s["gear"][0])
    initial = [s for s in roll if s["time"] <= nose["time"]]
    first_second = [s for s in roll if s["time"] < main["time"]+1.]
    pedal = next(s for s in roll if max(s["left"], s["right"]) > .05)
    if (max(s["time"]-p["time"] for p, s in zip(trace, trace[1:])) > .18
            or any(r["paused"] or r["servos"] or r["path_override"] or r["wind_mps"] > .5
                   or r.get("sim_rate", 1) != 1 or r.get("ground_rate", 1) != 1 for r in trace)):
        raise ValueError("Invalid cadence, weather or control")
    errors = log["measurement_rejections"] + frame["failures"]
    if not math.isfinite(obs["peak_g"]) or obs["peak_g"] > frames.LIMIT_G:
        errors.append("flight-loop load")
    if any(not r["mains"] for r in impact["trace"]):
        errors.append("both mains airborne")
    return dict(acf=log["acf"], profile=log["post_contact"], commands=count,
                main_kias=main["kias"], main_pitch=main["pitch"], stick=main["pitch_in"],
                first_demand=main["command"][0], min_pitch_rate=min(s["Q"] for s in initial),
                pitch_one_second=first_second[-1]["pitch"], nose_s=nose["time"]-main["time"],
                nose_kias=nose["kias"], pedal_s=pedal["time"]-main["time"],
                nose_contacts=sum(not a["gear"][0] and b["gear"][0] for a, b in zip(roll, roll[1:])),
                frame_g=obs["peak_g"], elapsed_peak=obs["offset"], main_sink_fpm=obs["sink_fpm"],
                roll_ft=log["recorder"]["brake_roll_ft"], roll_error_pct=frame.get("roll_error_pct"),
                failures=errors, sequence=samples(trace))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("profile", choices=OPTIONS)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", required=True, type=int)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", type=Path, required=True)
    return run(p.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
