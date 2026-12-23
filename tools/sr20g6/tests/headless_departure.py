"""TO/FLC ownership and annunciations in a scripted host, without a flight model."""
from headless_ils import commands
from headless_toga import GROUND, MODE, LATERAL, TARGET
from headless_underspeed import AP, BACKUP, DIRECTOR, FIXTURE, IAS, SERVO, VERTICAL

KEY = "sim/GPS/g1000n1_flc"
AGL = "sim/flightmodel/position/y_agl"
RATE = "sim/flightmodel/position/vh_ind_fpm"
HEADING = AP+"heading_mode"
BUG = AP+"airspeed_dial_kts"
SEEDS = {
    **FIXTURE, GROUND[4:]: ("int", 1), AGL[4:]: ("float", 1.25),
    RATE[4:]: ("float", 0.), IAS[4:]: ("float", 0.), BUG[4:]: ("float", 120.),
    VERTICAL[4:]: ("int", 3), HEADING[4:]: ("int", 0),
    "cockpit/gyros/gyr_spin": ("float_array", [1, 1]),
    "cockpit/gyros/gyr_flag": ("int_array", [0, 0]),
}
SELECT = f"""
wait 1.2
expect @afcs_pft_state 4 4
set {DIRECTOR} 1
set {TARGET} 13
set {MODE} 2
set {LATERAL} 2
set {VERTICAL} 10
set {HEADING} 10
wait 0.2
expect {TARGET} 7 7
expect @afcs_to_flc 0 0
"""
CLIMB = f"""
set {GROUND} 0
set {RATE} 850
set {IAS} 87
""" + "".join(f"set {AGL} {m}\nwait 0.1\n" for m in range(4, 121, 4)) + f"""
set {AGL} 121.89
wait 0.1
expect @afcs_to_requests 0 0
expect {BUG} 120 120
"""
CROSS = f"""
set {AGL} 121.94
wait 0.12
expect @afcs_to_flc 0 0
expect {DIRECTOR} 1 1
expect {SERVO} 0 0
expect {VERTICAL} 10 10
expect {HEADING} 10 10
"""


def indication(result, name, device, lateral):
    labels = []
    for layer in result.surfaces(name+".json"):
        if str(layer["device"]) != device:
            continue
        for cmd in layer["commands"]:
            args = cmd["args"]
            if cmd["op"] != "text" or args["text"] not in ("FLC", "TO", "GPS", "HDG"):
                continue
            x, y = args["anchor"]
            l, b, r, t = cmd["clip"]
            if l <= x < r and b <= y < t and y > 710:
                result.need(x+args["advance"] <= r, f"Clipped {name} {device} {args['text']}")
                labels.append((args["text"], args["color"]))
    expected = [("TO", 0xff00ff00)]*2
    if lateral:
        expected += [("FLC", 0xffffffff), (lateral, 0xffffffff)]
    result.need(sorted(labels) == sorted(expected), f"{name} {device} FMA {labels}")


PANEL = "sim/GPS/g1000n1_"
NAV = PANEL+"nav"
HDG = PANEL+"hdg"
DEST = "sim/cockpit/gps/destination_index"
SOURCE = "sim/cockpit2/radios/actuators/HSI_source_select_pilot"
ROUTE = {
    **SEEDS, SOURCE[4:]: ("int", 2), DEST[4:]: ("int", 1234),
    "cockpit/radios/gps_fromto": ("int", 1),
    "cockpit/radios/gps_sequencing": ("int", 0),
    "cockpit2/radios/indicators/gps_nav_id": ("bytes", "TST"),
    "cockpit2/radios/indicators/gps_has_dme": ("int", 1),
    "cockpit2/radios/indicators/hsi_flag_from_to_pilot": ("int", 1),
}


def route_cases(host):
    for name, action, sent, extra in (
        ("paired", "", 1, []), ("new_leg", f"set {DEST} 9876", 0, []),
        ("source", f"set {SOURCE} 1", 0, []), ("hdg", "cmd "+PANEL+"hdg", 0, [PANEL+"hdg"]),
        ("cancel", "cmd "+NAV, 0, [NAV]),
    ):
        r = host.run("to_gps_"+name, SELECT+f"""
cmd {NAV}
cmd {KEY}
wait 0.1
expect @afcs_to_flc 1 1
expect @afcs_to_nav 1 1
expect @afcs_to_nav_requests 0 0
{action}
wait 0.15
expect @afcs_to_nav {sent} {sent}
""" + CLIMB + f"""
expect @afcs_to_nav_requests 0 0
""" + CROSS + f"""
expect @afcs_to_nav_requests {sent} {sent}
expect @afcs_to_requests 1 1
expect @afcs_to_nav 0 0
""", seeds=ROUTE)
        if not r.errors:
            commands(r, [NAV, KEY]+extra+[NAV]*sent+[HDG]*int(name == "hdg")+[KEY])
    r = host.run("to_no_course", SELECT+f"""
set {DEST} -1
cmd {NAV}
wait 0.2
expect @afcs_to_nav 0 0
expect @afcs_to_nav_invalid 1 1
set {DEST} 1234
""" + CLIMB + CROSS + "expect @afcs_to_nav_requests 0 0\n", seeds=ROUTE)
    if not r.errors:
        commands(r, [NAV])


def empty_cases(host):
    course = "cockpit2/radios/indicators/"
    for key in (NAV, "sim/GPS/g1000n3_nav", "sim/autopilot/NAV"):
        for coupled in (0, 1):
            seeds = {
                **ROUTE, DEST[4:]: ("int", -1), "cockpit/radios/gps_fromto": ("int", 0),
                course+"gps_nav_id": ("bytes", ""), course+"hsi_flag_from_to_pilot": ("int", 0),
                (AP+"heading_status")[4:]: ("int", 2), HEADING[4:]: ("int", 1),
                (AP+"roll_status")[4:]: ("int", 0), IAS[4:]: ("float", 130. if coupled else 0.),
            }
            script = f"""
wait 1.2
expect @afcs_pft_state 4 4
set {GROUND} {1-coupled}
set {DIRECTOR} {1+coupled}
set {SERVO} {coupled}
set {VERTICAL} {6 if coupled else 3}
wait 0.3
expect @afcs_empty_nav 0 0
cmd {key}
wait 0.2
expect @afcs_empty_nav 1 1
expect {DIRECTOR} {1+coupled} {1+coupled}
expect {SERVO} {coupled} {coupled}
expect {HEADING} 1 1
expect {AP}heading_status 2 2
expect @afcs_to_nav_invalid 0 0
set {DEST} 42
cmd {key}
wait 0.1
expect @afcs_empty_nav 1 1
"""
            r = host.run(f"blank_course_{key.split('/')[-1]}_{coupled}", script, seeds=seeds)
            if not r.errors:
                commands(r, [key, key])


def heading_cases(host):
    for key in (HDG, "sim/GPS/g1000n3_hdg", "sim/autopilot/heading"):
        for name, keys, wanted in (("only", [key], [HDG]), ("cancel", [key, key], []),
                                   ("replace", [key, NAV], [NAV]),
                                   ("unarm", [key, NAV, NAV], []),
                                   ("restore", [key, NAV, key], [HDG])):
            h, n = int(HDG in wanted), int(NAV in wanted)
            script = SELECT + "".join(f"cmd {k}\nwait 0.1\n" for k in keys)
            r = host.run(f"to_heading_{key.split('/')[-1]}_{name}", script+f"""
expect @afcs_to_hdg {h} {h}
expect @afcs_to_nav {n} {n}
""" + CLIMB + """
expect @afcs_to_hdg_requests 0 0
expect @afcs_to_nav_requests 0 0
""" + CROSS + f"""
expect @afcs_to_hdg 0 0
expect @afcs_to_nav 0 0
expect @afcs_to_hdg_requests {h} {h}
expect @afcs_to_nav_requests {n} {n}
""", seeds=ROUTE)
            if not r.errors:
                commands(r, keys+wanted)


def scenarios(host):
    route_cases(host)
    heading_cases(host)
    empty_cases(host)
    for key in (KEY, "sim/GPS/g1000n3_flc", "sim/autopilot/level_change"):
        script = SELECT+f"""
cmd {key}
wait 0.2
expect @afcs_to_flc 1 1
expect @afcs_reference_inputs 0 0
"""+CLIMB+f"""
expect @afcs_to_flc 1 1
set {IAS} 93
"""+CROSS+f"""
wait 0.5
expect @afcs_to_requests 1 1
expect @afcs_reference_inputs 1 1
expect @afcs_to_agl_ft 400 400.15
expect @afcs_to_kias 93 93
expect {BUG} 120 120
"""
        r = host.run("to_transfer_"+key.split("/")[-1], script, seeds=SEEDS)
        if not r.errors:
            commands(r, [key, KEY])
    for name, pilot in (("cancel", KEY), ("alt", "sim/GPS/g1000n1_alt"),
                        ("disc", "sim/autopilot/ap_disc_trim_interrupt")):
        r = host.run("to_"+name, SELECT+f"""
cmd {KEY}
wait 0.1
expect @afcs_to_flc 1 1
cmd {pilot}
wait 0.1
expect @afcs_to_flc 0 0
"""+CLIMB+CROSS+"expect @afcs_to_requests 0 0\n", seeds=SEEDS)
        if not r.errors:
            commands(r, [KEY, pilot])
    r = host.run("to_draw", SELECT+f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.65
draw initialized.json
wait 0.5
draw before.json
cmd {KEY}
cmd {HDG}
wait 0.5
draw heading.json
cmd {NAV}
wait 0.5
draw armed.json
cmd {KEY}
cmd {NAV}
wait 0.5
draw cleared.json
""", seeds=ROUTE, clock="real")
    if not r.errors:
        for device in ("6", "7"):
            for name, label in (("before", ""), ("heading", "HDG"), ("armed", "GPS"), ("cleared", "")):
                indication(r, name, device, label)
