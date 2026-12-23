"""Parked trial, convenience controller through the aircraft commands and door handles."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from breaker_shot import EYE, HEAD, SPOTS
import capture
import electrical_card as e
import trial as t
from release import VERSION

HANDLES = "sim/cockpit2/switches/door_open_ratio"
DOOR = "sim/flight_controls/door_toggle_"
EXTRA = {"handles": HANDLES, "doors": "sim/flightmodel2/misc/door_open_ratio",
         "time": t.REFS["time"], "photocell": "sim/graphics/misc/photo_auto_atten",
         "switches": "sim/cockpit2/switches/generic_lights_switch",
         **{k: t.MOD+k for k in ("dome_lit", "steps_lit", "baggage_lit", "cabin_light_mode",
                                 "halo_level", "ground_lit", "wingtip_remaining_s",
                                 "conv_remaining_s", "cb_conv_lights_amps", "cb_conv_lights_open",
                                 "fuse_conv_open", "bus_conv_volts", "short_conv_lights")}}
MODES = [t.MOD+"cabin_light_"+mode for mode in ("off", "auto", "on")]
LAMPS = ("dome_lit", "steps_lit", "baggage_lit")
BREAKER = t.MOD+"cb_conv_lights"
SHORT = t.MOD+"short_conv_lights"

# Expected door handles, mode, lamp requests after protection and breaker/fuse.
# Both masters are off except for the explicit isolation checks.
EXPECTED = {
    "closed":    ("000", 1, "000", 0, 0),
    "on":        ("000", 2, "100", 0, 0),
    "cargo":     ("001", 2, "101", 0, 0),
    "off":       ("001", 0, "000", 0, 0),
    "cargo_only":("001", 1, "001", 0, 0),
    "left":      ("101", 1, "111", 0, 0),
    "both":      ("111", 1, "111", 0, 0),
    "right":     ("010", 1, "110", 0, 0),
    "pulled":    ("010", 1, "000", 1, 0),
    "restored_cb": ("010", 1, "110", 0, 0),
    "tripped":   ("010", 1, "000", 2, 1),
    "fused":     ("010", 1, "000", 0, 1),
    "repaired":  ("010", 1, "110", 0, 0),
    "off_open":  ("010", 0, "000", 0, 0),
    "relit":     ("010", 1, "110", 0, 0),
    "before_60": ("010", 1, "110", 0, 0),
    "after_60":  ("010", 1, "110", 0, 0),
    "bat2":      ("000", 1, "000", 0, 0),
    "bat1":      ("000", 1, "000", 0, 0),
    "dark":      ("000", 0, "000", 0, 0),
    "isolated":  ("000", 1, "000", 1, 0),
    "restored":  ("000", 1, "000", 0, 0),
}
WINGS = {"left", "both", "right", "restored_cb", "repaired", "relit", "before_60"}
POWER = {"bat2": [0, 1], "bat1": [1, 0], "dark": [1, 0], "isolated": [1, 0]}


def judge(samples):
    errors = []
    for label, (handles, mode, lamps, breaker, fuse) in EXPECTED.items():
        if label not in samples:
            errors.append(label+" missing")
            continue
        s = samples[label]
        def need(ok, key):
            if not ok:
                errors.append(label+" "+key)
        for k in ("doors", "handles"):
            need(all(abs(s[k][i]-int(v)) < .02 for i, v in enumerate(handles)), k)
        need(s["cabin_light_mode"] == mode, "selector")
        need(all(s[k] == int(v) for k, v in zip(LAMPS, lamps)), "lamps")
        need(s["cb_conv_lights_open"] == breaker and s["fuse_conv_open"] == fuse, "protection")
        wing = label in WINGS
        halo = wing or label == "bat1"
        need(s["ground_lit"] == int(wing), "ground lights")
        expected = min(1., max(.2, s["photocell"])) if halo else 0.
        need(abs(s["halo_level"]-expected) < .01, "halo")
        need(abs(s["switches"][10]-expected) < .01, "halo switch")
        need(0 <= s["cb_conv_lights_amps"] < .05 if lamps == "000" and not halo else
             .05 < s["cb_conv_lights_amps"] < 5, "load")
        need(s["bus_conv_volts"] < .1 if fuse else s["bus_conv_volts"] > 20, "convenience bus")
        power = POWER.get(label, [0, 0])
        need(s["battery"][:2] == power, "master position")
        for k in ("m1_volts", "m2_volts"):
            need(s[k] > 20 if power[0] else s[k] < 1, k)
        if label == "before_60":
            need(0 < s["wingtip_remaining_s"] < 3., "before timeout")
        if label == "after_60":
            need(s["wingtip_remaining_s"] == 0, "after timeout")
    if all(k in samples for k in ("relit", "before_60", "after_60")):
        origin = samples["relit"]["time"]
        if not 57 < samples["before_60"]["time"] - origin < 60 < samples["after_60"]["time"] - origin < 63:
            errors.append("timer observation times")
    return errors


class Card(e.Card):
    def read(self, label, delay=1.5):
        s = super().read(label, delay)
        values = self.api.get_batch(EXTRA.values())
        s.update({k: values[key] for k, key in EXTRA.items()})
        print("door", s["doors"][:3], "lamps", [s[k] for k in LAMPS], flush=True)
        return s

    def doors(self, pattern):
        self.verify()
        before = self.api.get_batch([HANDLES])[HANDLES]
        for i, want in enumerate(pattern):
            if abs(float(want)-before[i]) > .5:
                self.send(DOOR+str(i+1))
        end = time.monotonic() + 9
        while time.monotonic() < end:
            pose = self.api.get_batch([EXTRA["doors"]])[EXTRA["doors"]]
            if all(abs(a-float(b)) < .02 for a, b in zip(pose, pattern)):
                return
            time.sleep(.15)
        raise RuntimeError(f"Door positions {pose[:3]} did not reach {pattern}")

    def shot(self, label):
        if not self.args.shots:
            return
        self.verify()
        capture.screenshot(self.api, self.args.shots / "Output" / "screenshots", self.args.out,
                           label, self.log, paused=False)

    def view(self, panel):
        self.verify()
        # Look up at the roof assembly, or across the seats. Move the camera only.
        xyz = (0., 1.724, .165) if panel else (-.22, 1.72, -.23)
        for key, origin, x in zip(HEAD, EYE, xyz):
            self.api.set_dataref(key, self.log["before"][key]+x-origin)
        for key, x in zip(HEAD[3:], (0., 86., 0.) if panel else (160., -14., 0.)):
            self.api.set_dataref(key, x)
        time.sleep(.85)

    def wing_view(self):
        self.verify()
        # From beyond the port wing, looking inboard and slightly down.
        for key, origin, x in zip(HEAD, EYE, (-7.6, 2.06, .58)):
            self.api.set_dataref(key, self.log["before"][key]+x-origin)
        for key, x in zip(HEAD[3:], (72., -30., 0.)):
            self.api.set_dataref(key, x)
        time.sleep(.85)

    def spill_sequence(self, label):
        # A flash can brighten the entire ramp. Keep the camera fixed
        # and collect three frames per state for a separate image check.
        refs = [*HEAD, EXTRA["time"], EXTRA["ground_lit"], EXTRA["halo_level"]]
        for suffix in ("", "_2", "_3"):
            name = label + suffix
            self.verify()
            before = self.api.get_batch(refs)
            self.shot(name)
            after = self.api.get_batch(refs)
            self.log.setdefault("spill_states", {})[name] = [before, after]
            time.sleep(.37)

    def timer(self):
        if self.args.spill:
            self.wing_view()
            self.spill_sequence("unlit")
        self.send(MODES[1])
        origin = self.read("relit", .15)["time"]
        if self.args.spill:
            time.sleep(.85)
            self.spill_sequence("wing")
        elif self.args.shots:
            self.wing_view()
            self.shot("wing")
        end = time.monotonic() + 105
        for label, at in (("before_60", 58), ("after_60", 61)):
            while self.api.get_scalar(EXTRA["time"]) - origin < at:
                if time.monotonic() > end:
                    raise RuntimeError("No wingtip timer observation")
                self.verify()
                time.sleep(.2)
            self.read(label, 0)
        if self.args.spill:
            self.spill_sequence("expired")
        else:
            self.shot("expired")

    def exercise(self):
        self.read("closed", 3)
        for label, commands in (
            ("on", [MODES[2]]), ("cargo", []), ("off", [MODES[0]]), ("cargo_only", [MODES[1]]),
            ("left", []), ("both", []), ("right", []), ("pulled", [BREAKER]),
            ("restored_cb", [BREAKER]), ("tripped", [SHORT]), ("fused", [SHORT, BREAKER]),
            ("repaired", [t.MOD+"cb_reset"]), ("off_open", [MODES[0]]),
        ):
            self.doors(EXPECTED[label][0])
            self.send(*commands)
            self.read(label, 2.5 if label == "tripped" else 1.25)
            if self.args.shots and label in ("on", "off"):
                self.view(True)
                self.shot(label)
                if label == "on":
                    self.api.set_dataref(SPOTS, 1)
                    time.sleep(.6)
                    self.shot("targets")
                    self.api.set_dataref(SPOTS, 0)
            if self.args.shots and label in ("right", "pulled"):
                self.view(False)
                self.shot(label)
        self.timer()
        self.doors("000")
        for label, commands in (
            ("bat2", [e.BAT+"2_on"]),
            ("bat1", [e.BAT+"2_off", e.BAT+"1_on"]),
            ("dark", [MODES[0]]), ("isolated", [BREAKER, MODES[1]]),
        ):
            self.send(*commands)
            self.read(label)
            self.shot(label)


def run(api, args, log):
    args.engine = args.baseline = False
    log["request"] = e.scene(args.acf, False)
    log["request"]["data"]["local_time"]["time_in_24_hours"] = 21.75
    t.load(api, args, log)
    c = Card(api, args, log)
    c.verify()
    api.require_datarefs([*e.REFS.values(), *EXTRA.values(), *HEAD, SPOTS])
    if api.get_scalar(t.MOD+"version") != args.version:
        raise RuntimeError("Trial version mismatch")
    before = log["before"] = api.get_batch([*HEAD, SPOTS, HANDLES])
    if any(before[HANDLES][:3]):
        raise RuntimeError("Requires fresh cold trial with doors shut")
    t.pause(api, False, 120)
    try:
        c.exercise()
    finally:
        try:
            c.verify()
            if args.shots:
                for key in [*HEAD, SPOTS]:
                    api.set_dataref(key, before[key])
            c.send(t.MOD+"cb_reset", MODES[1])
            c.doors("000")
        finally:
            e.restore(c)
    log["errors"] += log["restore_errors"] + judge(c.samples)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--shots", type=Path, help="Simulator root")
    p.add_argument("--spill", action="store_true", help="Capture three states for wing_lights.py")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.spill and not args.shots:
        p.error("--spill requires --shots")
    if (args.version < 138 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or ".." in args.acf or "\\" in args.acf):
        p.error("Use a separate 1.38+ test aircraft")
    args.out.mkdir(parents=True)
    log = dict(errors=[], captures={}, version=args.version, sample_refs=e.REFS | EXTRA,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
            run(api, args, log)
        log["status"] = "miss" if log["errors"] else "pass_pending_image_and_log_review"
    except Exception as exc:
        log.update(status="rejected", error=repr(exc))
        raise
    finally:
        (args.out / "lighting.json").write_text(json.dumps(log, indent=1), encoding="utf8", newline="\n")
        print(log["status"], log["errors"], flush=True)
    return 2 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
