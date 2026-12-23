"""Compare the climate panel and its click spots in sealed SR20 trial copies.

This card loads a fresh, engine-off scene, pauses it on the ground and moves
only the camera and click-spot overlay. It never sends mouse input.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time

from breaker_shot import EYE, HEAD, SPOTS, GROUND
import capture
import electrical_card as e
import trial as t

# Position in cockpit object metres. Look towards the centre of both knobs.
VIEWS = {
    "front": ((.282, 1.564, -.653), (0., -5.85, 0.), 0),
    "hotspots": ((.282, 1.564, -.653), (0., -5.85, 0.), 1),
    "left": ((.151, 1.582, -.647), (31.6, -8.7, 0.), 0),
}
CAMERA = [*HEAD, SPOTS]
READS = dict(ground=GROUND, paused=t.PAUSED, speed=t.POS+"groundspeed", version=t.MOD+"version",
             running=t.REFS["running"], external=capture.VIEW+"view_is_external",
             path_override=t.REFS["path_override"])


def pose(initial, name):
    xyz, angles, overlay = VIEWS[name]
    coords = [initial[k]+v-origin for k, v, origin in zip(HEAD[:3], xyz, EYE)]
    return dict(zip(CAMERA, [*coords, *angles, overlay], strict=True))


def close(actual, expected):
    return all(abs(actual[k]-v) <= .001 for k, v in expected.items())


def verify(s):
    if (s["ground"] != 1 or s["paused"] != 1 or s["version"] != 138 or not abs(s["speed"]) < .25
            or s["running"] or s["external"] or s["path_override"]):
        raise ValueError("Requires a paused, stationary, engine-off trial in cockpit view")


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(log, folder):
    if (log["status"] != "captured" or log["version"] != 138
            or not re.fullmatch(r"Aircraft/SR20 G6 Field Trials/r138[a-z]/SR20_G6\.acf", log["acf"])
            or log["request"] != e.scene(log["acf"], False)
            or log.get("error") or log["errors"] or log["script_sha256"] != checksum(Path(__file__))
            or set(log["captures"]) != VIEWS.keys() or set(log["poses"]) != VIEWS.keys()
            or set(log["before"]) != set(CAMERA) or not close(log["after"], log["before"])):
        raise ValueError("Incomplete or changed climate panel evidence")
    verify(log["stationary"])
    for name, observation in log["poses"].items():
        verify(observation)
        image = log["captures"][name]
        if (not close(observation, pose(log["before"], name))
                or image["readback"][t.PAUSED] != 1 or image["readback"][capture.VIEW+"view_is_external"]
                or image["sha256"] != checksum(folder/(name+".png"))):
            raise ValueError("Unexpected viewpoint or image for "+name)
    if len({v["sha256"] for v in log["captures"].values()}) != len(VIEWS):
        raise ValueError("Repeated screen capture")


def run(api, args, log):
    t.load(api, args, log)
    c = e.Card(api, args, log)
    c.verify()
    api.require_datarefs([*READS.values(), *CAMERA])

    def state():
        raw = api.get_batch(READS.values())
        return {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in READS.items()}

    try:
        t.pause(api, False, 120)
        time.sleep(7)
    finally:
        t.pause(api, True, 12)
    c.verify()
    log["stationary"] = state()
    verify(log["stationary"])
    before = log["before"] = api.get_batch(CAMERA)
    if not all(math.isfinite(v) for v in before.values()):
        raise ValueError("Invalid camera state")
    try:
        for name in VIEWS:
            c.verify()
            desired = pose(before, name)
            for ref, value in desired.items():
                api.set_dataref(ref, value)
            time.sleep(.85)
            observation = log["poses"][name] = state() | api.get_batch(CAMERA)
            verify(observation)
            if not close(observation, desired):
                raise ValueError("Camera did not reach "+name)
            capture.screenshot(api, args.shots, args.out, name, log)
    finally:
        c.verify()
        for ref in reversed(CAMERA):
            try:
                api.set_dataref(ref, before[ref])
            except Exception as exc:
                log["errors"].append(f"{ref} {exc}")
        time.sleep(.6)
        log["after"] = api.get_batch(CAMERA)
        if not close(log["after"], before):
            log["errors"].append("Camera or overlay did not restore")


def main():
    if sys.argv[1:2] == ["review"]:
        for path in map(Path, sys.argv[2:]):
            review(json.loads(path.read_bytes()), path.parent)
            print(path, "verified")
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--version", required=True, type=int, choices=(138,))
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--shots", required=True, type=Path)
    p.add_argument("--acf", required=True)
    a = p.parse_args()
    if not re.fullmatch(r"Aircraft/SR20 G6 Field Trials/r138[a-z]/SR20_G6\.acf", a.acf):
        p.error("Use a separate Field trial")
    a.engine = a.baseline = False
    a.out.mkdir(parents=True)
    log = dict(status="incomplete", errors=[], poses={}, captures={}, version=a.version,
               request=e.scene(a.acf, False), script_sha256=checksum(Path(__file__)))
    with (a.out/"climate-view.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=35, workers=12) as api:
                run(api, a, log)
            log["status"] = "captured"
            review(log, a.out)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
