"""Record the stock and the synthesised engine sound from a running simulator.

Needs a Field session started with -Sound, which plays quietly. Records what
Windows sends to the default output device, with the aircraft held on the
brakes and then flying past a fixed camera, and writes the times, engine
state and view of every segment beside it. sound_orders.py reads both. Other
programs' sound is in the recording too, so keep them quiet.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import time

import landing
import takeoff
import trial as t

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / "tools/flight-test-harness/.venv/Scripts/python.exe"
CAPTURE = ROOT / "skills/test-xplane-aircraft/scripts/Capture-WasapiLoopback.py"
VOLUME = "sim/operation/sound/"
FIELD = t.MOD + "sound_field"
ACTIVE = t.MOD + "sound_active"
ENGINE = "sim/flightmodel2/engines/"
VIEWS = {"inside": "sim/view/3d_cockpit_cmnd_look", "outside": "sim/view/circle", "flyby": "sim/view/still_spot"}
READ = {
    "time": "sim/time/total_flight_time_sec", "running_time": "sim/time/total_running_time_sec",
    "speed": ENGINE + "engine_rotation_speed_rad_sec", "burning": ENGINE + "engine_is_burning_fuel",
    "starter": ENGINE + "starter_is_running", "map": "sim/cockpit2/engine/indicators/MPR_in_hg",
    "key": t.ACT + "ignition_key", "inside": VOLUME + "inside_ratio", "external": "sim/graphics/view/view_is_external",
    "active": ACTIVE, "field": FIELD, "frame_s": "sim/operation/misc/frame_rate_period",
    "x": t.POS + "local_x", "y": t.POS + "local_y", "z": t.POS + "local_z",
    "cx": "sim/graphics/view/view_x", "cy": "sim/graphics/view/view_y", "cz": "sim/graphics/view/view_z",
    "kias": t.REFS["kias"], "paused": t.PAUSED,
}


class Card:
    def __init__(self, api, out):
        self.api, self.out = api, out
        self.log = dict(status="incomplete", segments=[], notes=[])

    def read(self):
        raw = self.api.get_batch(READ.values())
        s = {k: raw[r][0] if isinstance(raw[r], list) else raw[r] for k, r in READ.items()}
        s["rpm"] = s.pop("speed") * 30 / math.pi
        s["distance_m"] = math.dist([s.pop(k) for k in ("cx", "cy", "cz")], [s.pop(k) for k in "xyz"])
        s["epoch"] = time.time()
        return s

    def hold(self, name, seconds, **note):
        """One segment of the recording. Trace it at about 10 Hz."""
        trace, begin = [], time.time()
        while time.time() - begin < seconds:
            trace.append(self.read())
            time.sleep(.05)
        mean = {k: sum(s[k] for s in trace) / len(trace) for k in ("rpm", "map", "frame_s", "inside", "active", "distance_m")}
        self.log["segments"].append(dict(name=name, begin=begin, end=time.time(), mean=mean, trace=trace, **note))
        print(name, *(f"{k}={v:.3g}" for k, v in mean.items()), flush=True)

    def view(self, name):
        self.api.command(VIEWS[name], .1)
        time.sleep(1.2)

    def pair(self, name, seconds=5.):
        """The same state with the stock sound and then with this one."""
        for field, label in ((0., "stock"), (1., "field")):
            self.api.set_dataref(FIELD, field)
            time.sleep(2.2)
            if self.api.get_scalar(ACTIVE) != field:
                raise RuntimeError(f"The plugin's sound did not switch to {label}")
            self.hold(f"{name}-{label}", seconds)

    def power(self, throttle, settle=5.):
        self.api.set_dataref(t.THROTTLE, throttle)
        time.sleep(settle)

    def key(self, name):
        self.api.command("sim/magnetos/magnetos_" + name + "_1", .1)


def load(card, request, acf):
    api = card.api
    log = dict(request=request)
    args = argparse.Namespace(acf=acf, baseline=False, version=139)
    try:
        api.load_flight(request)
    except t.XPlaneConnectionError as exc:
        card.log["notes"].append(f"load ended the connection: {exc}")
    t.pause(api, True, 120)
    time.sleep(3)
    api.refresh_catalogs()
    api.require_datarefs(READ.values())
    path = api.get_raw("sim/aircraft/view/acf_relative_path")
    path = (t.base64.b64decode(path) if isinstance(path, str) else bytes(path)).split(b"\0")[0].decode()
    if not path.replace("\\", "/").endswith(args.acf):
        raise RuntimeError(f"Wrong aircraft {path}")
    card.log.setdefault("loads", []).append(log)


def ready(card, acf):
    """Parked on the runway with the engine running."""
    api = card.api
    load(card, takeoff.request(acf), acf)
    api.set_dataref(landing.VALVE, 1)
    api.set_dataref(landing.BRAKE, 1.)
    api.set_dataref(t.MIXTURE, 1.)
    api.set_dataref(t.THROTTLE, 0.)
    t.pause(api, False)
    time.sleep(8)


def ground(card, acf):
    ready(card, acf)
    api = card.api
    for view in ("inside", "outside"):
        card.view(view)
        card.pair(f"idle-{view}")
        card.power(.36)
        card.pair(f"runup-{view}")
        card.power(1.)
        card.pair(f"full-{view}")
        card.power(0.)
    card.view("inside")
    card.power(.36)
    for name in ("left", "both", "right", "both"):
        card.key(name)
        time.sleep(1.5)
        card.hold(f"magneto-{name}", 4.)
    card.power(0.)
    for view, field, label in (("inside", 0., "-stock"), ("inside", 1., ""), ("outside", 0., "-stock"), ("outside", 1., "")):
        card.view(view)
        api.set_dataref(FIELD, field)
        time.sleep(3)
        api.set_dataref(t.MIXTURE, 0.)
        card.hold(f"shutdown-{view}{label}", 8.)
        api.set_dataref(t.MIXTURE, 1.)
        api.set_dataref(t.THROTTLE, .12)
        api.command(takeoff.PUMP + "_boost", .1)
        time.sleep(1.5)
        begin = time.time()
        api.command("sim/starters/engage_starter_1", 1.6)
        card.hold(f"start-{view}{label}", 9., starter_epoch=begin)
        api.command(takeoff.PUMP + "_off", .1)
        api.set_dataref(t.THROTTLE, 0.)
        time.sleep(2)


def controls(card):
    """Sliders, menu command, pause, frame time and an aircraft reload."""
    api = card.api
    api.set_dataref(FIELD, 1.)
    card.power(.36)
    for view, slider in (("inside", "interior"), ("outside", "exterior")):
        card.view(view)
        for level in (1., .5, 0., 1.):
            api.set_dataref(VOLUME + slider + "_volume_ratio", level)
            time.sleep(1.5)
            card.hold(f"slider-{slider}-{level:g}", 3.)
    card.view("inside")
    for name in ("stock", "field"):
        api.command(t.MOD + "engine_sound", .1)
        time.sleep(2.2)
        card.hold(f"menu-{name}", 4.)
    t.pause(api, True)
    time.sleep(1)
    card.hold("pause", 3.)
    t.pause(api, False)
    time.sleep(1.5)
    card.hold("resumed", 3.)
    for i in range(3):
        for field, name in ((0., "stock"), (1., "field")):
            api.set_dataref(FIELD, field)
            time.sleep(2)
            card.hold(f"frames-{name}-{i}", 8.)
    card.power(0.)
    api.command("sim/operation/reload_aircraft", .1)
    began = time.time()
    while time.time() - began < 120:
        time.sleep(1.5)
        try:
            api.refresh_catalogs()
            if api.get_scalar(ACTIVE) == 1 and time.time() - began > 12:
                break
        except t.XPlaneApiError:
            pass
    card.log["reload_s"] = time.time() - began
    t.pause(api, False)
    time.sleep(6)
    card.hold("reloaded", 5.)


def air(card, acf):
    api = card.api
    args = argparse.Namespace(alt=3000, lead=0, offset=0, climbing=False, acf=acf)
    load(card, t.request(args, dict(ktas=145)), acf)
    api.set_dataref(t.THROTTLE, .74)
    api.set_dataref(t.MIXTURE, .8)
    api.command("sim/autopilot/servos_on", .1)
    t.pause(api, False)
    time.sleep(10)
    for view in ("inside", "outside"):
        card.view(view)
        card.pair(f"cruise-{view}", 6.)
    # The camera waits ahead and the aircraft passes it.
    api.set_dataref(FIELD, 1.)
    card.view("flyby")
    card.hold("flyby", 14.)
    card.view("inside")
    t.pause(api, True)
    card.hold("paused", 3.)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--acf", required=True, help="Trial aircraft relative to the simulator root")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--part", choices=("ground", "controls", "air", "all"), default="all")
    args = parser.parse_args()
    if not t.field_trial(args.acf, 139):
        parser.error("Use a separate Field trial")
    args.out.mkdir(parents=True, exist_ok=False)
    names = {k: args.out / f"audio.{k}" for k in ("wav", "ready", "stop", "json")}
    recorder = subprocess.Popen([str(PYTHON), "-B", str(CAPTURE), "--output", str(names["wav"]), "--ready-file",
                                 str(names["ready"]), "--stop-file", str(names["stop"]), "--metadata", str(names["json"])])
    try:
        deadline = time.monotonic() + 20
        while not names["ready"].exists():
            if recorder.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("No loopback recording")
            time.sleep(.1)
        with t.XPlaneApi(args.port, workers=12) as api:
            card = Card(api, args.out)
            try:
                api.refresh_catalogs()
                volumes = [k for k in api.datarefs if k.startswith(VOLUME) and k.endswith("volume_ratio")]
                card.log["volumes"] = api.get_batch([VOLUME + "has_sound", VOLUME + "sound_on", *volumes])
                if not card.log["volumes"][VOLUME + "has_sound"] or card.log["volumes"][VOLUME + "master_volume_ratio"] > .3:
                    raise RuntimeError("No quiet sound. Start the session with -Sound")
                if args.part in ("ground", "all"):
                    ground(card, args.acf)
                if args.part == "controls":
                    ready(card, args.acf)
                if args.part in ("controls", "all"):
                    controls(card)
                if args.part in ("air", "all"):
                    air(card, args.acf)
                card.log["status"] = "recorded"
            finally:
                (args.out / "card.json").write_text(json.dumps(card.log, indent=1), encoding="utf8")
                try:
                    t.pause(api, True, 8)
                except Exception as exc:
                    print(f"pause failed: {exc}")
    finally:
        names["stop"].touch()
        try:
            recorder.wait(15)
        except subprocess.TimeoutExpired:
            recorder.kill()  # Only the recorder started above.


if __name__ == "__main__":
    main()
