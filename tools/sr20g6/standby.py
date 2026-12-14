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
from pathlib import Path
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def command(path, run, deadline):
    argv = json.loads(path.read_text(encoding="utf-8-sig"))
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        raise ValueError("A command is a list of strings")
    script = (HERE / argv[0]).resolve()
    if script.parent != HERE or script.suffix != ".py" or not script.is_file():
        raise ValueError(f"Not a script in {HERE.name}: {argv[0]}")
    return [sys.executable, str(script),
            *(a.replace("{run}", run).replace("{deadline}", str(deadline)) for a in argv[1:])]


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True, help="Folder watched for *.json commands")
    parser.add_argument("--run", required=True, help="Session run directory")
    parser.add_argument("--deadline", type=int, required=True, help="Unix time of the session limit")
    parser.add_argument("--idle-min", type=float, default=12., help="End after this long with nothing queued")
    parser.add_argument("--port", type=int, help="Simulator Web API port; end when it stops answering")
    args = parser.parse_args()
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
        path = waiting[0]
        claimed = path.with_suffix(".running")
        path.replace(claimed)
        code, note = None, ""
        try:
            argv = command(claimed, args.run, args.deadline)
            with claimed.with_suffix(".log").open("w", encoding="utf-8", newline="\n") as log:
                code = subprocess.run(argv, cwd=HERE.parent.parent, stdout=log, stderr=subprocess.STDOUT).returncode
        except (OSError, ValueError) as exc:
            note = repr(exc)
        claimed.replace(claimed.with_suffix(".done"))
        print(time.strftime("%H:%M:%S"), path.name, "exit", code, note, flush=True)
        idle = time.time()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
