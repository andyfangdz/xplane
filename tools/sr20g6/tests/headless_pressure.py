"""Exercise the Field MAP indication against the raw channels on xphost."""
from headless_engine import COLD, KEY, RUNNING, SPEED, STARTER

MAP = "sim/flightmodel/engine/ENGN_MPR[0]"
NATIVE = "sim/cockpit2/engine/indicators/MPR_in_hg[0]"
AIR = "sim/weather/aircraft/barometer_current_pas"
GROUND = "sim/flightmodel/failures/onground_any"
PARKED = {**COLD, "flightmodel/failures/onground_any": ("int", 1),
          "cockpit2/engine/indicators/MPR_in_hg": ("float_array", [25.12]),
          "flightmodel/position/true_airspeed": ("float", 0.)}


def read(raw, indicated, seconds=.4):
    return f"""wait {seconds}
expect @active 1 1
expect {MAP} {raw-.001} {raw+.001}
expect @map_inhg {raw-.001} {raw+.001}
expect {NATIVE} 25.119 25.121
expect @eis_map_inhg {indicated-.002} {indicated+.002}
"""


def scenarios(host):
    start = f"""set {KEY} 0
set {AIR} 100680.761
set {MAP} 28.7373
{read(28.7373, 29.731)}
"""
    host.run("rest_pressure", start+f"""
set {AIR} 85337.028
{read(28.7373, 28.7373)}
set {MAP} 24.35775
{read(24.35775, 25.20)}
set {MAP} 19.25
{read(19.25, 19.25)}
set {AIR} 0
set {MAP} 24.35775
{read(24.35775, 24.35775)}
""", seeds=PARKED)
    host.run("rest_senders", start+"".join(f"""
set sim/operation/failures/{fail} 6
{read(28.7373, -1.)}
set sim/operation/failures/{fail} 0
{read(28.7373, 29.731)}
""" for fail in ("rel_MP_ind_0", "rel_g_gea")), seeds=PARKED)
    host.run("rest_to_start", start+f"""
set {GROUND} 0
{read(28.7373, 28.7373)}
set {GROUND} 1
set {SPEED} -5.65
{read(28.7373, 28.7373)}
set {SPEED} 0
{read(28.7373, 29.731)}
set {STARTER} 1
{read(28.7373, 28.7373)}
set {SPEED} 18
set {MAP} 18.72
{read(18.72, 18.72)}
set {RUNNING} 1
set {KEY} 3
set {STARTER} 0
set {SPEED} 76
set {MAP} 9.23
{read(9.23, 9.23)}
set {RUNNING} 0
set {MAP} 28.7373
{read(28.7373, 28.7373)}
set {SPEED} 0
{read(28.7373, 29.731)}
""", seeds=PARKED)
    # Stopped pair measured at 4229 ft pressure altitude. At this field
    # the low-altitude pressure ratio missed the raw reading by 0.118 inHg.
    host.run("rest_elevated", f"""set {KEY} 0
set {AIR} 86774.91
set {MAP} 24.65055
{read(24.65055, 25.62461)}
set {MAP} 24.3
{read(24.3, 24.3)}
set {MAP} 24.65055
{read(24.65055, 25.62461)}
""", seeds=PARKED)
    # A native probe collapses then rebounds on shutdown. Use fixed
    # head temperatures to separate cooling from shaft reversal.
    seeds = {**PARKED, "aircraft/engine/acf_mpmax": ("float", 28.92),
             "flightmodel2/position/pressure_altitude": ("double", 178.),
             "weather/aircraft/temperature_ambient_deg_c": ("float", 20.),
             "flightmodel2/engines/CHT_CYL_cel": ("float_array", [15.]*4),
             "flightmodel2/engines/EGT_CYL_cel": ("float_array", [15.]*4)}
    gas = "sim/flightmodel2/engines/EGT_CYL_cel"
    host.run("cold_heat", start+f"""
expect @egt1_f 58 60
set {KEY} 3
set {RUNNING} 1
set {SPEED} 125.664
set {MAP} 12.9
set sim/flightmodel/engine/ENGN_mixt[0] 1
set sim/flightmodel/engine/ENGN_FF_[0] 0.0024
set {gas}[0] 505
set {gas}[1] 515
set {gas}[2] 510
set {gas}[3] 514
wait 1
expect @egt_ground_weight 1 1
expect @ground_map_scale 1.17 1.21
expect @egt1_f 167 225
wait 119
expect @egt1_f 1110 1160
expect @cht1_f 89 92
expect sim/flightmodel2/engines/CHT_CYL_cel[0] 15 15
expect {gas}[0] 505 505
set {RUNNING} 0
set sim/flightmodel/engine/ENGN_mixt[0] 0
set {SPEED} 7
set {gas}[0] 20
wait .5
expect @egt1_f 1050 1130
expect @ground_map_scale 1 1
expect sim/aircraft/engine/acf_mpmax 28.919 28.921
set {SPEED} -4.58
set {gas}[0] 340
wait .5
expect @active 1 1
expect @parked 0 0
expect @egt_ground_weight 1 1
expect @egt1_f 1010 1105
wait 9
expect @egt1_f 780 900
set {GROUND} 0
wait .2
expect @egt1_f 643 645
expect @cht1_f 58 60
expect @egt_ground_weight 0 0
""", seeds=seeds)
    # Raw shaft speed can pass through zero repeatedly on compression.
    # A short crossing must not operate the stopped correction.
    host.run("rest_recoil", start+f"""
set {SPEED} 0.8
{read(28.7373, 28.7373, .06)}
set {SPEED} 0.02
{read(28.7373, 28.7373, .08)}
set {SPEED} -0.35
{read(28.7373, 28.7373, .06)}
set {SPEED} -0.04
{read(28.7373, 28.7373, .12)}
set {SPEED} 0
{read(28.7373, 29.731)}
set {STARTER} 1
{read(28.7373, 28.7373, .04)}
""", seeds=PARKED)
