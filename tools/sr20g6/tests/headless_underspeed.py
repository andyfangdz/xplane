"""Scripted director channels and pilot labels, independent of the flight model."""
from headless_minimum import AP, BASE, BACKUP, DIRECTOR, IAS, SERVO, START

OVERRIDE = "sim/operation/override/override_"
PITCH, ROLL = (OVERRIDE+"flightdir_"+k for k in ("ptch", "roll"))
STALL = "sim/cockpit2/annunciators/stall_warning"
VERTICAL = AP+"altitude_mode"
ATT = "sim/cockpit2/gauges/indicators/pitch_AHARS_deg_pilot"
FIXTURE = {
    **BASE,
    VERTICAL[4:]: ("int", 6),
    (AP+"heading_mode")[4:]: ("int", 1),
    (AP+"altitude_hold_ft")[4:]: ("float", 6000.),
    "cockpit2/gauges/indicators/altitude_ft_pilot": ("float", 6000.),
    ATT[4:]: ("float", 5.5),
    "cockpit2/gauges/indicators/pitch_AHARS_deg_copilot": ("float", 5.5),
    IAS[4:]: ("float", 86.),
    STALL[4:]: ("int", 0),
}


def descend(to):
    return "".join(f"set {IAS} {86-n*.5}\nwait 0.09\n" for n in range(1, 2*(86-to)+1))


def channels(kind):
    return f"""
expect @afcs_usp {kind} {kind}
expect {PITCH} {int(kind > 0)} {int(kind > 0)}
expect {ROLL} {int(kind == 1)} {int(kind == 1)}
expect {OVERRIDE}autopilot 0 0
expect {OVERRIDE}flightdir 0 0
expect {OVERRIDE}esp 0 0
expect {OVERRIDE}flightcontrol 0 0
expect {OVERRIDE}control_surfaces 0 0
expect {OVERRIDE}joystick 0 0
"""


def verify_display(result, name, device, mode):
    words, fma, flags = [], [], []
    for surface in result.surfaces(name+".json"):
        if str(surface["device"]) != device:
            continue
        for cmd in surface["commands"]:
            if cmd["op"] != "text":
                continue
            a = cmd["args"]
            x, y = a["anchor"]
            l, b, r, t = cmd["clip"]
            if not (l <= x < r and b <= y < t):
                continue
            if l == 880 and r == 1024 and t-b == 40:
                result.need(a["color"] == 0xff0000ff and x+a["advance"] <= r, name+" red badge")
                words.append(a["text"])
                flags.append(b)
            elif l == 880 and r == 1024 and a["color"] == 0xff0000ff:
                result.need(not flags or min(flags) > t, name+" obscures CAS")
            elif (l, b) in ((336, 714), (493, 714)):
                result.need(a["color"] == 0xffffffff and x+a["advance"] <= r, name+" armed field")
                fma.append(a["text"])
    expected = ["HDG", "ALT", "6000", "FT"] if mode == 6 else ["VS", "+0", "FPM"]
    result.need(fma == (expected if mode else []), f"{name} {device} FMA {fma}")
    result.need("".join(words) == ("UNDERSPEEDPROTECTACTIVE" if mode else ""),
                f"{name} {device} warning {words}")


def scenarios(host):
    for mode in (3, 4, 5, 6, 8, 9, 10, 20):
        critical = mode in (6, 8, 10)
        kind = 1 if critical else 2
        script = START+f"set {VERTICAL} {mode}\nwait 0.5\n"+descend(80)
        script += channels(0 if critical else 2)
        script += f"set {STALL} 1\nwait 0.15\n"+channels(kind)
        script += f"""
expect @afcs_usp_events 1 1
expect @afcs_usp_pitch -12 5.4
expect {DIRECTOR} 2 2
expect {SERVO} 1 1
expect {VERTICAL} {mode} {mode}
set {STALL} 0
wait 0.12
expect @afcs_usp_kias {82 if critical else 80} {82 if critical else 80}
set {SERVO} 0
set {DIRECTOR} 1
wait 0.1
"""+channels(0)+f"""
expect @afcs_usp_conflicts 0 0
expect @afcs_usp_events 1 1
expect {DIRECTOR} 1 1
expect {SERVO} 0 0
"""
        host.run(f"usp_mode_{mode}", script, seeds=FIXTURE)

    for mode, kind in ((6, 1), (4, 2)):
        script = START+f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
set {VERTICAL} {mode}
wait 0.55
draw warm.json
"""+descend(80)+f"""
set {STALL} 1
wait 0.5
draw protect.json
"""+channels(kind)+f"""
set {STALL} 0
wait 4.85
expect @afcs_usp_repeats {int(kind == 1)} {int(kind == 1)}
set {SERVO} 0
set {DIRECTOR} 1
wait 0.4
draw clear.json
"""+channels(0)
        result = host.run(f"usp_draw_{mode}", script, seeds=FIXTURE, clock="real")
        if not result.errors:
            for device in ("6", "7"):
                verify_display(result, "protect", device, mode)
                verify_display(result, "clear", device, None)
