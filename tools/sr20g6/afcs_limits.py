"""Parked flight-director reference comparison for the SR20G6 systems trial.

Use after idle.py in the hidden, joystick-disabled harness. The FD remains
uncoupled. Each boundary test seeds one valid native reference, presses
the actual NOSE key and reads the resulting reference. No servo engagement,
direct mode changes, axes, failures, real controls or feedback.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_director as d
import afcs_ground as g
import afcs_parked as park
import backup_card as b
from backup_card import require
import toga_card as toga
import trial as t

# Garmin 190-02183-03 Rev A p. 393, table 7-2. NOSE UP reduces FLC IAS.
AXES = {
    "pit": ("fd", "pitch_ref", 3, -15., 20., .5, 0.),
    "vs": ("vs", "vvi_dial_fpm", 4, -3000., 1500., 100., 0.),
    "flc": ("flc", "ias", 5, 80., 185., -1., 120.),
}
PITCH = t.AP+"sync_hold_pitch_deg"


class Bench(d.Director):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update(pitch_ref=PITCH)
        api.require_datarefs([PITCH])

    def observe(self, name, mode, duration=.4):
        s = self.watch(name, duration)
        require(s["flight_director_mode"] == 1 and s["vertical_mode"] == mode
                and not s["ap_disc_cause"] and not s["servos"], name+" director mode")
        return s

    def axis(self, name):
        button, key, mode, lo, hi, signed_step, center = AXES[name]
        self.command(b.key(1, button))
        entry = self.observe(name+"_selected", mode)
        self.log["selected"][name] = entry[key]
        for label, ref in (("center", center), ("low", lo), ("high", hi)):
            for direction in ("up", "down"):
                tag = "_".join([name, label, direction])
                self.observe(tag+"_ready", mode, .1)
                self.api.set_dataref(self.refs[key], ref)
                before = self.observe(tag+"_seed", mode, .28)
                require(abs(before[key]-ref) < .05, f"{tag} cannot seed {ref}, got {before[key]}")
                a.key(self.api, self.log, toga.NUDGE[direction], duration=.12, wait=.16)
                after = self.observe(tag, mode, .32)
                want = max(lo, min(hi, ref+(signed_step if direction == "up" else -signed_step)))
                self.log["cases"][tag] = dict(prior=before[key], expected=want, readback=after[key])
                print(tag, before[key], "expected", want, "observed", after[key], flush=True)
        self.command(b.key(1, "fd"))
        self.wait(name+"_clear", lambda s: s["flight_director_mode"] == 0)


def check(log):
    cases = log["cases"]
    expected = {f"{a}_{b}_{c}" for a in AXES for b in ("center", "high", "low") for c in ("up", "down")}
    require(set(cases) == expected and set(log["selected"]) == set(AXES), "Incomplete reference test")
    require(abs(log["selected"]["vs"]) <= .1 and abs(log["selected"]["flc"]-80.) <= .1,
            "Incorrect VS or FLC sync")
    for tag, item in cases.items():
        axis, label, direction = tag.split("_")
        _, _, _, lo, hi, increment, center = AXES[axis]
        prior = dict(low=lo, high=hi, center=center)[label]
        target = prior+(increment if direction == "up" else -increment)
        require(abs(item["prior"]-prior) <= .05 and abs(item["readback"]-min(hi, max(lo, target))) <= .05,
                f"{tag} reference {item}")
    require(all(not r["servos"] and not r["ap_lamp"] and not r["ap_disc_events"]
                for r in log["observations"]), "Unexpected servo or AP event")


def run(api, args, log):
    c = Bench(api, args, log)
    first = c.read("initial")
    require(first["paused"] and not first["flight_director_mode"] and not first["mode"]
            and not any(first[k] for k in g.CLEAN) and first["backup"] == [0, 0], "Needs idle")
    try:
        t.pause(api, False, 10)
        c.normal()
        c.wait("ready", lambda s: s["state"] == 4 and not s["sensor_compare"]
               and min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2]), 50)
        for name in AXES:
            c.axis(name)
    finally:
        try:
            if api.get_scalar(c.refs["flight_director_mode"]):
                c.command(park.CLEAR)
        finally:
            t.pause(api, True, 10)
        off = c.read("isolated")
        require(off["paused"] and not off["flight_director_mode"], "Director remained active")
        dials = (*d.DIALS, "pitch_ref")
        for key in dials:
            if abs(off[key]-first[key]) > .01:
                api.set_dataref(c.refs[key], first[key])
        last = c.read("restored")
        require(all(abs(last[k]-first[k]) <= .01 for k in dials), "Calibration not restored")
    if args.verify:
        check(log)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true")
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, cases={}, selected={}, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"limits.json").open("x", encoding="utf8") as out:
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
