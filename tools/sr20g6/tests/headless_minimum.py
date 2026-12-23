"""Scripted pilot IAS boundaries for the SR20G6 no-ice equipment fit."""
from headless_afcs import AP, BACKUP, DIRECTOR, FIXTURE, SERVO, START

IAS = "sim/cockpit2/gauges/indicators/airspeed_kts_pilot"
FLAPS = "sim/cockpit2/controls/flap_system_deploy_ratio"
# The fixture owns indicated airspeed. No airframe or autopilot simulation
# is used to claim a pitch response. Actual acceleration is checked in flight.
BASE = {
    **FIXTURE, "operation/override/override_ias": ("int", 1),
    IAS[4:]: ("float", 119.), FLAPS[4:]: ("float", 0.),
}


def check_badge(r, name, device, on):
    box = [154, 655, 242, 686]
    count = fills = 0
    for surface in r.surfaces(name+".json"):
        if str(surface["device"]) != device:
            continue
        for command in surface["commands"]:
            args, clip = command["args"], command["clip"]
            if command["op"] == "polygon" and clip == box and args["color"] == 0xff00ffff:
                fills += int(args["points"] == [[154, 686], [154, 655], [242, 655], [242, 686]])
            if command["op"] != "text" or args["text"] != "MINSPD":
                continue
            x, y = args["anchor"]
            if clip[0] <= x < clip[2] and clip[1] <= y < clip[3]:
                r.need(clip == box and x+args["advance"] <= clip[2] and args["color"] == 0xff000000,
                       f"{name} misplaced MINSPD on {device}")
                count += 1
    r.need(count == fills == int(on), f"{name}, {device}, {count} labels and {fills} fills")


def scenarios(host):
    # Script the changes normally made by X-Plane. The plugin may correct
    # one matching input only. A correction must never survive a lost owner.
    level = AP+"altitude_mode"
    keys = {
        "sync_hold_pitch_deg": (3, -15., 20., .5),
        "vvi_dial_fpm": (4, -3000., 1500., 100.),
        "airspeed_dial_kts": (5, 80., 185., -1.),
    }
    fixtures = {
        **BASE, level[4:]: ("int", 3), (AP+"airspeed_is_mach")[4:]: ("int", 0),
        **{(AP+key)[4:]: ("float", 0.) for key in keys},
    }
    controls = ("sim/autopilot/", "sim/GPS/g1000n1_", "sim/GPS/g1000n3_")
    for coupled in (False, True):
        n = 0
        events = START if coupled else f"wait 1\nset {DIRECTOR} 1\nwait 0.2\n"
        speed = AP+"airspeed_dial_kts"
        for prefix in controls:
            sync = "level_change" if prefix == controls[0] else "flc"
            events += f"""
set {IAS} 0
set {level} 3
wait 0.16
cmd {prefix}{sync}
set {level} 5
set {speed} 62
wait 0.16
expect {speed} 80 80
"""
            n += 1
            for key, (mode, lo, hi, step) in keys.items():
                ref = AP+key
                for k, delta in (("up", step), ("down", -step)):
                    start = hi if delta > 0 else lo
                    events += f"""
set {level} {mode}
set {ref} {start}
wait 0.1
cmd {prefix}nose_{k}
set {ref} {start+delta}
wait 0.1
expect {ref} {start} {start}
"""
                    n += 1
        host.run("afcs_reference_"+("ap" if coupled else "fd"), events+f"""
set {speed} 80
cmd sim/autopilot/nose_up
set {speed} 78
wait 0.2
expect {speed} 78 78
set {speed} 80
cmd sim/autopilot/nose_up
set {speed} 79
set {AP}airspeed_is_mach 1
wait 0.2
set {AP}airspeed_is_mach 0
wait 0.2
expect {speed} 79 79
expect @afcs_reference_limits {n} {n}
expect {DIRECTOR} {1+int(coupled)} {1+int(coupled)}
expect {SERVO} {int(coupled)} {int(coupled)}
expect @afcs_releases 0 0
""", seeds=fixtures)
    for flap, call, limit in [(0, 85, 80), (.5, 80, 76), (1, 80, 70)]:
        host.run(f"afcs_minimum_{int(100*flap)}", START+f"""
set {FLAPS} {flap}
wait 0.1
expect @afcs_minspd_kias {limit} {limit}
expect @afcs_airspeed_kias {call} {call}
expect @afcs_airspeed_calls 0 0
set {IAS} {call+0.1}
wait 0.1
expect @afcs_airspeed_calls 0 0
set {IAS} {call}
wait 0.1
expect @afcs_airspeed_calls 1 1
expect @afcs_minspd 0 0
set {IAS} {limit+0.1}
wait 0.1
expect @afcs_minspd 0 0
set {IAS} {limit}
wait 1
expect @afcs_minspd 1 1
expect @afcs_airspeed_calls 1 1
expect @afcs_releases 0 0
set {IAS} {call+4}
wait 1.2
expect @afcs_minspd 0 0
set {IAS} {limit-2}
wait 0.1
expect @afcs_minspd 1 1
expect @afcs_airspeed_calls 2 2
set {SERVO} 0
set {DIRECTOR} 1
wait 0.1
expect @afcs_minspd 0 0
expect @afcs_minspd_kias 0 0
expect @afcs_airspeed_kias 0 0
expect @ap_disc_cause 0 0
""", seeds=BASE)
    r = host.run("afcs_minimum_backup", START+f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.5
draw warm.json
set {IAS} 79
wait 0.45
draw minspd.json
expect @afcs_minspd 1 1
set {IAS} 95
wait 0.45
draw recovery.json
expect @afcs_minspd 0 0
""", seeds=BASE, clock="real")
    if not r.errors:
        for device in ("6", "7"):
            check_badge(r, "minspd", device, True)
            check_badge(r, "recovery", device, False)
