"""G6 audio panel power loss on a fresh, cold, hidden trial.

Observe pilot-side selector positions, never key a microphone, change a
frequency, adjust volume or request a transmission. No physical audio test.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time

import electrical_card as e
from release import VERSION
import trial as t


ACT = "sim/cockpit2/radios/actuators/"
SELECTIONS = dict(mic=ACT+"audio_com_selection",
                  **{k: ACT+"audio_selection_"+k for k in ("com_auto", "com1", "com2", "nav1", "nav2")})
LAMPS = {k: "laminar/sr22/annunciators/audio/"+k for k in ("com1", "com2", "mic1", "mic2", "nav1", "nav2", "mkr_mute")}
RADIO = {k: ACT+k for k in ("com1_power", "com2_power", "com1_frequency_hz", "com2_frequency_hz")}
QUIET = dict(ptt="sim/cockpit/switches/PTT_ATC_or_intercom", tx="sim/atc/user_aircraft_transmitting",
             tx1="sim/atc/com1_tx", tx2="sim/atc/com2_tx")
REFS = {**SELECTIONS, **RADIO, **QUIET,
        **{"lamp_"+k: v for k, v in LAMPS.items()},
        **{k: e.REFS[k] for k in ("paused", "version", "active", "electrics_ready", "speed",
                                  "running", "avionics", "battery", "fail_com1", "electrics_interruptions")},
        "fail_com2": e.FAIL+"rel_com2", "marker": e.FAIL+"rel_marker",
        **{k: t.MOD+k for k in ("audio_powered", "cb_audio_open", "cb_com1_open", "breakers_open")}}
SETUP = dict(mic=7, com_auto=0, com1=0, com2=1, nav1=0, nav2=1)
DIRECT = dict(mic=6, com1=1, com2=0, nav1=0, nav2=0)
# Breaker changes exercise the panel with the radio alive, without the
# transceiver, and with the entire avionics bus switched off.
STEPS = {
    "selected": (1, 0, 0),
    "panel_out": (1, 1, 0),
    "both_out": (1, 1, 1),
    "radio_back": (1, 1, 0),
    "panel_back": (1, 0, 0),
    "avionics_off": (0, 0, 0),
    "avionics_back": (1, 0, 0),
}


def guard(s, version):
    if (s["paused"] or s["version"] != version or not s["active"] or not s["electrics_ready"]
            or s["running"][0] or not 0 <= s["speed"] < .5 or any(s[k] != 0 for k in QUIET)):
        raise ValueError("Requires quiet radios and a stationary, cold, active trial")


def selection(s):
    result = {k: s[k] for k in SELECTIONS}
    if result["mic"] not in (6, 7) or any(result[k] not in (0, 1) for k in result if k != "mic"):
        raise ValueError("Unsupported selector position")
    return result


def review(log):
    samples = log["samples"]
    if list(samples) != ["before", *STEPS, "restored"]:
        raise ValueError("Incomplete audio sequence")
    before = samples["before"]
    errors = []
    for name, s in samples.items():
        guard(s, log["version"])
        if (s["battery"][:2] != [1, 1] or s["electrics_interruptions"] != before["electrics_interruptions"]
                or any(before[k] != s[k] for k in RADIO)):
            raise ValueError(f"{name} changed power, tuning or continuity")
        avx, panel, com1 = STEPS.get(name, (1, 0, 0))
        if ((s["avionics"], s["cb_audio_open"], s["cb_com1_open"]) != (avx, panel, com1)
                or s["breakers_open"] != panel + com1):
            raise ValueError(f"{name} breaker or switch not in the requested position")
        powered = avx and not panel
        if s["audio_powered"] != powered or (avx and s["marker"] != 6*panel):
            errors.append(f"{name} audio power or marker")
        if log["version"] >= 138 and (s["direct"] != int(not powered) or s["blocked"]):
            errors.append(f"{name} pilot selection ownership")
        if s["fail_com1"] != 6*com1 or s["fail_com2"]:
            errors.append(f"{name} radio failure")
        actual = selection(s)
        if name == "selected" and actual != SETUP:
            raise ValueError("COM 2 setup did not take")
        expected = selection(before) if name in ("before", "restored") else SETUP if powered else DIRECT
        if any(actual[k] != v for k, v in expected.items()):
            errors.append(f"{name} pilot selection")
        if not powered and any(s["lamp_"+k] != 0 for k in LAMPS):
            errors.append(f"{name} dark panel lamps")
        if powered and name in ("selected", "panel_back", "avionics_back"):
            if (any(s["lamp_"+k] <= 0 for k in ("mic2", "com2", "nav2"))
                    or any(s["lamp_"+k] != 0 for k in ("mic1", "com1", "nav1"))):
                errors.append(f"{name} powered panel lamps")
    return errors


def run(api, args, log):
    t.load(api, args, log)
    c = e.Card(api, args, log)
    c.verify()
    refs = log["sample_refs"]
    if args.version >= 138:
        refs.update(direct=t.MOD+"audio_direct", blocked=t.MOD+"audio_selection_blocked")
    api.require_datarefs(refs.values())

    def read(name=None, delay=0.):
        time.sleep(delay)
        c.verify()
        raw = api.get_batch(refs.values())
        s = {k: raw[v] for k, v in refs.items()}
        if name:
            c.samples[name] = s
        guard(s, args.version)
        if name:
            print(name, selection(s), s["audio_powered"], s["marker"], s["fail_com1"], flush=True)
        return s

    def set_selection(values):
        if not read()["audio_powered"]:
            raise RuntimeError("Audio panel unavailable")
        for k in SELECTIONS:
            api.set_dataref(SELECTIONS[k], values[k])

    t.pause(api, False, 120)
    before = None
    try:
        time.sleep(3)
        c.send(e.BAT+"1_on", e.BAT+"2_on", "sim/systems/avionics_on")
        s = read("before", 6)
        if (s["breakers_open"] or s["marker"] or s["fail_com1"] or s["fail_com2"]
                or not s["audio_powered"] or s["battery"][:2] != [1, 1]):
            raise ValueError("Expected a powered panel without failures")
        before = selection(s)
        set_selection(SETUP)
        if selection(read("selected", 1.5)) != SETUP:
            raise ValueError("Could not select COM 2 and NAV 2")
        for name, command in (("panel_out", t.MOD+"cb_audio"), ("both_out", t.MOD+"cb_com1"),
                              ("radio_back", t.MOD+"cb_com1"), ("panel_back", t.MOD+"cb_audio"),
                              ("avionics_off", "sim/systems/avionics_off"),
                              ("avionics_back", "sim/systems/avionics_on")):
            read()
            c.send(command)
            read(name, 1.5)
    finally:
        try:
            if before:
                s = read()
                if not s["avionics"]:
                    c.send("sim/systems/avionics_on")
                for key in ("com1", "audio"):
                    if s["cb_"+key+"_open"]:
                        c.send(t.MOD+"cb_"+key)
                time.sleep(1)
                set_selection(before)
                if selection(read("restored", 1.5)) != before:
                    raise RuntimeError("Pilot selector restoration failed")
        finally:
            try:
                c.send("sim/systems/avionics_off", e.BAT+"2_off", e.BAT+"1_off")
            finally:
                t.pause(api, True, 10)


def main():
    if sys.argv[1:2] == ["review"]:
        errors = review(json.loads(Path(sys.argv[2]).read_bytes()))
        print(errors)
        return 2 if errors else 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    args = p.parse_args()
    if (args.version < 137 or not re.fullmatch(
            r"Aircraft/SR20 G6 Field Trials/[a-zA-Z0-9_-]+/SR20_G6\.acf", args.acf)):
        p.error("Select a separate trial")
    args.engine = args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, request=e.scene(args.acf, False),
               sample_refs=REFS.copy())
    with (args.out/"audio.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=90, workers=12) as api:
                run(api, args, log)
            errors = log["errors"] = review(log)
            log["status"] = "miss" if errors else "pass_pending_log_review"
            print(log["status"], errors)
            return 2 if errors else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
