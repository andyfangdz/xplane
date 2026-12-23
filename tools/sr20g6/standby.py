"""Run trial commands dropped into a folder while one Field session stays up.

A session step. It lets the next card depend on the last result without a
simulator restart. Each command is a JSON file holding one argument list for a
Python script in this folder, such as
["matrix.py", "run", "--port", "8097", "--out", "{run}/a", "--deadline", "{deadline}"].
Files run one at a time in name order. "{run}" and "{deadline}" are filled in
as in session.ps1. The step ends when a file named "stop" appears or two
minutes before the session limit. With --port it also ends, leaving the queue
as it is, when the simulator stops answering.
"""
import argparse
import json
import math
from pathlib import Path
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def memory_reserve_gib():
    """Return Windows system commit headroom and available physical GiB."""
    import ctypes as c
    from ctypes.wintypes import DWORD

    class PerformanceInfo(c.Structure):
        _fields_ = ([("cb", DWORD)] + [(name, c.c_size_t) for name in (
            "CommitTotal", "CommitLimit", "CommitPeak", "PhysicalTotal", "PhysicalAvailable",
            "SystemCache", "KernelTotal", "KernelPaged", "KernelNonpaged", "PageSize")]
            + [("HandleCount", DWORD), ("ProcessCount", DWORD), ("ThreadCount", DWORD)])

    info = PerformanceInfo()
    if not c.windll.psapi.GetPerformanceInfo(c.byref(info), c.sizeof(info)):
        raise c.WinError()
    gib = info.PageSize / (1024 ** 3)
    return (info.CommitLimit - info.CommitTotal) * gib, info.PhysicalAvailable * gib


def command(path, run, deadline):
    argv = json.loads(path.read_text(encoding="utf-8-sig"))
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        raise ValueError("A command is a list of strings")
    script = (HERE / argv[0]).resolve()
    if script.parent != HERE or script.suffix != ".py" or not script.is_file():
        raise ValueError(f"Not a script in {HERE.name}: {argv[0]}")
    return [sys.executable, str(script),
            *(a.replace("{run}", run).replace("{deadline}", str(deadline)) for a in argv[1:])]


def reserve_seconds(waiting):
    """Reserve time for long battery, warm-up and in-flight checks.

    These are dispatch estimates. Keep both jobs in the queue if the
    remaining time is too short. Never interrupt a flight to meet an estimate.
    """
    def options(path):
        try:
            return command(path, "", 0)
        except (ValueError, OSError):
            # The usual dispatcher reports a malformed command.
            return None

    def duration(args):
        if args:
            script = Path(args[1]).name
            if script == "afcs_lateral.py" and ("heading" in args or "--mode=heading" in args):
                return 840
            if script == "afcs_ils.py":
                return 540 if "--capture" in args else 390
            if script == "afcs_departure.py":
                return 260
            if script == "lean_check.py":
                return 220 if "--slow" in args else 140
            if script == "engine_cycle.py":
                return 1820
            if script == "restart_sequence.py":
                return 950 if any(a in ("hot_dry", "hot_wet") for a in args) else 305
            if script == "engine_ground.py":
                return 1680 if "deposits" in args else 1130
            if script == "mixture_response.py":
                return 300
            if script == "main_battery.py":
                return 180 if "--preview" in args else 2030
            if script == "power_loss_card.py" and "reserve" in args:
                return 2050
            if script == "start_card.py" and "--warmup" in args:
                if "--heated-restart" in args:
                    return 1050
                return 730 if "--hot-mixture" in args else 590 if "--hot-hold" in args else 300
            if script in ("afcs_usp.py", "afcs_limited.py"):
                return 210
        return 120

    current = options(waiting[0])
    if current and Path(current[1]).name == "systems_entry.py" and len(waiting) > 1:
        following = options(waiting[1])
        if following and Path(following[1]).name.startswith("afcs_"):
            return 90+duration(following)
    if current and Path(current[1]).name == "trial.py" and len(waiting) > 1:
        following = options(waiting[1])
        if following and Path(following[1]).name in ("mixture_response.py", "lean_check.py"):
            return 150+duration(following)
    return duration(current)


def answering(port, tries=3, wait=4.):
    """A crashed simulator fails every queued card in seconds; keep them for the next session."""
    for attempt in range(tries):
        try:
            socket.create_connection(("127.0.0.1", port), 2).close()
            return True
        except OSError:
            if attempt + 1 < tries:
                time.sleep(wait)
    return False


def observe_startup(api, samples, stop, seconds=20.):
    """Observe the initial parked flight before the queue can replace it.

    A ready web server can precede a paired override reset by a few
    frames. Do not correct the controls here. The log review separately
    accounts for any interruption, even when control is back by dispatch.
    """
    import trial as t
    refs = dict(time=t.REFS["time"], paused=t.PAUSED, ground="sim/flightmodel/failures/onground_any",
                gs=t.POS+"groundspeed", pitch=t.REFS["prop_override"], throttle=t.REFS["throttle_override"],
                active=t.MOD+"active", coupled=t.MOD+"coupled", conflict=t.MOD+"conflict")
    deadline = time.monotonic()+seconds
    api.refresh_catalogs()
    api.require_datarefs(refs.values())
    since = None
    while time.monotonic() < deadline and not stop.exists():
        raw = api.get_batch(list(refs.values()))
        r = {k: raw[v] for k, v in refs.items()}
        if not all(math.isfinite(value) for value in r.values()):
            raise ValueError("Invalid initial flight reading")
        if samples and samples[-1]["time"] > r["time"]:
            raise ValueError("Unexpected flight reset before dispatch")
        samples.append(r)
        if r["ground"] != 1 or abs(r["gs"]) >= .25:
            raise ValueError("Initial flight is no longer parked")
        if (r["paused"] or r["conflict"]
                or not all(r[k] == 1 for k in ("active", "pitch", "throttle", "coupled"))):
            since = None
        elif since is None:
            since = r["time"]
        elif r["time"] >= 6.25 and r["time"]-since >= .25:
            return True
        time.sleep(.05)
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True, help="Folder watched for *.json commands")
    parser.add_argument("--run", required=True, help="Session run directory")
    parser.add_argument("--deadline", type=int, required=True, help="Unix time of the session limit")
    parser.add_argument("--idle-min", type=float, default=12., help="End after this long with nothing queued")
    parser.add_argument("--port", type=int, help="Simulator Web API port; end when it stops answering")
    parser.add_argument("--check-memory", action="store_true",
                        help="Check Windows commit and physical reserves before taking a queued job")
    parser.add_argument("--observe-startup", action="store_true",
                        help="Wait for the initial running Field flight at rest before the first card")
    args = parser.parse_args()
    if args.observe_startup and not args.port:
        parser.error("--observe-startup needs --port")
    args.dir.mkdir(parents=True, exist_ok=True)
    idle = time.time()
    while time.time() < args.deadline - 120 and not (args.dir / "stop").exists():
        waiting = sorted(args.dir.glob("*.json"))
        if not waiting:
            if time.time() - idle > args.idle_min * 60:
                print("idle limit", flush=True)
                break
            time.sleep(1)
            continue
        if args.port and not answering(args.port):
            print(time.strftime("%H:%M:%S"), "simulator not answering;", len(waiting), "left queued", flush=True)
            return 3
        if args.check_memory:
            try:
                commit, physical = memory_reserve_gib()
            except (OSError, AttributeError) as error:
                print("Unable to check memory reserve", error, flush=True)
                return 4
            if commit < 12 or physical < 6:
                print(f"Low memory reserve ({commit:.2f} GiB commit, {physical:.2f} GiB physical), "
                      f"{len(waiting)} left queued", flush=True)
                return 4
        if args.observe_startup:
            import trial as t
            samples = []
            with (Path(args.run)/"startup-sample.json").open("x", encoding="utf-8") as record:
                ready = False
                try:
                    with t.XPlaneApi(args.port, timeout=6, workers=10) as api:
                        ready = observe_startup(api, samples, args.dir/"stop")
                finally:
                    json.dump(dict(ready=ready, samples=samples), record, indent=1, allow_nan=False)
            if (args.dir/"stop").exists():
                return 0
            if not ready:
                print("Could not verify initial governor ownership. Commands remain queued.", flush=True)
                return 5
            args.observe_startup = False
            continue
        reserve = reserve_seconds(waiting)
        if args.deadline-time.time() < reserve:
            print(f"Need {reserve}s for {waiting[0].name}. {len(waiting)} jobs left queued.", flush=True)
            break
        path = waiting[0]
        claimed = path.with_suffix(".running")
        path.replace(claimed)
        code, note = None, ""
        started = time.monotonic()
        try:
            argv = command(claimed, args.run, args.deadline)
            with claimed.with_suffix(".log").open("w", encoding="utf-8", newline="\n") as log:
                code = subprocess.run(argv, cwd=HERE.parent.parent, stdout=log, stderr=subprocess.STDOUT).returncode
        except (OSError, ValueError) as exc:
            note = repr(exc)
        claimed.replace(claimed.with_suffix(".done"))
        print(time.strftime("%H:%M:%S"), path.name, "exit", code,
              f"wall={time.monotonic()-started:.3f}s", note, flush=True)
        if code not in (0, 2):
            print("Stopping after a runner error. Remaining jobs are still queued.", flush=True)
            return 1
        idle = time.time()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
