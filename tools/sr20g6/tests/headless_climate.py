"""Check the installed command and dataref paths through the plugin ABI."""
FAN = "laminar/sr22/climate_fan_speed"
TEMP = "laminar/sr22/temp_control"
AC = "sim/cockpit2/pressurization/actuators/air_cond_on"
DIM = "sim/cockpit2/electrical/instrument_brightness_ratio_auto[4]"
HVAC = "sim/operation/failures/rel_HVAC"

READY = f"""wait 2
expect @active 1 1
expect @cabin_controller 1 1
set {FAN} 3
set {TEMP} 0
set {DIM} .625
wait .5
expect @cabin_blower 3 3
expect @vent_panel_lamp .625 .625
"""
MAXIMUM = READY+f"""set {AC} 1
wait .5
cmd @vent_recirc
wait .5
expect @cabin_ac 1 1
expect @vent_ac_lamp .625 .625
expect @cabin_recirc_available 1 1
expect @cabin_recirc 1 1
expect @vent_recirc_lamp .625 .625
"""


def scenarios(host):
    # Exercise each circuit independently. A failed cooling path must
    # release the other cooling consumer, but need not stop the blower.
    zero = """expect @cb_ac_cond_amps 0 0
expect @cb_ac_compr_amps 0 0
"""
    full = """expect @cb_ac_cond_amps 9 12
expect @cb_ac_compr_amps 2.5 3.5
expect @cb_cabin_fan_amps 8 11
"""
    amps = MAXIMUM + full
    for br in ("ac_cond", "ac_compr", "cabin_air", "cabin_fan"):
        fan = "8 11" if br.startswith("ac_") else "0 0"
        amps += f"""cmd @cb_{br}
wait 1
expect @cabin_ac 0 0
{zero}expect @cb_cabin_fan_amps {fan}
cmd @cb_{br}
wait 1
{full}"""
    host.run("vent_loads", amps+f"""set {HVAC} 6
wait 1
{zero}expect @cb_cabin_fan_amps 8 11
set {HVAC} 0
wait 1
{full}""")
    mode = READY
    names = ("panel", "feet", "split", "defrost")
    for i, name in enumerate(names):
        floor, wind = int(i in (1, 2)), int(i > 1)
        mode += f"""cmd @vent_{name}
wait .3
expect @cabin_outlet {i} {i}
expect @cabin_floor_open {floor} {floor}
expect @cabin_defrost_open {wind} {wind}
"""
        for j, lamp in enumerate(names):
            value = .625 if i == j else 0
            mode += f"expect @vent_{lamp}_lamp {value} {value}\n"
    host.run("vent_routes", mode+f"""set {DIM} .125
wait .25
expect @vent_defrost_lamp .125 .125
set {TEMP} .5
wait .25
expect @hot_air_ratio .5 .5
cmd @vent_recirc
expect @cabin_recirc 0 0
""")
    host.run("vent_recirc", MAXIMUM+f"""set {TEMP} .025
wait .25
expect @cabin_recirc 0 0
expect @cabin_recirc_available 0 0
expect @hot_air_ratio 0 0
set {AC} 0
wait .25
expect @hot_air_ratio .0249 .0251
set {FAN} 0
set {AC} 1
wait .25
expect @cabin_blower 0 0
expect @cabin_ac 0 0
expect @hot_air_ratio 0 0
expect {AC} 1 1
""")
    host.run("vent_power", MAXIMUM+f"""cmd @cb_ac_compr
wait 1
expect {HVAC} 6 6
expect @vent_ac_lamp 0 0
expect @cabin_blower 3 3
expect @cabin_recirc 0 0
cmd @cb_ac_compr
wait 1
expect @cabin_ac 1 1
expect @cabin_recirc 0 0
cmd @cb_cabin_fan
wait 1
expect @cabin_blower 0 0
cmd @vent_split
wait .3
expect @vent_split_lamp .625 .625
cmd @cb_cabin_air
wait 1
cmd @vent_panel
wait .3
expect @cabin_outlet 2 2
expect @vent_split_lamp 0 0
expect @vent_panel_lamp 0 0
cmd @cb_reset
wait 1
expect @vent_split_lamp .625 .625
expect @cabin_ac 1 1
expect @cabin_recirc 0 0
expect {HVAC} 0 0
""")
    host.run("vent_external", MAXIMUM+f"""set {HVAC} 6
wait 1
expect @cabin_ac 0 0
expect @cabin_recirc 0 0
expect {HVAC} 6 6
set {HVAC} 0
wait 1
expect @cabin_ac 1 1
expect @cabin_recirc 0 0
""")
