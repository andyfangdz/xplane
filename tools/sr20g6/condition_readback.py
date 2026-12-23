"""Check a completed systems cycle against a fresh cold load and its saved state.

Queue immediately after engine_cycle.py on the same isolated trial.
No state file is supplied to the simulator by this observer.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import time

import engine_ground
from lifecycle import verify_aircraft
from release import VERSION
from start_card import require
import takeoff
import trial as t


RELOAD = "sim/operation/reload_aircraft"
KEYS = ("hours", "since_service_h", "oil_qt", "fouling", "wear")


def compare(previous, loaded, record):
    fields = record.split()
    require(len(fields) == 6 and fields[0] == "1", "Condition schema")
    hours, inspection, oil, deposits, wear = map(float, fields[1:])
    require(all(map(math.isfinite, (hours, inspection, oil, deposits, wear))) and
            0 <= inspection <= hours and 0 < oil <= 7. and 0 <= deposits <= 1. and 0 <= wear <= 1.,
            "Invalid condition")
    saved = dict(zip(KEYS, (hours, inspection, oil, deposits, wear)))
    for source in (previous, loaded):
        require(source["state_ok"] and not source["running"] and source["parked"]
                and all(abs(source[k]-saved[k]) <= 1.e-6 for k in KEYS), "Persisted condition differs")
    return dict(saved=saved, readback={k: loaded[k] for k in KEYS}, inspection=inspection)


def cold_observer(api, args, log):
    observer = engine_ground.Card(api, args, log)
    observer.refs.update(since_service_h=t.MOD+"since_service_h",
                         startup_pref="sim/operation/prefs/startup_running",
                         auto_start="sim/flightmodel2/misc/auto_start_in_progress",
                         pin="sr20g6/caps/pin_installed", cover="sr20g6/caps/cover_removed",
                         handle="sr20g6/caps/handle_ratio", deployed="sr20g6/caps/deployed")
    return observer


def cold_controls(s):
    return (s["pin"] == 1. and not any(s["battery"]+s["generators"])
            and not any(s[k] for k in ("running", "starter", "key", "auto_start", "tanks", "selector",
                                        "avionics", "pump", "strobe", "guard", "cover", "handle", "deployed"))
            and max(abs(s["throttle"]), abs(s["mixture"])) < .01)


def verify_cold(s):
    require(s["state_ok"] and s["parked"] and s["active"] and s["aircraft_match"]
            and s["gear"] == [1, 1, 1] and s["applied"] > .97 and 0. <= s["groundspeed"] < .1
            and cold_controls(s), "Unpowered cold aircraft, pin installed and switches off required")


def verify_load(observed):
    # The propeller can rock backwards while stopped. Require the
    # plugin's parked interlock at the final reading before proceeding.
    # Independently check the switches throughout initialization.
    rows = observed["trace"]
    verify_cold(observed["initial"])
    require(rows and rows[-1] == observed["initial"] and 0. <= rows[0]["time"] < 2.
            and rows[-1]["time"] >= 18. and all(0. < b["time"]-a["time"] < 2. for a,b in zip(rows,rows[1:]))
            and all(p["phase"] == "cold" and not p["paused"] and not p["replay"]
                    and p["speed"] == p["rate"] == 1 and cold_controls(p) for p in rows),
            "Missing cold-load observations or changing controls")


def reload_at_rest(api, args, log, saved, state):
    """An ordinary new flight can leave the aircraft plugin in memory.
    Request a full same-aircraft reload only after the cold readback.
    Confirm the unload and second initialization in the session log.
    """
    require(api.get_scalar(t.PAUSED) == 1 and RELOAD in api.commands
            and api.get_scalar(t.MOD+"parked") and api.get_scalar(t.MOD+"state_ok")
            and not api.get_scalar(t.REFS["running"]), "Not parked for the reload")
    verify_aircraft(api, args.acf)
    record = state.read_bytes()
    require(hashlib.sha256(record).hexdigest() == log["record_sha256"], "Condition file changed")
    api.command(RELOAD, .1)
    # The command is never repeated. Refresh all dataref IDs after reload.
    time.sleep(3.)
    t.pause(api, True, 30)
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    after = log["reload"] = {}
    observer = cold_observer(api, args, after)
    try:
        observer.preflight()
        verify_load(after)
        require(state.read_bytes() == record, "Condition changed while stopped")
        after.update(compare(saved, after["initial"], record.decode("ascii")))
    finally:
        t.pause(api, True, 10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--previous", help="Completed sibling cycle")
    mode.add_argument("--standalone", action="store_true",
                      help="Check only the parked reload after an engine test recorded condition")
    parser.add_argument("--reload", action="store_true", help="Also request a parked same-aircraft reload")
    args = parser.parse_args()
    engine_ground.configure(args)
    run = args.out.resolve().parent
    require(run.parent.name == "performance-tests" and run.parents[1].name == "Output",
            "Expected a session under the test harness")
    result = dict(status="incomplete", standalone=args.standalone,
                  reader_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if args.standalone:
        require(args.reload, "Use --reload with --standalone")
        previous_state = None
    else:
        require(re.fullmatch(r"[0-9]{4}-[A-Za-z0-9_-]+", args.previous), "Expected sibling cycle")
        previous = run / args.previous / "cycle.json"
        body = previous.read_bytes()
        log = json.loads(body)
        require(log["acf"] == args.acf and log["version"] == 139
                and log["status"] == "checks_passed_pending_log_review"
                and all(log["checks"].values())
                and all(log["checks"].get(k) for k in ("condition", "cleanup", "restart", "landing")),
                "Missing complete prior cycle")
        result["previous_sha256"] = hashlib.sha256(body).hexdigest()
        previous_state = log["restored"]
    state = (run.parents[2] / args.acf).parent / "plugins/SR20Field/condition-v1.txt"
    request = takeoff.request(args.acf, oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    result["request"] = request
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
            t.load(api, args, result)
            card = cold_observer(api, args, result)
            try:
                card.preflight()
                verify_load(result)
                if args.standalone:
                    previous_state = result["initial"]
                record = state.read_bytes()
                result.update(compare(previous_state, result["initial"], record.decode("ascii")))
                # The later running-engine check can advance the
                # clock again. Retain the exact pre-reload bytes here.
                result["record_ascii"] = record.decode("ascii")
                result["record_sha256"] = hashlib.sha256(record).hexdigest()
            finally:
                t.pause(api, True, 10)
            if args.reload:
                reload_at_rest(api, args, result, previous_state, state)
        result["status"] = "checks_passed_pending_log_review"
        print(result["status"], result["readback"], flush=True)
    finally:
        (args.out/"readback.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
