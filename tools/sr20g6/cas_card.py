"""Crew alerting drill in a dedicated Field session. See cas.md.

Loads its own flight on KCDW runway 22 with the engine idling and the parking
brake set, then makes messages through real causes: two breakers pulled,
fuel quantities set for an imbalance and then low fuel, the ALT 2 breaker pulled,
and finally the engine stopped for the oil pressure
warning. The flap overspeed is a practice fault; START ENGAGED is proved in the
headless host (the Web API holds a command for at most a few seconds). Each step checks the text,
level, order, acknowledgement and the chime count, and pictures of the pilot
display show the message window and the Alerts window in normal and reversionary
mode and beside one of the simulator's own windows. One press of the softkey
must acknowledge and open the Alerts window, the next close it. Pass --acf for a
trial copy. Ends running with the engine stopped; the breakers, fuel and displays restored.

Hidden sessions run without sound: the chime count is the plugin's own
(started and accepted by the simulator), not something anyone heard.
"""
import argparse
import base64
import json
from pathlib import Path
import time

import capture
import takeoff as ground
import trial as t
from release import VERSION

# The message table of crates/sr20g6-core/src/cas.rs, in order. A unit test
# keeps the two in step.
NAMES = [
    "OIL PRESS", "OIL TEMP", "CHT", "RPM", "FUEL LOW LEFT", "FUEL LOW RIGHT", "FUEL LOW TOTAL",
    "FUEL IMBALANCE", "M BUS 1", "M BUS 2", "ESS BUS", "CO LVL HIGH", "STALL", "SPIN SPIN SPIN",
    "BRAKE TEMP", "START ENGAGED", "BATT 1", "ALT 1", "ALT 2", "AVIONICS OFF", "PITOT HEAT FAIL",
    "PITOT HEAT REQD", "FLAPS OVERSPEED", "TAKEOFF FLAPS", "STALL WARN FAIL", "PARK BRAKE",
    "PFD FAN FAIL", "MFD FAN FAIL", "FLAPS CLIMB", "AP MISCOMPARE", "ALTITUDE SEL",
    "NO ADC MODES", "AP/PFD DIF ADC", "AP/PFD DIF AHRS", "ROL MODE", "HDG MODE", "COURSE SEL",
]
WARNING, CAUTION, ADVISORY = 3, 2, 1
LINES = 12
PFD = "sim/GPS/g1000n1_popup"
BACKUP = "sim/GPS/G1000_display_reversion"
SOFTKEY = "sim/GPS/g1000n1_softkey12"
NEAREST = "sim/GPS/g1000n1_softkey11"
KNOB = "sim/GPS/g1000n1_fms_inner_up"
KG_PER_GAL = 6.0 * 0.45359237
FIELD = ("version enabled active electrics_ready cas_warnings cas_cautions cas_advisories cas_unacked "
         "cas_softkey cas_window cas_cursor cas_chimes cas_played cas_draws cas_practice").split()
REFS = {
    "paused": t.PAUSED, "running": t.REFS["running"], "speed": t.POS + "groundspeed",
    "fuel": "sim/flightmodel/weight/m_fuel",
    "backup": "sim/cockpit2/EFIS/G1000_reversionary_mode",
    "overlay": "sim/cockpit/g1000/g1000_n1_overlay",
    **{name: t.MOD + name for name in FIELD},
    **{f"line_{i}": t.MOD + f"cas_line_{i}" for i in range(LINES)},
}
COMMANDS = [PFD, BACKUP, SOFTKEY, NEAREST, KNOB, capture.SHOT, t.MOD + "cas_ack",
            *(t.MOD + n for n in ("cb_fan2", "cb_stall", "cb_alt2", "cb_reset"))]


def decode(code):
    """A published line: (text, level, acknowledged), or None when empty."""
    n = int(round(code))
    if n <= 0:
        return None
    acked, n = n >= 1000, n % 1000
    level, number = divmod(n, 100)
    if not 1 <= number <= len(NAMES) or level not in (1, 2, 3):
        raise ValueError(f"bad line code {code}")
    return NAMES[number - 1], level, acked


def lines(s):
    return [d for d in (decode(s[f"line_{i}"]) for i in range(LINES)) if d]


def order_errors(shown):
    """The window's order: new messages above seen ones, each part by level."""
    errors = []
    seen = [acked for _, _, acked in shown]
    if seen != sorted(seen):
        errors.append("acknowledged message above a new one")
    for part in (False, True):
        levels = [level for _, level, acked in shown if acked == part]
        if levels != sorted(levels, reverse=True):
            errors.append(f"levels out of order among {'seen' if part else 'new'} messages")
    return errors


def find(shown, name):
    return next(((level, acked) for text, level, acked in shown if text == name), None)


def number(name):
    return NAMES.index(name) + 1


class Card:
    def __init__(self, api, args, log):
        self.api, self.args, self.log = api, args, log
        self.samples = log["samples"] = {}
        self.errors = log["errors"]

    def verify(self):
        raw = self.api.get_raw("sim/aircraft/view/acf_relative_path")
        path = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
        if path.split(b"\0")[0].decode().replace("\\", "/") != self.args.acf:
            raise RuntimeError("Wrong aircraft. No changes permitted")

    def send(self, *names, hold=.2):
        for name in names:
            self.verify()
            self.api.command(name, hold)
            time.sleep(.3)

    def read(self, label, delay=1.0):
        time.sleep(delay)
        raw = self.api.get_batch(REFS.values())
        s = {k: raw[r][:4] if isinstance(raw[r], list) else raw[r] for k, r in REFS.items()}
        s["lines"] = lines(s)
        self.samples[label] = s
        if s["version"] != self.args.version or not s["enabled"] or not s["active"] or s["paused"]:
            raise RuntimeError(f"{label}: Field Edition {self.args.version} is not running")
        if s["speed"] > .5:
            raise RuntimeError(f"{label}: the aircraft moved")
        print(label, s["lines"], "chimes", s["cas_chimes"], "softkey", s["cas_softkey"], flush=True)
        self.errors.extend(f"{label}: {e}" for e in order_errors(s["lines"]))
        return s

    def need(self, label, ok, what):
        if not ok:
            self.errors.append(f"{label}: {what}")

    def expect(self, label, s, name, level, new=True):
        got = find(s["lines"], name)
        self.need(label, got == (level, not new), f"{name} expected {(level, not new)}, got {got}")

    def window(self, label, s, ours, simulator):
        got = s["cas_window"], s["overlay"]
        self.need(label, got == (ours, simulator),
                  f"Alerts window and the simulator's: {got}, expected {(ours, simulator)}")

    def ack_all(self, label):
        """Acknowledge everything, which leaves the Alerts window open, then close it."""
        pressed = False
        for _ in range(4):
            if not self.api.get_scalar(t.MOD + "cas_unacked"):
                break
            self.send(t.MOD + "cas_ack")
            pressed = True
        s = self.read(label, .5)
        self.need(label, s["cas_unacked"] == 0 and s["cas_softkey"] == 0, "acknowledge left new messages")
        if pressed:
            self.window(label, s, 1, 1)
        if s["cas_window"]:
            self.send(t.MOD + "cas_ack")
            self.window(label, self.read(label + "_closed", .5), 0, 0)
        return s

    def shot(self, label, window=PFD):
        self.send(window)
        try:
            time.sleep(.8)
            capture.screenshot(self.api, self.args.xplane / "Output" / "screenshots", self.args.out,
                               label, self.log, paused=False)
        finally:
            self.send(window)

    def fuel(self, left, right):
        kg = list(self.api.get_raw(REFS["fuel"]))
        kg[0], kg[1] = left * KG_PER_GAL, right * KG_PER_GAL
        self.api.set_dataref(REFS["fuel"], kg)


def drill(c):
    base = c.read("baseline", 4)
    c.log["baseline_lines"] = base["lines"]
    park = find(base["lines"], "PARK BRAKE")
    c.need("baseline", park is not None and park[0] == CAUTION, f"PARK BRAKE with the brake set: {park}")
    s = c.ack_all("acknowledged")
    chimes = s["cas_chimes"]

    # A breaker: advisory, silent, on top of the seen messages.
    c.send(t.MOD + "cb_fan2")
    s = c.read("fan2_open", 1.5)
    c.expect("fan2_open", s, "PFD FAN FAIL", ADVISORY)
    c.need("fan2_open", s["lines"][:1] == [("PFD FAN FAIL", ADVISORY, False)], "new advisory not on top")
    c.need("fan2_open", s["cas_softkey"] == ADVISORY, "softkey does not annunciate ADVISORY")
    c.need("fan2_open", s["cas_chimes"] == chimes, "an advisory chimed")
    c.ack_all("fan2_seen")

    # A caution with one chime.
    c.send(t.MOD + "cb_stall")
    s = c.read("stall_open", 2)
    c.expect("stall_open", s, "STALL WARN FAIL", CAUTION)
    c.need("stall_open", s["cas_softkey"] == CAUTION, "softkey does not annunciate CAUTION")
    c.need("stall_open", s["cas_chimes"] == chimes + 1, f"caution chimes {s['cas_chimes'] - chimes}, expected 1")
    c.shot("pfd_caution")
    # One press of the X1000's own softkey 12 acknowledges and opens the Alerts
    # window over the simulator's; the next closes both.
    c.window("stall_open", s, 0, 0)
    c.send(SOFTKEY)
    s = c.read("softkey_ack", .5)
    c.expect("softkey_ack", s, "STALL WARN FAIL", CAUTION, new=False)
    c.need("softkey_ack", s["cas_unacked"] == 0 and s["cas_softkey"] == 0, "the softkey still flashes")
    c.window("softkey_ack", s, 1, 1)
    c.shot("pfd_first_press")
    c.send(SOFTKEY)
    s = c.read("softkey_close", .5)
    c.window("softkey_close", s, 0, 0)
    c.shot("pfd_second_press")
    chimes = s["cas_chimes"]

    # A warning repeats its chime until acknowledged.
    c.fuel(24, 12)
    s = c.read("imbalance", 3)
    c.expect("imbalance", s, "FUEL IMBALANCE", WARNING)
    c.need("imbalance", s["lines"][:1] == [("FUEL IMBALANCE", WARNING, False)], "new warning not on top")
    c.shot("pfd_warning")
    s = c.read("imbalance_later", 5)
    c.need("imbalance_later", s["cas_chimes"] >= chimes + 3, f"warning chimed {s['cas_chimes'] - chimes} times")
    c.send(t.MOD + "cas_ack")
    s = c.read("imbalance_seen", .5)
    c.expect("imbalance_seen", s, "FUEL IMBALANCE", WARNING, new=False)
    c.window("imbalance_seen", s, 1, 1)
    c.send(t.MOD + "cas_ack")
    chimes = s["cas_chimes"]
    s = c.read("imbalance_quiet", 5)
    c.need("imbalance_quiet", s["cas_chimes"] == chimes, "chime repeated after acknowledgement")

    # Low fuel: three cautions, one chime between them; the imbalance clears.
    c.fuel(5, 4.2)
    s = c.read("low_fuel", 4)
    for name in ("FUEL LOW LEFT", "FUEL LOW RIGHT", "FUEL LOW TOTAL"):
        c.expect("low_fuel", s, name, CAUTION)
    c.need("low_fuel", find(s["lines"], "FUEL IMBALANCE") is None, "imbalance did not clear")
    c.need("low_fuel", 1 <= s["cas_chimes"] - chimes <= 3, f"{s['cas_chimes'] - chimes} chimes for low fuel")
    c.shot("pfd_list")
    chimes = c.ack_all("low_fuel_seen")["cas_chimes"]

    # Alternator 2 breaker pulled: a caution after 20 s, silent on the ground.
    c.send(t.MOD + "cb_alt2")
    s = c.read("alt2_failed", 23)
    c.expect("alt2_failed", s, "ALT 2", CAUTION)
    c.need("alt2_failed", s["cas_chimes"] == chimes, "ALT 2 chimed on the ground")
    c.send(t.MOD + "cb_alt2")
    c.ack_all("alt2_seen")

    # The Alerts window with everything seen: ALERTS opens it and the FMS knob
    # moves its cursor.
    c.send(SOFTKEY)
    s = c.read("window", .5)
    c.window("window", s, 1, 1)
    c.shot("pfd_alerts_window")
    c.send(KNOB, KNOB, KNOB)
    s = c.read("scrolled", .5)
    c.need("scrolled", s["cas_cursor"] == min(3, len(s["lines"]) - 1), f"cursor at {s['cas_cursor']}")
    c.shot("pfd_alerts_scrolled")
    # A practice fault while it is open: the press acknowledges and leaves it open.
    c.api.set_dataref(REFS["cas_practice"], number("FLAPS OVERSPEED"))
    s = c.read("practice", 1)
    c.expect("practice", s, "FLAPS OVERSPEED", CAUTION)
    c.window("practice", s, 1, 1)
    c.send(SOFTKEY)
    s = c.read("practice_seen", .5)
    c.expect("practice_seen", s, "FLAPS OVERSPEED", CAUTION, new=False)
    c.window("practice_seen", s, 1, 1)
    c.api.set_dataref(REFS["cas_practice"], number("FLAPS OVERSPEED"))
    # Another of the simulator's windows takes the place of ours and leaves the
    # messages; a press takes the place back.
    c.send(NEAREST)
    s = c.read("nearest", .5)
    c.window("nearest", s, 0, 3)
    c.shot("pfd_nearest")
    c.send(SOFTKEY)
    c.window("window_back", c.read("window_back", .5), 1, 1)
    c.send(SOFTKEY)
    c.window("window_closed", c.read("window_closed", .5), 0, 0)

    # Reversion: the window stays on the pilot display.
    c.fuel(5, 12)
    c.send(BACKUP)
    try:
        s = c.read("reversion", 3)
        c.need("reversion", s["backup"][:2] == [1, 1], f"reversion {s['backup']}")
        draws = s["cas_draws"]
        c.shot("pfd_reversion")
        c.need("reversion", c.read("reversion_drawn", .5)["cas_draws"] > draws, "window not drawn in reversion")
    finally:
        c.send(BACKUP)

    # Engine stopped: OIL PRESS warning, silent on the ground.
    chimes = c.ack_all("before_stop")["cas_chimes"]
    c.api.set_dataref(t.MIXTURE, 0.)
    deadline = time.monotonic() + 25
    while c.api.get_raw(REFS["running"])[0] and time.monotonic() < deadline:
        time.sleep(.5)
    s = c.read("engine_stopped", 4)
    c.expect("engine_stopped", s, "OIL PRESS", WARNING)
    c.need("engine_stopped", s["cas_chimes"] == chimes, "OIL PRESS chimed on the ground")
    c.shot("pfd_stopped")


def restore(c, fuel):
    errors = c.log["restore_errors"] = []
    for step in (
        lambda: c.api.set_dataref(REFS["fuel"], fuel),
        lambda: c.send(t.MOD + "cb_reset"),
        lambda: c.api.get_scalar(REFS["cas_practice"]) and c.api.set_dataref(
            REFS["cas_practice"], number("FLAPS OVERSPEED")),
        lambda: c.api.get_raw(REFS["backup"])[0] == 1 and c.api.get_raw(REFS["backup"])[1] == 1
        and c.send(BACKUP),
    ):
        try:
            step()
        except Exception as exc:
            errors.append(repr(exc))
    # The next card loads its own flight: leave the simulator running.
    t.pause(c.api, False, 10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    args = parser.parse_args()
    args.baseline = False
    args.out.mkdir(parents=True)
    request = ground.request(args.acf)
    request["data"]["engine_status"]["all_engines"]["running"] = True
    log = dict(status="incomplete", version=args.version, datarefs=REFS, request=request,
               errors=[], captures={}, note="chime counts are the plugin's; no one listened")
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            card.verify()
            api.require_datarefs(REFS.values())
            missing = sorted(set(COMMANDS).difference(api.commands))
            if missing:
                raise RuntimeError(f"Missing commands {missing}")
            api.set_dataref("sim/cockpit2/controls/parking_brake_ratio", 1.)
            api.set_dataref(t.THROTTLE, 0.)
            fuel = list(api.get_raw(REFS["fuel"]))
            t.pause(api, False, 120)
            try:
                drill(card)
            finally:
                restore(card, fuel)
            log["errors"] += log["restore_errors"]
            log["status"] = "fail" if log["errors"] else "pass"
    except Exception as exc:
        log["exception"] = repr(exc)
        raise
    finally:
        (args.out / "cas.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
        for line in log["errors"]:
            print("FAIL", line)
        print(log["status"], args.out)
    return 1 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
