"""Every breaker pulled in turn, and the MD302 standby through power loss.

Loads its own cold flight on KCDW runway 22 (electrical_card's scene), puts
both batteries and the avionics on, then pulls each of the 47 panel
breakers by its sr20g6/field/cb_<key> command, records which X-Plane
failure flags and plugin datarefs changed, and resets it. Then it takes the
standby attitude module through aircraft power loss (both STDBY ATTD
breakers out), the ground auto-off countdown, keep-on, a shortened battery
(standby_capacity_min, a test input) running flat, its own failure, and
the G1000 air-data and attitude failures it must ignore. Ends paused with
the switches off. See electrics.md for the table it checks.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import breaker_panel
import electrical_card as ec
import trial as t
from release import VERSION

FAIL = "sim/operation/failures/"
FLAGS = ("adc_comp adc_comp_2 auto_servos batter0 batter1 clights com1 com2 dme ele_fuepmp0 esys esys2 esys3 "
         "FF_ind0 flap_act fuepmp0 g_arthorz g_arthorz_2 g_fuel g_gea g_gia1 g_gia2 g_mfd g_pfd genera0 genera1 "
         "HVAC ice_pitot_heat1 lites_ins lites_land lites_nav lites_strobe marker otto stall_warn "
         "startr0 trim_ail trim_elv xpndr ss_ahz ss_alt ss_asi").split()
EQUIPMENT = ("conv_lights cabin_fan mfd_fan pfd_fan evs usb ice_light keypads audio datalink "
             "traffic").split()
STANDBY = ("mode showing failed on_battery charge_pct low_battery countdown_s "
           "capacity_min").split()
FIELD = (["pfd_fan_fail", "mfd_fan_fail", "electrics_ready", "breakers_open"]
         + [f"{k}_powered" for k in EQUIPMENT] + [f"standby_{k}" for k in STANDBY])
REFS = {**{f: FAIL + "rel_" + f for f in FLAGS}, **{f: t.MOD + f for f in FIELD},
        "paused": t.PAUSED, "speed": t.POS + "groundspeed"}
BAT = "sim/electrical/battery_"
# What each newly wired breaker must do (electrics.md). Keys of REFS.
EXPECT = {
    "flaps": {"flap_act": 6},
    "cabin_lights": {"lites_ins": 6, "clights": 6},
    "ac_cond": {"HVAC": 6}, "ac_compr": {"HVAC": 6}, "cabin_fan": {"HVAC": 6, "cabin_fan_powered": 0},
    "cabin_air": {"HVAC": 6},
    "keypads": {"otto": 6, "keypads_powered": 0},
    "audio": {"marker": 6, "audio_powered": 0},
    "fan1": {"mfd_fan_fail": 1, "mfd_fan_powered": 0},
    "fan2": {"pfd_fan_fail": 1, "pfd_fan_powered": 0},
    "stby_a": {"standby_showing": 1, "ss_ahz": 0},
    "stby_b": {"standby_showing": 1, "ss_ahz": 0},
}


class Card(ec.Card):
    def read(self, label, delay=1.5):
        time.sleep(delay)
        raw = self.api.get_batch(REFS.values())
        s = {k: raw[ref] for k, ref in REFS.items()}
        s["wall_s"] = round(time.monotonic() - self.start, 2)
        self.samples[label] = s
        if s["paused"] or not s["electrics_ready"] or s["speed"] > .5:
            raise RuntimeError(f"{label}: not a stationary running Field session")
        return s


def changed(before, after):
    return {k: after[k] for k in REFS if k not in ("paused", "speed") and after[k] != before[k]
            and not k.startswith("standby_charge") and not k.startswith("standby_countdown")}


def breakers(c, errors):
    base = c.read("powered", 3)
    shot(c, "powered")
    table = c.log["breakers"] = {}
    for key, label, *_ in breaker_panel.layout():
        c.send(t.MOD + "cb_" + key)
        pulled = c.read(f"{key}_pulled", 1.2)
        if key == "cabin_lights":
            shot(c, "cabin_lights_pulled")
        diff = changed(base, pulled)
        diff.pop("breakers_open", None)
        table[key] = dict(label=label, changed=diff)
        print(f"{label:20s}", diff, flush=True)
        expected = EXPECT.get(key, {})
        if c.args.version >= 139 and key in ("adahrs1", "adahrs2"):
            expected = {k+suffix: (6 if key == source else 0) for k in ("adc_comp", "g_arthorz")
                        for suffix, source in (("", "adahrs1"), ("_2", "adahrs2"))}
        for ref, want in expected.items():
            if pulled[ref] != want:
                errors.append(f"{label}: {ref} {pulled[ref]} not {want}")
        c.send(t.MOD + "cb_reset")
        back = c.read(f"{key}_reset", 1.2)
        left = {k: v for k, v in changed(base, back).items() if not k.startswith("standby")}
        if left:
            errors.append(f"{label}: reset left {left}")
        # The standby restarts after its own breakers; let it finish.
        if key in ("stby_a", "stby_b") or back["standby_mode"] != 2:
            time.sleep(6)


def shot(c, label):
    """A picture of the cockpit; a failed picture never fails the card."""
    import capture
    c.log.setdefault("captures", {})
    try:
        capture.screenshot(c.api, c.args.xplane / "Output" / "screenshots", c.args.out, label,
                           c.log, paused=False)
    except Exception as exc:
        c.log.setdefault("shot_errors", []).append(f"{label}: {exc!r}")


def standby(c, errors, *, close=False):
    def need(label, s, **want):
        for name, value in want.items():
            if s["standby_" + name] != value if name in STANDBY else s[name] != value:
                errors.append(f"standby {label}: {name} {s.get('standby_' + name, s.get(name))} not {value}")

    s = c.read("stby_base", 1)
    need("base", s, mode=2, showing=1)
    if close:
        shot(c, "lit")
    c.send(t.MOD + "cb_stby_a", t.MOD + "cb_stby_b")
    s = c.read("stby_unpowered", 2)
    need("unpowered", s, mode=4, showing=1, on_battery=1, ss_ahz=0)
    first = s["standby_countdown_s"]
    s = c.read("stby_counting", 5)
    if not first - 7 < s["standby_countdown_s"] < first - 3:
        errors.append(f"standby countdown {first} -> {s['standby_countdown_s']}")
    if close:
        shot(c, "both_out")
    c.send(t.MOD + "standby_keep_on")
    s = c.read("stby_keep_on", 1.5)
    need("keep on", s, mode=3, showing=1)
    shot(c, "keep" if close else "standby_on_battery")
    # Test input: a one-minute battery, already partly used by the countdown.
    c.api.set_dataref(t.MOD + "standby_capacity_min", 1)
    deadline = time.monotonic() + 90
    history = c.log["discharge"] = []
    while True:
        s = c.read("stby_draining", 5)
        history.append(s)
        if s["standby_mode"] == 0 or time.monotonic() > deadline:
            break
    need("flat", s, mode=0, showing=0, ss_ahz=6, ss_alt=6, ss_asi=6)
    shot(c, "off" if close else "standby_flat")
    c.log["stby_flat_s"] = s["wall_s"] - c.samples["stby_keep_on"]["wall_s"]
    c.api.set_dataref(t.MOD + "standby_capacity_min", 60)
    c.send(t.MOD + "cb_stby_a", t.MOD + "cb_stby_b")
    s = c.read("stby_repowered", 1)
    need("repowered", s, mode=1, showing=0)
    s = c.read("stby_aligned", 6)
    need("aligned", s, mode=2, showing=1, ss_ahz=0)
    if close:
        shot(c, "restored_power")
    # Independence from the G1000 air data and attitude sources.
    try:
        for name in ("adc_comp", "g_arthorz"):
            c.api.set_dataref(FAIL + "rel_" + name, 6)
        s = c.read("stby_g1000_failed", 2)
        need("G1000 failed", s, showing=1, ss_ahz=0, ss_alt=0, ss_asi=0)
    finally:
        for name in ("adc_comp", "g_arthorz"):
            c.api.set_dataref(FAIL + "rel_" + name, 0)
    c.send(t.MOD + "standby_fail")
    s = c.read("stby_own_failure", 1.5)
    need("own failure", s, failed=1, showing=0, ss_ahz=6)
    if close:
        shot(c, "failure")
    c.send(t.MOD + "cb_reset")
    s = c.read("stby_cleared", 7)
    need("cleared", s, failed=0, showing=1, ss_ahz=0)
    if close:
        shot(c, "recovered")


def check_discharge(log):
    """Require a continuous discharge with both panel feeds open, then a cold restart."""
    rows = log["discharge"]
    s = log["samples"]
    if (len(rows) < 3 or rows[-1] != s["stby_draining"]
            or s["stby_base"]["standby_capacity_min"] != 60
            or s["stby_keep_on"]["standby_mode"] != 3
            or s["stby_repowered"]["standby_mode"] != 1 or s["stby_aligned"]["standby_mode"] != 2
            or s["stby_cleared"]["standby_capacity_min"] != 60):
        raise ValueError("Missing battery or restart transition")
    prev = s["stby_keep_on"]
    for i, r in enumerate(rows):
        flat = i == len(rows)-1
        if (not prev["wall_s"] < r["wall_s"] or r["standby_capacity_min"] != 1
                or not 0 <= r["standby_charge_pct"] < prev["standby_charge_pct"] <= 100
                or (r["standby_charge_pct"] == 0) != flat or r["breakers_open"] != 2
                or r["standby_mode"] != (0 if flat else 3) or r["standby_showing"] != int(not flat)
                or (not flat and r["standby_on_battery"] != 1)):
            raise ValueError("Unexpected discharge state")
        prev = r


def close_up(c, errors):
    import standby_card as sc
    c.verify()
    log = c.log
    refs = [*sc.HEAD, sc.SPOTS]
    c.api.require_datarefs(refs)
    before = log["before"] = c.api.get_batch(refs)
    try:
        c.api.set_dataref(sc.SPOTS, 0)
        sc.camera(c.api, log)
        standby(c, errors, close=True)
    finally:
        c.verify()
        for ref in refs:
            c.api.set_dataref(ref, before[ref])
        time.sleep(.5)
        after = log["after"] = c.api.get_batch(refs)
        for ref in refs:
            if not abs(after[ref]-before[ref]) <= .001:
                errors.append("Restore "+ref)
    check_discharge(log)
    sc.check_captures(c.args.out, log, depletion=True)
    failures, log["glass"] = sc.inspect_images(c.args.out, version=c.args.version, depletion=True)
    errors.extend(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    parser.add_argument("--standby-close", action="store_true",
                        help="Run only the battery and failure checks with the fixed standby camera")
    args = parser.parse_args()
    if args.standby_close and (args.version < 138 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
                               or ".." in args.acf):
        parser.error("Use a separate 1.38 or later trial for the close-up")
    args.engine = args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", request=ec.scene(args.acf, False), errors=[], samples={}, captures={},
               version=args.version, standby_close=args.standby_close,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    errors = []
    try:
        with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
            t.load(api, args, log)
            card = Card(api, args, log)
            card.verify()
            api.require_datarefs(REFS.values())
            t.pause(api, False, 120)
            try:
                time.sleep(3)
                card.send(BAT + "1_on", BAT + "2_on", "sim/systems/avionics_on")
                time.sleep(6)
                if args.standby_close:
                    close_up(card, errors)
                else:
                    breakers(card, errors)
                    standby(card, errors)
            finally:
                try:
                    api.set_dataref(t.MOD + "standby_capacity_min", 60)
                    card.send(t.MOD + "cb_reset", "sim/systems/avionics_off", BAT + "1_off", BAT + "2_off")
                finally:
                    t.pause(api, True, 10)
            log["errors"] = errors
            log["status"] = "fail" if errors else "pass"
    except Exception as exc:
        log["exception"] = repr(exc)
        raise
    finally:
        (args.out / "breakers.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
        for line in log["errors"]:
            print("FAIL", line)
        print(log["status"], args.out)
    return 1 if log["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
