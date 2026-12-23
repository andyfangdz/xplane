"""Observe GFC 700 initialization from cold at Caldwell, without starting.

This is a separate disposable trial flight. The only simulated switches
used are BAT 1, BAT 2, AVIONICS and the pilot display popup. Restore dark
and paused. Use no air-start, hardware input or servo demand.
"""

import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_ground as g
from backup_card import require
import capture
import electrical_card as supply
import pft_card as pft
from sensor_labels import frame_at
import trial as t

BAT = supply.BAT
AV = "sim/systems/avionics_"
PANEL = g.b.d.PFD
REFS = {
    **{
        k: supply.REFS[k]
        for k in (
            "paused",
            "running",
            "speed",
            "battery",
            "avionics",
            "m1_volts",
            "m2_volts",
            "ess_volts",
            "version",
            "enabled",
            "active",
            "electrics_ready",
            "aircraft_match",
        )
    },
    **{
        k: v
        for k, v in g.REFS.items()
        if k.startswith("lamp_")
        or k
        in (
            "servos",
            "flight_director_mode",
            "ap_lamp",
            "afcs_faults",
            "ap_disc_events",
            "spin",
            "gyro_flag",
            "cb_ap_servos_amps",
            "cb_keypads_amps",
            "autopilot_has_power",
            "breakers_open",
            "keypads_powered",
        )
    },
    **pft.EXTRA,
    "seconds": t.REFS["time"],
    "contact": "sim/flightmodel2/gear/on_ground",
    "backup": "sim/cockpit2/EFIS/G1000_reversionary_mode",
    "audio": t.MOD + "audio_powered",
    "alignment": t.MOD + "sensor_compare",
    "pfd": supply.NATIVE["fail_pfd"],
    "brightness_raw": g.BRIGHTNESS,
}


def assess(log, folder):
    def check(s):
        return (
            s["battery"] == [1, 1]
            and s["avionics"]
            and min(s["m1_volts"], s["ess_volts"]) > 21
            and s["keypads_powered"]
            and s["autopilot_has_power"]
            and not s["afcs_faults"]
        )

    rows = log["trace"]
    dark = rows[0]
    phases = {k: [r for r in rows if r["label"] == k] for k in ("dark", "essential", "both")}
    require(all(len(part) > 2 for part in phases.values()), "Insufficient cold power samples")
    standby = phases["essential"][-1]
    require(
        all(
            not r["running"][0]
            and r["contact"][:3] == [1, 1, 1]
            and r["speed"] < 0.25
            and not r["breakers_open"]
            for r in rows
        ),
        "Not parked and cold throughout",
    )
    for name, batteries in (("dark", [0, 0]), ("essential", [0, 1]), ("both", [1, 1])):
        require(
            all(
                r["battery"] == batteries
                and not r["avionics"]
                and not r["autopilot_has_power"]
                and not r["state"]
                for r in phases[name]
            ),
            "Unexpected supply state during " + name,
        )
    stable = rows[-1]
    require(max(dark["m1_volts"], dark["ess_volts"]) < 1 and not dark["state"], "Initially powered")
    require(
        standby["m1_volts"] < 1
        and standby["ess_volts"] > 21
        and not standby["state"]
        and not standby["keypads_powered"],
        "Unexpected operation on BAT 2 alone",
    )
    require(
        check(stable) and stable["passes"] == 1 and stable["failures"] == 0 and stable["state"] == 4,
        "Incomplete power-up",
    )
    require(
        not any(r["ap_disc_events"] or r["servos"] or r["flight_director_mode"] for r in rows),
        "Unexpected engagement",
    )
    require(
        any(r["state"] == 2 and r["spin"][0] > 0.965 and not r["gyro_flag"][0] for r in rows),
        "No aligned white test",
    )
    require(stable["alerts"] == 1, "Missing completion alert")
    require(set(log["captures"]) == {"alignment", "checking", "ready"}, "Incomplete set of displays")
    for key, state, mark in (("alignment", 1, "AFCS"), ("checking", 2, "checking"), ("ready", 4, "clear")):
        item = log["captures"][key]
        image = frame_at(folder, log, key)
        measured = pft.classify(image, False)
        require(
            measured["result"] == mark
            and measured == item["mark"]
            and item["before"]["state"] == item["after"]["state"] == state,
            "Wrong display or transition during " + key,
        )
    off = log["restored"]
    require(
        not off["avionics"]
        and off["battery"] == [0, 0]
        and not off["running"][0]
        and max(off["m1_volts"], off["ess_volts"]) < 1
        and off["state"] == 0,
        "Failed shutdown",
    )
    return pft.timeline(rows)


def run(api, args, log):
    t.load(api, args, log)
    card = supply.Card(api, args, log)
    card.verify()
    api.require_datarefs(REFS.values())
    switches = [
        AV + "on",
        AV + "off",
        PANEL,
        capture.SHOT,
        *(BAT + str(i) + "_" + k for i in (1, 2) for k in ("on", "off")),
    ]
    require(not set(switches).difference(api.commands), "Cold controls unavailable")

    def read(label):
        vals = api.get_batch(REFS.values())
        s = {k: vals[r] for k, r in REFS.items()}
        s.update(
            label=label,
            brightness=s.pop("brightness_raw")[4],
            battery=s["battery"][:2],
            spin=s["spin"][:2],
            gyro_flag=s["gyro_flag"][:2],
        )
        require(
            s["version"] == args.version
            and s["aircraft_match"]
            and s["enabled"]
            and s["active"]
            and s["electrics_ready"]
            and not s["breakers_open"]
            and not s["paused"]
            and not s["running"][0]
            and not s["servos"]
            and s["speed"] < 0.25
            and s["contact"][:3] == [1, 1, 1],
            label + " lost cold conditions",
        )
        rows = log["trace"]
        if not rows or rows[-1]["state"] != s["state"] or rows[-1]["label"] != label:
            print(
                label,
                round(s["seconds"], 2),
                s["battery"],
                s["avionics"],
                "AP power",
                s["autopilot_has_power"],
                "PFT",
                s["state"],
                "spin",
                s["spin"],
                flush=True,
            )
        rows.append(s)
        return s

    def hold(name, seconds):
        start = s = read(name)
        deadline = time.monotonic() + 5 + 3 * seconds
        while s["seconds"] - start["seconds"] < seconds:
            require(time.monotonic() < deadline, "Cold test stalled")
            time.sleep(0.07)
            s = read(name)

    def picture(name, prior):
        capture.screenshot(api, args.xplane / "Output" / "screenshots", args.out, name, log, paused=False)
        after = read("display")
        mark = pft.classify(frame_at(args.out, log, name), False)
        log["captures"][name].update(before=prior, after=after, mark=mark)
        print(name, mark, flush=True)

    t.pause(api, False, 60)
    try:
        time.sleep(3)
        card.send(AV + "off", BAT + "1_off", BAT + "2_off")
        time.sleep(1.0)
        hold("dark", 1.5)
        card.send(BAT + "2_on")
        hold("essential", 4)
        card.send(PANEL)
        try:
            card.send(BAT + "1_on")
            hold("both", 2.0)
            card.send(AV + "on")
            end = time.monotonic() + 100
            while time.monotonic() < end:
                s = read("startup")
                if s["state"] == 1 and "alignment" not in log["captures"]:
                    picture("alignment", s)
                if s["state"] == 2 and s["age"] > 2.5 and "checking" not in log["captures"]:
                    picture("checking", s)
                if s["state"] in (4, 5):
                    hold("settled", 1.1)
                    picture("ready", read("complete"))
                    break
                time.sleep(0.04)
            else:
                raise TimeoutError("No end of AFCS check")
        finally:
            card.send(PANEL)
    finally:
        try:
            card.send(AV + "off", BAT + "1_off", BAT + "2_off")
            time.sleep(1.4)
            rest = log["restored"] = read("restored")
            log["trace"].pop()
            require(
                not rest["avionics"]
                and rest["battery"] == [0, 0]
                and rest["state"] == 0
                and max(rest["m1_volts"], rest["ess_volts"]) < 1,
                "Failed to restore dark",
            )
        finally:
            t.pause(api, True, 10)
    if args.verify:
        log["timing"] = assess(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true")
    p.set_defaults(baseline=False, engine=False)
    args = p.parse_args()
    if (
        not t.field_trial(args.acf, 139)
        or args.version != 139
    ):
        p.error("Use a dedicated 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(
        version=args.version,
        acf=args.acf,
        request=supply.scene(args.acf, False),
        status="incomplete",
        trace=[],
        captures={},
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    with (args.out / "cold.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=90) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
