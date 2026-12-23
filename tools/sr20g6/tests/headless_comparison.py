"""Send independent instrument indications into the compiled aircraft.

These are scripted sensors and AP readbacks. The live trainer and X-Plane
tests remain independent checks of display layout and servo behavior.
"""
from headless_afcs import AP, BACKUP, DIRECTOR, OFF, SERVO, START
from headless_cas import A, C, VSI, shows
from headless_level import LEVEL

G = "sim/cockpit2/gauges/indicators/"
ARM = AP+"altitude_hold_armed"
DIAL = AP+"altitude_dial_ft"
RATE = AP+"vvi_dial_fpm"
PAIR = {
    **LEVEL, "cockpit/gyros/gyr_flag": ("int_array", [0, 0]),
    **{(G+kind+"_AHARS_deg_"+side)[4:]: ("float", 0.)
       for kind in ("pitch", "roll") for side in ("pilot", "copilot")},
    (G+"altitude_ft_copilot")[4:]: ("float", 6000.),
    (G+"airspeed_kts_copilot")[4:]: ("float", 86.),
    "cockpit2/engine/indicators/oil_pressure_psi": ("float_array", [75]),
}


def check_badge(r, name, device, word, bg):
    target = [656 if word == "PIT" else 616, 655]
    glyphs = []
    colors = []
    for s in r.surfaces(name+".json"):
        if str(s["device"]) != device:
            continue
        for command in s["commands"]:
            if command["clip"][:2] != target:
                continue
            a = command["args"]
            if command["op"] == "polygon":
                colors.append(a["color"])
            if command["op"] == "text":
                x, y = a["anchor"]
                if target[0] <= x < target[0]+38 and 655 <= y < 675:
                    glyphs.append((a["text"], a["color"]))
    r.need(bg in colors and glyphs == [(word, 0xff000000)],
           f"{name} {device} expected {word} background {bg:x}, got {glyphs}, {colors}")


def scenarios(host):
    # Use the published numeric line code in addition to checking the
    # indication table in test_cas. The compiled host does not model
    # autopilot vertical reversion. Supply each native state explicitly.
    primary = "sim/operation/failures/rel_adc_comp"
    vertical = AP+"altitude_mode"
    for secondary in (False, True):
        fault = primary+("_2" if secondary else "")
        host.run("ap_adc_"+("secondary" if secondary else "primary"), START+f"""
set {vertical} 6
set {fault} 6
wait 0.4
{shows()}
set {vertical} 3
wait 0.4
expect @cas_cautions {int(not secondary)} {int(not secondary)}
expect @cas_line_0 {0 if secondary else 232} {0 if secondary else 232}
expect @cas_line_1 0 0
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
expect @ap_disc_events 0 0
expect @afcs_releases 0 0
cmd @cas_ack
wait 0.3
expect @cas_line_0 {0 if secondary else 1232} {0 if secondary else 1232}
set {fault} 0
wait 0.35
{shows()}
expect {vertical} 3 3
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
expect @afcs_releases 0 0
expect @ap_disc_cause 0 0
""", seeds=PAIR)
    host.run("ap_adc_practice", START+f"""
set {vertical} 6
set @cas_practice 32
wait 0.5
expect @cas_line_0 232 232
expect {primary} 0 0
expect {vertical} 6 6
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
expect @afcs_releases 0 0
expect @ap_disc_cause 0 0
""", seeds=PAIR)

    for axis, word, limit, mask in (("pitch", "PIT", 5, 2048), ("roll", "ROL", 6, 4096)):
        other = G+axis+"_AHARS_deg_copilot"
        bad = limit+.25
        result = host.run("ap_compare_"+axis, START+f"""
expect @sensor_compare 0 0
set {other} {limit}
wait 0.2
expect @sensor_compare 0 0
expect @afcs_releases 0 0
set sim/cockpit/gyros/gyr_flag[1] 1
set {other} {bad}
wait 0.3
expect @sensor_compare 0 0
expect @afcs_release_blocked 0 0
set sim/cockpit/gyros/gyr_flag[1] 0
wait 0.18
expect @sensor_compare {mask} {mask}
expect @afcs_releases 0 0
expect @ap_disc_cause 0 0
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
{shows(("AP MISCOMPARE", C))}
set {SERVO} 0
set {DIRECTOR} 1
wait 0.05
expect @afcs_releases 0 0
set {DIRECTOR} 0
wait 0.12
expect @afcs_releases 1 1
expect @ap_disc_cause 2 2
expect @ap_disc_events 1 1
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.6
draw warm.json
wait 0.1
draw amber.json
cmd {OFF}
cmd @cas_ack
wait 0.15
expect @ap_disc_cause 0 0
{shows(("AP MISCOMPARE", C, True))}
cmd @cb_adahrs2
wait 0.3
expect @sensor_compare 31 31
expect {DIRECTOR} 0 0
expect {SERVO} 0 0
draw white.json
set {other} 0
cmd @cb_adahrs2
wait 0.4
expect @sensor_compare 0 0
expect {DIRECTOR} 0 0
expect {SERVO} 0 0
expect @afcs_releases 1 1
expect @afcs_release_blocked 0 0
{shows()}
""", seeds=PAIR)
        if not result.errors:
            for device in ("6", "7"):
                check_badge(result, "amber", device, word, 0xff00ffff)
                check_badge(result, "white", device, word, 0xffffffff)

    host.run("ap_compare_practice", START+f"""
set @cas_practice 30
wait 0.6
{shows(("AP MISCOMPARE", C))}
expect @sensor_compare 0 0
expect @afcs_release_blocked 0 0
expect @afcs_releases 0 0
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
""", seeds=PAIR)

    for sign, name in [(1, "climb"), (-1, "descent")]:
        bug = 6000-sign*1000
        host.run("altitude_sel_"+name, START+f"""
set {AP}altitude_mode 4
set {AP}vvi_status 2
set {AP}altitude_hold_status 1
set {ARM} 1
set {DIAL} {bug}
set {RATE} {sign*500}
set {VSI} {-sign*405}
wait 0.3
{shows()}
set {VSI} {sign*410}
wait 0.3
{shows(("ALTITUDE SEL", A))}
expect {DIAL} {bug} {bug}
expect {RATE} {sign*500} {sign*500}
set {DIAL} {12000-bug}
wait 0.3
{shows()}
set {DIAL} {bug}
set {ARM} 0
set {AP}altitude_hold_status 0
wait 0.3
{shows()}
set {ARM} 1
set {AP}altitude_hold_status 1
wait 0.3
{shows(("ALTITUDE SEL", A))}
set {SERVO} 0
set {DIRECTOR} 1
wait 0.25
{shows()}
expect @afcs_releases 0 0
expect @afcs_release_blocked 0 0
""", seeds=PAIR)
