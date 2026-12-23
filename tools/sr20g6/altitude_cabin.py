"""Repeat the level static-source trial with verified cabin control positions.

Diagnostic only. Keep the original flight pilot and the independent scoring
checks. No barometer, pressure, altitude or instrument value is written.
"""
import argparse
import json
from pathlib import Path
import sys
import time

import altitude_source as alt
import climate_card as cc
import trial as t

REFS = {**alt.REFS, **cc.PANEL}
PROFILES = {
    "heated": dict(fan=3, mix=1, request=0, cabin_blower=3, hot_air_ratio=1, cabin_outlet=2,
                   cabin_defrost_open=1, cabin_floor_open=1),
    "ram": dict(fan=0, mix=0, request=0, cabin_blower=0, hot_air_ratio=0, cabin_outlet=0,
                cabin_defrost_open=0, cabin_floor_open=0),
}
COMMON = dict(cabin_ac=0, cabin_controller=1, cabin_recirc=0, cabin_recirc_available=0)


def hashes():
    return cc.hashes() | {Path(__file__).name: cc.view.checksum(Path(__file__))}


def fly(api, log, args):
    control = cc.Panel(api, args, log)
    expected = PROFILES[args.ventilation] | COMMON
    time.sleep(.65)
    control.save()
    try:
        control.cool(0)
        control.speed(expected["fan"])
        control.temperature(expected["mix"])
        control.send(cc.ACT[expected["cabin_outlet"]])
        log["selected"] = cc.read(api, cc.PANEL)
        cc.match(log["selected"], expected, "selected")
        alt.fly(api, log, args)
    finally:
        control.verify()
        control.restore()


def score(log):
    report = alt.score(log)
    which = log["args"]["ventilation"]
    if (which not in PROFILES or not cc.valid(log["acf"]) or log["version"] != 138
            or log["panel_hashes"] != hashes()
            or any(log["sample_refs"].get(k) != v for k, v in REFS.items())
            or any(set(log[k]) != cc.PANEL.keys() for k in ("panel_before", "selected", "panel_after"))):
        raise ValueError("Unexpected ventilation comparison")
    cc.panel_check(log["panel_before"])
    cc.match(log["panel_after"], log["panel_before"], "panel restoration")
    expected = PROFILES[which] | COMMON
    cc.match(log["selected"], expected, "selected")
    for row in log["trace"]:
        cc.match(row, expected, row["phase"])
    # The controls can be observed. Pressure at the alternate port and
    # distributed ventilation rates are not independently instrumented.
    return dict(report, control_profile=which, cabin_controls_verified=True)


def main():
    if sys.argv[1:2] == ["review"]:
        for path in map(Path, sys.argv[2:]):
            log = json.loads(path.read_bytes())
            result = score(log)
            if result != log["result"]:
                raise ValueError("Altitude comparison changed on replay")
            print(path, result["control_profile"], result["cycles"])
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, choices=(138,), required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--weight", type=int, choices=(2600, 3150), required=True)
    p.add_argument("--cg", choices=("fwd", "aft"), required=True)
    p.add_argument("--ventilation", choices=PROFILES, required=True)
    a = p.parse_args()
    if not cc.valid(a.acf):
        p.error("Use a separate cabin trial")
    vars(a).update(alt.ac.FIXED)
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[],
               sample_refs=REFS, request=alt.sm.request(a), status="incomplete",
               sources=alt.sources(), panel_hashes=hashes())
    a.out.mkdir(parents=True)
    with (a.out/"altitude-cabin.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=15, workers=18) as api:
                alt.m.run(api, a, log, exercise=fly)
            log["result"] = score(log)
            print("Altitude comparison with observed cabin controls", a.ventilation, flush=True)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
