"""Audit a completed SR20 Field cycle from its archived harness session.

Run only after X-Plane has quit. Reads local evidence, never starts the
simulator, changes an aircraft or writes a condition record.
"""
import argparse
import hashlib
import json
from pathlib import Path

import condition_readback
from condition_readback import verify_load
from start_card import require
import trial as t


def verify_reload(log_text, acf):
    """A matching state in memory alone is not evidence of a new plugin."""
    identity = "(org.xplane.community.sr20g6.field)"
    plugin = acf.replace("\\", "/").rsplit("/", 1)[0]+"/plugins/SR20Field/64/win.xpl"
    lifecycle = []
    for raw in log_text.splitlines():
        line = raw.replace("\\", "/")
        if identity not in line:
            continue
        if line.startswith("Loaded: "):
            require(plugin in line, "Different Field aircraft in log")
            lifecycle.append("start")
        elif line.startswith("Unloading plugin "):
            lifecycle.append("stop")
    require(lifecycle == ["start", "stop", "start", "stop"]
            and log_text.count("[SR20 G6] Field Edition 1.39 loaded") == 2
            and "X-Plane has shut down" in log_text, "Missing unload, reload or clean shutdown")
    return lifecycle


def verify_record(readback, previous):
    record = readback["record_ascii"]
    require(hashlib.sha256(record.encode("ascii")).hexdigest() == readback["record_sha256"],
            "Saved condition digest")
    for observed in (readback, readback["reload"]):
        verify_load(observed)
        parsed = condition_readback.compare(previous, observed["initial"], record)
        require(all(observed[k] == v for k,v in parsed.items()), "State mismatch across restart")
    require(readback["initial"]["startup_pref"] == readback["reload"]["initial"]["startup_pref"],
            "Startup preference changed")


def review(folder):
    """Offline check on a closed two-card cycle and reload session."""
    import engine_cycle

    def get(name):
        return json.loads((folder/name).read_bytes())

    quit_note = get("quit.json")
    restored = get("restoration.json")
    require(quit_note["clean"] and quit_note["exited"] and not quit_note["forced_stop"]
            and not quit_note["identity_mismatch"]
            and get("protected-state-verification.json")["verified"]
            and all(restored[k] for k in ("restored", "helpers_removed", "source_hashes_match",
                                          "exact_name_sets_verified")), "Unverified session cleanup")
    cycles, reads = list(folder.glob("*/cycle.json")), list(folder.glob("*/readback.json"))
    require(len(cycles) == len(reads) == 1, "Expected one cycle and one readback")
    cycle = json.loads(cycles[0].read_bytes())
    readback = json.loads(reads[0].read_bytes())
    require(not readback["standalone"] and
            readback["reader_sha256"] == hashlib.sha256(Path(condition_readback.__file__).read_bytes()).hexdigest(),
            "Readback is not the matching post-flight observer")
    require(cycle["version"] == 139 and t.field_trial(cycle["acf"], 139)
            and cycle["acf"] == readback["acf"] and cycle["status"] == readback["status"]
            == "checks_passed_pending_log_review" and engine_cycle.assess(cycle)
            and readback["previous_sha256"] == hashlib.sha256(cycles[0].read_bytes()).hexdigest(),
            "Cycle, readback or replay mismatch")
    require(all(cycle["scripts"][name] == hashlib.sha256((Path(__file__).parent /
            ("tests" if name == "circuit.rs" else "") / name).read_bytes()).hexdigest()
            for name in ("circuit.rs", "engine_cycle.py", "start_card.py",
                         "takeoff.py", "landing.py", "engine_ground.py")), "Observer version mismatch")
    states = verify_reload((folder/"Log.txt").read_text(encoding="utf-8", errors="replace"), cycle["acf"])
    verify_record(readback, cycle["restored"])
    return dict(plugin=states, condition=cycle["condition"], file_sha256=readback["record_sha256"],
                fuel=cycle["balance"], soak_s=cycle["soak_s"], checks=cycle["checks"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(review(parser.parse_args().folder), indent=2, allow_nan=False))
