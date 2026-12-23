"""MD302 pressure, ground shutdown and display test for an isolated Field trial.

Use --air only after a paused 6000 ft trial.py --wb-route cruise.
Runs the same commands used by the cockpit. A hidden X-Plane camera captures
the standby screens and optional click spots. This does not drive the mouse.
"""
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

GAUGE = "sim/cockpit2/gauges/"
PRESSURE = GAUGE + "actuators/barometer_setting_in_hg_"
REFS = dict(pilot=PRESSURE + "pilot", local=PRESSURE + "stby",
            alt=GAUGE + "indicators/altitude_ft_stby", primary=GAUGE + "indicators/altitude_ft_pilot",
            **{key: t.MOD + "standby_" + key for key in
               ("mode", "showing", "charge_pct", "on_battery", "countdown_s", "failed")})
BARO = "sim/instruments/barometer_"
RIGHT, LEFT, PUSH = [t.MOD + "standby_" + s for s in ("right", "left", "push")]
SCREEN = {key: t.MOD + "standby_" + key for key in
          ("device", "draws", "knob_page", "cursor", "detent", "metric", "mbar", "barometer_adjusting")}
# Object coordinates, 16 cm from the glass along its normal.
CAMERA = (-.28961, 1.4417, -.6226)


def judge(s):
    """Expect a local detent, no backfeed and a fresh primary setting to sync."""
    errors = []

    def need(ok, what):
        if not ok:
            errors.append(what)

    a, b, c, d, f = (s[k] for k in ("lit", "local_up", "local_down", "differ", "primary_down"))
    need(abs(a["pilot"] - a["local"]) < .001 and a["mode"] == 2, "Initial sync or aircraft power")
    for sample, delta, name in ((b, .01, "clockwise"), (c, 0., "anticlockwise"), (d, .01, "repeat")):
        need(abs(sample["local"] - a["local"] - delta) < .001, name + " standby pressure")
        need(abs(sample["pilot"] - a["pilot"]) < .001, name + " moved primary pressure")
        need(abs(sample["primary"] - a["primary"]) < 4., name + " moved primary altitude")
    need(5. < b["alt"] - a["alt"] < 15., "Standby altitude response to one detent")
    need(abs(f["pilot"] - a["pilot"] + .01) < .001 and abs(f["local"] - f["pilot"]) < .001,
         "Primary change did not resynchronise")
    for key, mode in (("both_out", 4), ("keep", 3), ("off", 0), ("restored_power", 2)):
        sample = s[key]
        need(sample["mode"] == mode and bool(sample["showing"]) == bool(mode), key + " indication")
        need(bool(sample["on_battery"]) == (mode in (3, 4)), key + " supply")
    need(0 < s["both_out"]["countdown_s"] < 60, "No shutdown countdown")
    if "device" in a:
        need(a["device"] == 1 and a["draws"] > 0 and s["keep"]["draws"] > a["draws"],
             "No independent display draws on battery")
        need(b["detent"] == (a["detent"] + 1) % 16 and c["detent"] == a["detent"] and
             f["detent"] == d["detent"], "Wrong knob animation or sync moved knob")
        need(b["barometer_adjusting"] == 1, "Missing BARO adjustment annunciation")
        need(s["both_out"]["knob_page"] == 5 and s["both_out"]["cursor"] == 1
             and s["choose"]["cursor"] == 0, "Ground OFF and ON selection")
        need(s["keep"]["knob_page"] == 0 and s["menu"]["knob_page"] == 2
             and s["power_choice"]["cursor"] == 7, "Battery power-off menu navigation")
        need(abs(s["backup_up"]["local"] - s["keep"]["local"] - .01) < .001
             and abs(s["backup_up"]["pilot"] - s["keep"]["pilot"]) < .001,
             "Local pressure lost with the PFD")
        need(s["failure"]["failed"] == 1 and s["failure"]["showing"] == 0
             and s["recovered"]["failed"] == 0 and s["recovered"]["showing"] == 1,
             "Standby failure or recovery")
    return errors


DEPLETION_VIEWS = ("lit", "both_out", "keep", "off", "restored_power", "failure", "recovered")


def check_captures(folder, log, air=False, *, depletion=False):
    """Require the entire requested sequence, including unscored menu views."""
    expected = {"lit", "keep", "restored_power"}
    if depletion:
        if air or log["version"] < 138:
            raise ValueError("Depletion is a ground check on 1.38 or later")
        expected = set(DEPLETION_VIEWS)
    elif not air:
        expected.update(("targets", "local_up", "both_out", "off"))
        if log["version"] >= 138:
            expected.update(("menu", "failure", "recovered"))
    captures = log["captures"]
    if expected != set(captures):
        raise ValueError(f"Unexpected standby capture set: {sorted(expected ^ set(captures))}")
    for name in sorted(expected):
        path = folder / (name + ".png")
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != captures[name]["sha256"]:
            raise ValueError(f"Missing or changed standby capture: {name}")


def inspect_images(folder, air=False, *, version=VERSION, depletion=False):
    """Check actual glass. A dataref saying 'showing' can still leave both panes black.

    These positions apply to this card's fixed camera and the harness field of view.
    All bounds are relative to screen width around the view centre.
    """
    import numpy as np
    from PIL import Image
    errors, levels = [], {}
    labels = ("lit", "keep", "restored_power") if air else (
        "lit", "local_up", "both_out", "keep", "off", "restored_power", "failure", "recovered")
    if depletion:
        if air or version < 138:
            raise ValueError("Depletion is a ground check on 1.38 or later")
        labels = DEPLETION_VIEWS
    elif not air and version < 138:
        labels = labels[:-2]
    for label in labels:
        path = folder / (label + ".png")
        with Image.open(path) as image:
            rgb = np.asarray(image, dtype=np.int16)[:, :, :3]
        h, w, _ = rgb.shape

        def pane(x0, y0, x1, y1):
            left, top = round(w/2 + x0*w), round(h/2 + y0*w)
            right, bottom = round(w/2 + x1*w), round(h/2 + y1*w)
            if not (0 <= top < bottom <= h and 0 <= left < right <= w):
                raise ValueError("Standby panel outside the test camera")
            return rgb[top:bottom, left:right]

        left = pane(-.246, -.081, -.033, .081)
        right = pane(.033, -.081, .246, .081)
        bright = [float((r.max(axis=2) > 50).mean()) for r in (left, right)]
        levels[label] = dict(attitude=bright[0], instruments=bright[1])
        if label == "off":
            if max(bright) > .012:
                errors.append("Standby glass remained lit after OFF")
        elif label == "failure":
            for pixels in (left, right):
                red = (pixels[:,:,0] > 90) & (pixels[:,:,1] < pixels[:,:,0] * .4)
                if not .018 < red.mean() < .2:
                    errors.append("Missing red failure cross")
        elif bright[0] < (.04 if label == "both_out" else .6) or bright[1] < .025:
            errors.append(f"{label} missing visible standby data")
        if label == "keep":
            icon = pane(-.060, -.087, -.026, -.058)
            green = (icon[:,:,1] > 65) & (icon[:,:,1] > icon[:,:,0]*1.35) & (icon[:,:,1] > icon[:,:,2]*1.35)
            levels[label]["battery_icon"] = float(green.mean())
            if green.mean() < .015:
                errors.append("No green internal-battery icon")
    return errors, levels


class Card(e.Card):
    def read(self, label, delay=1.5):
        state = super().read(label, delay)
        values = self.api.get_batch(self.extra.values())
        state.update({k: values[path] for k, path in self.extra.items()})
        print(f"{state['mode']} BARO {state['pilot']:.3f} / {state['local']:.3f}"
              f" ALT {state['primary']:.1f} / {state['alt']:.1f}", flush=True)
        return state

    def shot(self, name):
        if self.args.shots:
            self.verify()
            capture.screenshot(self.api, self.args.shots / "Output" / "screenshots", self.args.out,
                               name, self.log, paused=False)

    def exercise(self):
        self.read("initial", 3)
        self.send(e.BAT + "1_on", e.BAT + "2_on", "sim/systems/avionics_on")
        self.read("lit", 7)
        self.shot("lit")
        if self.args.shots:
            self.api.set_dataref(SPOTS, 1)
            time.sleep(.6)
            try:
                self.shot("targets")
            finally:
                self.api.set_dataref(SPOTS, 0)
        for name, direction in (("local_up", "up"), ("local_down", "down"), ("differ", "up")):
            self.send((RIGHT if direction == "up" else LEFT) if self.args.version >= 138
                      else BARO + "stby_" + direction)
            self.read(name, .85)
            if name == "local_up":
                self.shot(name)
        self.send(BARO + "down")
        self.read("primary_down")
        self.send(BARO + "up")
        self.read("primary_restored")
        self.send(e.BAT + "1_off", e.BAT + "2_off", "sim/systems/avionics_off")
        self.read("both_out", 2)
        self.shot("both_out")
        if self.args.version >= 138:
            self.send(LEFT)
            self.read("choose", .5)
            self.send(PUSH)
        else:
            self.send(t.MOD + "standby_keep_on")
        self.read("keep")
        self.shot("keep")
        if self.args.version >= 138:
            self.send(RIGHT)
            self.read("backup_up", .85)
            self.send(LEFT)
            self.api.command(PUSH, 2.7)
            self.read("menu", 3.3)
            self.shot("menu")
            self.send(LEFT)
            self.read("power_choice", .5)
            self.send(PUSH)
        else:
            self.send(t.MOD + "standby_power_off")
        self.read("off")
        self.shot("off")
        self.send(e.BAT + "1_on", e.BAT + "2_on")
        self.read("restored_power", 7)
        self.shot("restored_power")
        if self.args.version >= 138:
            self.send(t.MOD + "standby_fail")
            self.read("failure", .85)
            self.shot("failure")
            self.send(t.MOD + "standby_fail")
            self.read("recovered", .85)
            self.shot("recovered")
        self.log["errors"] += judge(self.samples)
        if self.args.shots:
            check_captures(self.args.out, self.log)
            errors, self.log["glass"] = inspect_images(self.args.out, version=self.args.version)
            self.log["errors"] += errors


def camera(api, log):
    for k, v, origin in zip(HEAD[:3], CAMERA, EYE):
        api.set_dataref(k, log["before"][k] + v - origin)
    for k, v in zip(HEAD[3:], (0., -14.84, 0.)):
        api.set_dataref(k, v)
    time.sleep(.6)
    log["camera"] = api.get_batch(HEAD)


def run(api, args, log):
    args.engine = args.baseline = False
    log["request"] = e.scene(args.acf, False)
    t.load(api, args, log)
    c = Card(api, args, log)
    c.extra = REFS | (SCREEN if args.version >= 138 else {})
    log["sample_refs"] = e.REFS | c.extra
    c.verify()
    api.require_datarefs([*e.REFS.values(), *c.extra.values(), *HEAD, SPOTS])
    if api.get_scalar(t.MOD + "version") != args.version:
        raise RuntimeError("Trial version mismatch")
    before = log["before"] = api.get_batch([*HEAD, SPOTS, REFS["pilot"], REFS["local"]])
    t.pause(api, False, 120)
    try:
        if args.shots:
            camera(api, log)
        c.exercise()
    finally:
        try:
            c.verify()
            if args.shots:
                for k in (*HEAD, SPOTS):
                    api.set_dataref(k, before[k])
            api.set_dataref(REFS["pilot"], before[REFS["pilot"]])
            time.sleep(.5)
            api.set_dataref(REFS["local"], before[REFS["local"]])
            time.sleep(.5)
            restored = log["after"] = api.get_batch(before.keys())
            for k, v in before.items():
                if abs(restored[k] - v) > .001:
                    log["errors"].append("Restore " + k)
        finally:
            e.restore(c)
    log["errors"] += log["restore_errors"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--shots", type=Path, help="Simulator root")
    p.add_argument("--air", action="store_true", help="Both standby feeds in level cruise")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if not args.acf.startswith("Aircraft/SR20 G6 Field Trials/") or ".." in args.acf:
        p.error("Use a separate test aircraft")
    if args.air and args.version < 138:
        p.error("Airborne glass test requires 1.38+")
    args.out.mkdir(parents=True)
    log = dict(errors=[], captures={}, version=args.version, sample_refs=e.REFS | REFS,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
            if args.air:
                from standby_flight import exercise
                exercise(api, args, log)
            else:
                run(api, args, log)
        log["status"] = "miss" if log["errors"] else "pass_pending_image_and_log_review"
    except Exception as exc:
        log.update(status="rejected", error=repr(exc))
        raise
    finally:
        (args.out / "standby.json").write_text(json.dumps(log, indent=1), encoding="utf8", newline="\n")
        print(log["status"], log["errors"], flush=True)
    return 2 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
