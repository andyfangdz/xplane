"""Scripted roll and pitch inputs to the compiled display and AP key path.

These tests can check engagement limits, source validity and display geometry.
Only X-Plane can demonstrate native response. Neither measures control force.
"""
import math

from headless_afcs import AP, BACKUP, DIRECTOR, OFF, SERVO
from headless_comparison import G, PAIR
from headless_level import R
from headless_underspeed import OVERRIDE

HEIGHT = "sim/flightmodel/position/y_agl"
TRUE = "sim/flightmodel/position/true_airspeed"
SPEED = "sim/flightmodel/position/groundspeed"
SPIN = "sim/cockpit/gyros/gyr_spin"
SETUP = {
    **PAIR,
    SPIN[4:]: ("float_array", [1., 1.]),
    HEIGHT[4:]: ("float", 1800.),
    SPEED[4:]: ("float", 63.),
    TRUE[4:]: ("float", 63.),
}
# xphost computes y_agl and groundspeed from local position and velocity.
Y = "sim/flightmodel/position/local_y"
VX = "sim/flightmodel/position/local_vx"
BASE = f"""
set {Y} 1800
set {VX} 63
set {SERVO} 0
set {DIRECTOR} 0
wait 1.5
expect @afcs_pft_state 4 4
expect @afcs_faults 0 0
expect @active 1 1
expect @sensor_compare 0 0
expect @gps_solution 3 3
expect {HEIGHT} 1799 1801
expect {TRUE} 62 64
expect {SPEED} 62 64
expect {SPIN}[0] 1 1
"""


def marks(left, right):
    return f"""
wait 0.25
expect @esp_roll_left_deg {left} {left}
expect @esp_roll_right_deg {right} {right}
expect {OVERRIDE}esp 0 0
expect {OVERRIDE}autopilot 0 0
expect {OVERRIDE}flightdir_ptch 0 0
expect {OVERRIDE}flightdir_roll 0 0
"""


def angles(bank, pitch=0):
    return "\n".join(f"set {G}{k}_AHARS_deg_{side} {angle}"
                     for side in ("pilot", "copilot") for k, angle in (("roll", bank), ("pitch", pitch)))


def check_scale(result, side):
    # Compare the four strokes in native display coordinates on both
    # combined displays. The two fixed clips skip the yellow wing bars.
    for unit in ("6", "7"):
        for clip in ([246, 490, 680, 702], [246, 369, 680, 477]):
            commands = [c["args"] for surface in result.surfaces("active.json")
                        if str(surface["device"]) == unit for c in surface["commands"]
                        if c["clip"] == clip and c["op"] == "lines"
                        and len(c["args"]["points"]) == 8 and abs(c["args"]["width"]-1.9) < .01]
            result.need(len(commands) == 1, f"{unit} {clip} expected one roll marker pair")
            if len(commands) != 1:
                continue
            result.need(commands[0]["color"] == 0xffffffff, "White roll indications")
            points = commands[0]["points"]
            for i, angle in enumerate((-30, 45) if side < 0 else (-45, 30)):
                # Average opposing legs to remove their fixed separation.
                for j, radius in enumerate([174., 212.]):
                    a, b = points[4*i+j], points[4*i+j+2]
                    x, y = (a[0]+b[0])*.5-463., (a[1]+b[1])*.5-485.
                    result.need(abs(math.degrees(math.atan2(x, y))-(angle-48*side)) < .01
                                and abs(math.hypot(x, y)-radius) < .01
                                and abs(math.dist(a, b)-4.3) < .01, "Unexpected scale position")


def scenarios(host):
    ready, hidden = marks(45, 45), marks(0, 0)
    for side in (-1, 1):
        direction = "left" if side == -1 else "right"
        active = marks(30, 45) if side == -1 else marks(45, 30)
        result = host.run("esp_bank_"+direction, BASE+f"""
{ready}
{angles(side*45)}
{ready}
{angles(side*48)}
{active}
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.4
draw warm.json
wait 0.2
draw active.json
{angles(side*35)}
{active}
{angles(side*30)}
{ready}
{angles(side*49)}
{active}
{angles(side*75.1)}
{hidden}
{angles(side*39)}
{ready}
{angles(0, side*30)}
{ready}
{angles(0, side*30.1)}
{hidden}
expect {SERVO} 0 0
expect {DIRECTOR} 0 0
expect @ap_disc_events 0 0
""", seeds=SETUP)
        if not result.errors:
            check_scale(result, side)
    host.run("esp_available", BASE+f"""
{ready}
set {Y} 60
{hidden}
set {Y} 62
{ready}
set {VX} 0
set {Y} 63
set {TRUE} 25
{hidden}
expect {SPEED} 0 0
set {TRUE} 27
{ready}
set {SPIN}[0] 0.93
{hidden}
set {SPIN}[0] 1
{ready}
set {DIRECTOR} 1
{ready}
set {DIRECTOR} 2
set {SERVO} 1
{hidden}
cmd {OFF}
set {DIRECTOR} 1
set {SERVO} 0
{ready}
cmd @cb_ap_servos
{hidden}
cmd @cb_ap_servos
{ready}
cmd @cb_keypads
{hidden}
cmd @cb_keypads
{ready}
expect @ap_disc_events 0 0
""", seeds=SETUP)
    host.run("esp_engagement", BASE+f"""
{angles(76)}
{hidden}
cmd sim/GPS/g1000n1_ap
cmd {R}
expect @afcs_pft_inhibits 2 2
{angles(0, -30.3)}
{hidden}
cmd sim/autopilot/servos_on
cmd sim/autopilot/servos_toggle
expect @afcs_pft_inhibits 4 4
{angles(0, 30)}
{ready}
cmd sim/GPS/g1000n1_ap
expect @afcs_pft_inhibits 4 4
expect {SERVO} 0 0
expect {DIRECTOR} 0 0
expect {AP}autopilot_has_power 1 1
""", seeds=SETUP)
