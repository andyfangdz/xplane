"""Compare a failed stall detector with a loss of its electrical supply.

After idle.py, in a separate harness aircraft. Exercise the failure input
and the STALL WARNING breaker, including restoration while the external fault persists.
Never inject a stall indication or touch the stall warning threshold.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import backup_card as b
from backup_card import require
import cas_card as cas
from sensor_labels import frame_at
import trial as t

FAULT = "sim/operation/failures/rel_stall_warn"
CB = t.MOD+"cb_stall"
EXTRA = dict(failure=FAULT, opened=CB+"_open", amps=CB+"_amps", breakers=t.MOD+"breakers_open",
             stall="sim/cockpit2/annunciators/stall_warning", servos=t.REFS["servos"],
             brake="sim/cockpit2/controls/parking_brake_ratio",
             threshold="sim/aircraft/overflow/acf_stall_warn_alpha",
             **{k: v for k, v in cas.REFS.items() if k.startswith(("cas_", "line_"))})
STAGES = {
    "normal": (0,0), "sensor": (6,0), "both": (6,1), "powered": (6,0), "repaired": (0,0),
    "breaker": (6,1), "closed": (0,0),
}


def validate(log):
    require(list(log["captures"]) == list(STAGES), "Wrong sample order")
    for key, (failure, opened) in STAGES.items():
        item = log["captures"][key]
        for s in (item["before"], item["after"]):
            entries = cas.lines(s)
            require(s["failure"] == failure and s["opened"] == s["breakers"] == opened,
                    key+" wrong circuit or failure state")
            require(not s["stall"] and not s["servos"] and not s["cas_practice"]
                    and not any(k == "STALL" for k, _, _ in entries), key+" false STALL indication")
            require(not cas.order_errors(entries), key+" incorrect alert order")
            alerts = [(k, level) for k, level, _ in entries if k == "STALL WARN FAIL"]
            expected = [("STALL WARN FAIL",cas.CAUTION)] if failure else []
            require(alerts == expected, key+" expected "+repr(expected)+", saw "+repr(entries))
            if opened:
                require(s["amps"] < .01, key+" open breaker drawing current")
    return len(STAGES)


class Detector(b.Displays):
    def read(self, label):
        s = super().read(label)
        require(not s["servos"] and not s["cas_practice"] and s["brake"] >= .97
                and s["breakers"] == s["opened"], "Needs stationary, isolated trial")
        return s

    @contextmanager
    def breaker(self):
        require(not self.api.get_scalar(EXTRA["opened"]), "Pre-existing open breaker")
        try:
            self.command(CB, .9)
            self.wait("interrupted", lambda s: s["opened"] and s["failure"] == 6)
            yield
        finally:
            if self.api.get_scalar(EXTRA["opened"]) == 1:
                self.command(CB, .9)
            require(not self.api.get_scalar(EXTRA["opened"]), "Failed to restore breaker")

    def observe(self):
        def picture(key):
            failure, opened = STAGES[key]
            self.wait(key+"_feed", lambda v: v["failure"] == failure and v["opened"] == opened)
            s = self.shot(key)
            after = self.read(key+"_after")
            self.log["captures"][key].update(before=s, after=after)
            frame_at(self.args.out, self.log, key)
            print(key, failure, opened, s["amps"], cas.lines(s), flush=True)

        with self.window(b.PILOT):
            picture("normal")
            with self.failure("failure"):
                picture("sensor")
                with self.breaker():
                    picture("both")
                picture("powered")
            picture("repaired")
            with self.breaker():
                picture("breaker")
            picture("closed")


def run(api, args, log):
    c = Detector(api, args, log)
    c.refs.update(EXTRA)
    api.require_datarefs(EXTRA.values())
    initial = c.read("start")
    require(CB in api.commands and initial["paused"] and initial["backup"] == [0, 0]
            and not any(initial[k] for k in (*b.FAULTS,"opened","failure","stall","mode")),
            "Start at idle without failures")
    try:
        t.pause(api, False, 10)
        c.normal()
        c.observe()
    finally:
        t.pause(api, True, 10)
        final = c.read("restored")
        require(all(initial[k] == final[k] for k in (*b.FAULTS, "mode", "backup", "failure",
                "paused", "stall", "servos", "breakers", "opened")), "Incomplete restoration")
    if args.verify:
        validate(log)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a dedicated 1.39 trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"detector.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
