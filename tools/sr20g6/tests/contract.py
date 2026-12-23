"""Run against the real DLL and a disposable synthetic aircraft under xphost."""
import argparse
import json
import re
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
PLUGIN = ROOT/"plugins/sr20g6-field/src"
VERSION = int(re.search(r"pub const VERSION: u32 = (\d+);", (PLUGIN/"flight.rs").read_text()).group(1))
parser = argparse.ArgumentParser()
parser.add_argument("binary", type=Path)
parser.add_argument("catalog", type=Path)
parser.add_argument("out", type=Path)
history = parser.add_mutually_exclusive_group()
history.add_argument("--prior-rebound", action="store_true",
                     help="Expect the earlier slow-extension law on the archived V plugin")
history.add_argument("--rebound-y", action="store_true",
                     help="Expect the intermediate travel term without the rate correction")
history.add_argument("--rebound-z", action="store_true",
                     help="Expect fixed relaxation with the Z rate correction")
args = parser.parse_args()
args.out = args.out.resolve()
args.out.mkdir(parents=True)
pkg = args.out / "pkg"
binary = pkg / "plugins/SR20Field/64/win.xpl"
binary.parent.mkdir(parents=True)
shutil.copyfile(args.binary, binary)
state = binary.parents[1] / "condition-v1.txt"
state.write_text("1 110 52 5.8 0.9 0.5\n")
# Variable length arrays elsewhere in the global catalog aren't supported by
# every xphost build. Keep the simulator's types for the actual dependencies.
# The engine, instrument, electrical and systems modules. The display pages
# stay on the stock engine strip here, as they do without their datarefs.
needed = {name for module in ("flight.rs", "engine", "airframe", "instruments", "electrics", "study",
                              "breaker_panel", "standby")
          for source in ([PLUGIN/module] if module.endswith(".rs") else sorted((PLUGIN/module).glob("*.rs")))
          if source.name != "tests.rs"
          for name in re.findall(r'"(sim/[^"]+)"', source.read_text())}
catalog = args.out / "catalog.txt"
lines = args.catalog.read_text(encoding="utf8", errors="replace").splitlines()
found = {row.split("\t")[0]: row for row in lines if row.split("\t")[0] in needed}
# Native commands and datarefs have separate catalogues. Check every
# dependency against its exact name, including the altitude arm command.
command_lines = args.catalog.with_name("Commands.txt").read_text(encoding="utf8", errors="replace").splitlines()
commands = {row.split()[0]: row for row in command_lines if row.strip() and row.split()[0] in needed}
assert not found.keys() & commands.keys()
assert needed == found.keys() | commands.keys(), needed - found.keys() - commands.keys()
command_catalog = args.out / "commands.txt"
command_catalog.write_text("\n".join(commands.values()) + "\n", encoding="utf8", newline="\n")
# XPLM exposes both [16][12] cylinder arrays as 192 contiguous floats.
catalog.write_text("\n".join(found.values()).replace("float[16][12]", "float[192]") + "\n")
refs = {
    "aircraft2/engine/engine_friction_ratio": ("float",1.0),
    "aircraft/electrical/battery_watt_hr_max": ("float",240),
    "cockpit/electrical/battery_charge_watt_hr": ("float_array",[240,240]),
    "cockpit2/electrical/bus_volts": ("float_array",[28,28.75,28]),
    "cockpit2/electrical/bus_load_amps": ("float_array",[4,32,7]),
    "cockpit2/electrical/plugin_bus_load_amps": ("float_array",[0,0,0,0,0,0]),
    "cockpit2/electrical/battery_on": ("int_array",[1,1]),
    "cockpit2/electrical/generator_on": ("int_array",[1,1]),
    "cockpit2/switches/avionics_power_on": ("int",1),
    "cockpit2/electrical/battery_amps": ("float_array",[0,0]),
    "cockpit2/electrical/generator_amps": ("float_array",[4,32]),
    "cockpit2/fuel/fuel_totalizer_init_kg": ("float",76),
    "aircraft/view/acf_ICAO": ("bytes", "SR20"),
    "aircraft2/engine/max_power_limited_watts": ("float", 160325),
    "aircraft/prop/acf_min_pitch": ("float_array", [6.5]),
    "aircraft/prop/acf_max_pitch": ("float_array", [23.1]),
    "aircraft/overflow/acf_stall_warn_alpha": ("float", 11),
    **{"aircraft/overflow/SFC_best_"+curve+"_"+level+"_recip": ("float", 8e-8)
        for curve in ("pwr", "eco") for level in ("lo", "hi")},
    "flightmodel/engine/ENGN_running": ("int_array", [1]),
    "flightmodel/engine/ENGN_tacrad": ("float_array", [261.7994]),
    "flightmodel2/engines/prop_pitch_deg": ("float_array", [16]),
    "flightmodel/engine/ENGN_MPR": ("float_array", [22.3]),
    "flightmodel/engine/ENGN_thro": ("float_array", [.80]),
    "flightmodel/engine/ENGN_mixt": ("float_array", [.80]),
    "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [190]),
    "flightmodel/engine/ENGN_oil_press_psi": ("float_array", [75]),
    "cockpit2/engine/actuators/ignition_key": ("int_array", [3]),
    "flightmodel/engine/ENGN_FF_": ("float_array", [.00831586]),
    "flightmodel2/position/pressure_altitude": ("double", 6000),
    "weather/aircraft/temperature_ambient_deg_c": ("float", 3.12),
    "weather/aircraft/barometer_current_pas": ("float", 101325),
    "weather/aircraft/speed_sound_ms": ("float", 340.294),
    "flightmodel/position/true_airspeed": ("float", 34.982222),
    "cockpit2/engine/indicators/power_watts": ("float_array", [105814]),
    "cockpit2/engine/indicators/CHT_CYL_deg_cel": ("float_array", [150,151,152,153,154,155]),
    "cockpit2/engine/indicators/EGT_CYL_deg_cel": ("float_array", [600,601,602,603,604,605]),
    "flightmodel2/engines/CHT_CYL_cel": ("float_array", [180, 185, 180, 190]),
    "flightmodel2/engines/EGT_CYL_cel": ("float_array", [740, 750, 730, 740]),
    "flightmodel/weight/m_total": ("float", 1179.35),
    "flightmodel/weight/m_fuel": ("float_array", [49, 49]),
}
profile = args.out / "profile.json"
profile.write_text(json.dumps(dict(schema_version=1, name="sr20g6", description="Synthetic SR20",
    parked_height_m=1.0, engine_count=0, datarefs={"sim/"+k: dict(type=t,value=v) for k,(t,v) in refs.items()})))


def run(name, script, acf="SR20_G6.acf"):
    path = args.out / (name+".xps")
    path.write_text(script.replace("@", "sr20g6/field/"))
    (pkg / acf).touch()
    subprocess.run([ROOT/"tools/xphost/build/xphost.exe", "--pkg", pkg, "--acf", acf,
                    "--xpl", binary, "--datarefs", catalog, "--commands", command_catalog, "--profile", profile,
                    "--clock", "fast", "--script", path, "--out", args.out/name],
                   check=True, timeout=30)


run("damping", """
set sim/aircraft/parts/acf_geardmp[0] 4099
set sim/aircraft/parts/acf_geardmp[1] 11242
set sim/aircraft/parts/acf_geardmp[2] 11242
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[1] 0.012
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[2] 0.009
set sim/flightmodel2/gear/total_deflection_rate[1] 1.2
set sim/flightmodel2/gear/total_deflection_rate[2] -0.15
wait 0.3
expect @active 1 1
expect @damper_conflict 0 0
expect @damper_left_ratio 0.438 0.439
expect @damper_right_ratio 1 1
expect sim/aircraft/parts/acf_geardmp[0] 4099 4099
expect sim/aircraft/parts/acf_geardmp[1] 4929 4931
expect sim/aircraft/parts/acf_geardmp[2] 11242 11242
set sim/flightmodel2/gear/total_deflection_rate[1] -0.02
wait 0.1
expect @damper_left_ratio 1 1
expect sim/aircraft/parts/acf_geardmp[2] 11242 11242
set sim/flightmodel2/gear/total_deflection_rate[1] -0.06
wait 0.1
expect sim/aircraft/parts/acf_geardmp[1] 11242 11242
set sim/flightmodel2/gear/total_deflection_rate[1] -0.01
wait 0.1
expect @damper_left_ratio 1.99 2.01
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[1] 0
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[2] 0
set sim/flightmodel/position/local_vy -1.2
set sim/flightmodel/position/y_agl 3
wait 0.1
expect sim/aircraft/parts/acf_geardmp[1] 11242 11242
set sim/flightmodel/position/y_agl 1.5
wait 0.1
expect sim/aircraft/parts/acf_geardmp[1] 4929 4931
expect sim/aircraft/parts/acf_geardmp[2] 4929 4931
set sim/time/paused 1
wait 0.1
expect sim/aircraft/parts/acf_geardmp[1] 11242 11242
expect sim/aircraft/parts/acf_geardmp[2] 11242 11242
set sim/time/paused 0
wait 0.1
expect sim/aircraft/parts/acf_geardmp[1] 4929 4931
set sim/aircraft/parts/acf_geardmp[2] 7800
wait 0.1
expect @damper_conflict 1 1
expect sim/aircraft/parts/acf_geardmp[1] 11242 11242
expect sim/aircraft/parts/acf_geardmp[2] 7800 7800
expect sim/aircraft/parts/acf_geardmp[0] 4099 4099
""")

# Both tires gain 2 mm of deflection during total extension. Only the
# right leg is below the rebound knee. Test the actual written values,
# the reported ratios, release at reversal, and independent reset.
slow = ("1 1", "11242 11242") if args.prior_rebound else ("1.13 1.16", "12700 13050")
run("rebound", f"""
set sim/aircraft/parts/acf_geardmp[0] 4099
set sim/aircraft/parts/acf_geardmp[1] 11242
set sim/aircraft/parts/acf_geardmp[2] 11242
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[1] 0.0075
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[2] 0.0075
set sim/flightmodel2/gear/total_deflection_rate[1] -0.05
set sim/flightmodel2/gear/total_deflection_rate[2] -0.02
wait 0.3
expect @active 1 1
expect @damper_left_ratio 1 1
expect @damper_right_ratio 1 1
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[1] 0.0095
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[2] 0.0095
wait 0.1
expect @damper_left_ratio 1.10 1.13
expect @damper_right_ratio {slow[0]}
expect sim/aircraft/parts/acf_geardmp[1] 12360 12705
expect sim/aircraft/parts/acf_geardmp[2] {slow[1]}
set sim/flightmodel2/gear/total_deflection_rate[2] 0.02
wait 0.1
expect @damper_left_ratio 1.06 1.09
expect @damper_right_ratio 1 1
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[1] 0
set sim/flightmodel2/gear/total_deflection_rate[2] -0.02
wait 0.1
expect @damper_conflict 0 0
expect sim/aircraft/parts/acf_geardmp[0] 4099 4099
expect sim/aircraft/parts/acf_geardmp[1] 11242 11242
expect sim/aircraft/parts/acf_geardmp[2] 11242 11242
""")

if args.prior_rebound or args.rebound_y:
    shallow, deep = "1.20 1.24", "1.20 1.24"
    relaxed = "1.05 1.08", "1.05 1.08"
elif args.rebound_z:
    shallow, deep = "1.41 1.48", "1.20 1.24"
    relaxed = "1.12 1.15", "1.05 1.08"
else:
    shallow, deep = "1.48 1.52", "1.23 1.25"
    relaxed = "1.19 1.21", "1.08 1.09"
run("rebound_rate", f"""
set sim/aircraft/parts/acf_geardmp[0] 4099
set sim/aircraft/parts/acf_geardmp[1] 11242
set sim/aircraft/parts/acf_geardmp[2] 11242
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[1] 0.005
set sim/flightmodel2/gear/tire_vertical_deflection_mtr[2] 0.02
set sim/flightmodel2/gear/total_deflection_rate[1] -0.04
set sim/flightmodel2/gear/total_deflection_rate[2] -0.04
wait 0.3
expect @active 1 1
expect @damper_left_ratio 1 1
expect @damper_right_ratio 1 1
set sim/flightmodel2/gear/total_deflection_rate[1] -0.03
set sim/flightmodel2/gear/total_deflection_rate[2] -0.03
wait 0.1
expect @damper_left_ratio {shallow}
expect @damper_right_ratio {deep}
wait 0.3
expect @damper_left_ratio {relaxed[0]}
expect @damper_right_ratio {relaxed[1]}
set sim/flightmodel2/gear/total_deflection_rate[1] -0.04
set sim/flightmodel2/gear/total_deflection_rate[2] -0.04
wait 0.1
expect @damper_conflict 0 0
expect sim/aircraft/parts/acf_geardmp[0] 4099 4099
expect sim/aircraft/parts/acf_geardmp[1] 11242 11242
expect sim/aircraft/parts/acf_geardmp[2] 11242 11242
""")

# Since 1.20 the plugin trims X-Plane's power limit (0.70 to 1.12) and fuel map
# (0.6 to 2.0) until the engine matches the handbook deck. This host's engine
# does not answer, so a trim runs to its stop: expect its range, not one value.
# Exact values still apply wherever the plugin must hand the originals back.
run("mismatch", """
wait 0.2
expect @active 0 0
expect @aircraft_match 0 0
expect sim/aircraft2/engine/max_power_limited_watts 160325 160325
""", "Cirrus SR22.acf")
# The fixture uses rad/s. Check both blade stops at the same shaft
# speed, then verify the low and high plateaus and two intermediate points.
dead = "0.2846 0.2866" if VERSION >= 138 else "0.379 0.381"
blade_travel = "".join(f"""
set sim/flightmodel2/engines/prop_pitch_deg[0] {angle}
set sim/flightmodel/engine/ENGN_tacrad[0] {speed}
wait 0.1
expect @coupled 0 0
expect @windmill_loss {band}
expect sim/aircraft2/engine/engine_friction_ratio {band}
""" for angle, speed, band in [
    (6.5, 220, dead), (6.5, 140, "0.379 0.381"), (6.5, 180, "0.348 0.350"),
    (6.5, 196.34954, "0.319 0.321"), (7.25, 220, dead), (8., 220, dead),
    (8.75, 220, dead), (16., 220, dead), (23.1, 260, "0.279 0.281"), (23.1, 220, dead),
]) if VERSION >= 138 else ""
run("windmill", f"""
wait 0.2
expect @windmill_loss 0 0
expect sim/aircraft2/engine/engine_friction_ratio 1 1
set sim/flightmodel/failures/onground_any 0
set sim/flightmodel/engine/ENGN_running[0] 0
set sim/flightmodel/engine/ENGN_FF_[0] 0
set sim/flightmodel/engine/ENGN_tacrad[0] 220
wait 0.1
expect @windmill_loss {dead}
expect sim/aircraft2/engine/engine_friction_ratio {dead}
expect @coupled 0 0
{blade_travel}
set sim/time/paused 1
wait 0.1
expect sim/aircraft2/engine/engine_friction_ratio {dead}
set sim/time/paused 0
set sim/cockpit2/engine/actuators/starter_hit[0] 1
wait 0.1
expect @windmill_loss 0 0
set sim/cockpit2/engine/actuators/starter_hit[0] 0
set sim/flightmodel/failures/onground_any 1
wait 0.1
expect @windmill_loss 0 0
set sim/flightmodel/failures/onground_any 0
wait 0.1
expect @windmill_loss {dead}
set sim/flightmodel/engine/ENGN_running[0] 1
wait 0.1
expect sim/aircraft2/engine/engine_friction_ratio 1 1
set sim/flightmodel/engine/ENGN_running[0] 0
wait 0.1
expect @windmill_loss {dead}
set sim/aircraft2/engine/engine_friction_ratio .85
wait 0.1
expect @windmill_loss 0 0
set sim/time/paused 1
wait 0.1
expect sim/aircraft2/engine/engine_friction_ratio .849 .851
""")
run("lifecycle", f"""
wait 0.2
expect @version {VERSION} {VERSION}
expect @fine_stop_deg 6.49 6.51
expect @ias_active 1 1
expect sim/aircraft/overflow/acf_stall_warn_alpha 10.49 10.51
set sim/cockpit2/controls/flap_system_deploy_ratio 1
wait 0.1
expect sim/aircraft/overflow/acf_stall_warn_alpha 7.79 7.81
set sim/cockpit2/controls/flap_system_deploy_ratio 0
wait 0.1
expect @kcas 67.99 68.01
expect @kias 69.99 70.01
expect sim/cockpit2/gauges/indicators/airspeed_kts_pilot 69.99 70.01
expect sim/cockpit2/gauges/indicators/airspeed_kts_stby 69.99 70.01
expect sim/flightmodel/position/true_airspeed 34.98 34.99
set sim/flightmodel/failures/onground_any 0
set sim/flightmodel/position/alpha 120
wait 0.1
expect @ias_active 0 0
set sim/cockpit2/switches/parachute_deploy 1
wait 0.1
expect @caps_axial_pitot 1 1
expect sim/cockpit2/gauges/indicators/airspeed_kts_pilot 0 0
expect sim/cockpit2/gauges/indicators/airspeed_kts_stby 0 0
expect sim/flightmodel/position/true_airspeed 34.98 34.99
set sim/flightmodel/position/alpha 60
wait 0.1
expect @kias 33.9 34.1
set sim/operation/failures/rel_pitot 6
wait 0.1
expect @caps_axial_pitot 0 0
expect @ias_active 0 0
set sim/cockpit2/switches/parachute_deploy 0
set sim/flightmodel/position/alpha 0
set sim/flightmodel/failures/onground_any 1
set sim/operation/failures/rel_pitot 6
wait 0.1
expect @ias_active 0 0
expect sim/operation/override/override_ias 0 0
set sim/operation/override/override_ias 1
set sim/operation/failures/rel_pitot 0
wait 0.1
expect @ias_active 0 0
expect sim/operation/override/override_ias 1 1
set sim/operation/override/override_ias 0
set sim/flightmodel/failures/stat_ice 0.05
wait 0.1
expect @ias_active 0 0
set sim/flightmodel/failures/stat_ice 0
wait 0.1
expect @ias_active 1 1
expect @eis_selected 1 1
cmd @toggle_eis
expect @eis_selected 0 0
cmd @toggle_eis
expect @eis_selected 1 1
expect @active 1 1
expect @aircraft_match 1 1
expect @coupled 1 1
expect @bsfc_ratio 0.6 2
expect sim/aircraft/overflow/SFC_best_pwr_lo_recip 4.8e-8 1.6e-7
expect sim/cockpit2/engine/indicators/CHT_CYL_deg_cel[3] 153 153
expect sim/cockpit2/engine/indicators/CHT_CYL_deg_cel[4] -17.78 -17.77
expect sim/cockpit2/engine/indicators/EGT_CYL_deg_cel[5] -17.78 -17.77
expect @governor_rpm 2500 2500
expect @throttle_cmd 0.914 0.915
expect sim/flightmodel/engine/POINT_pitch_deg_use[0] 15.99 16.01
expect @cruise_valid 1 1
expect @cruise_ktas 143.99 144.01
expect @cruise_pct 65.99 66.01
expect @cruise_gph 10.99 11.01
expect @max_power_isa_gph 16.99 17.01
expect @oil_qt 5.79 5.80
expect @power_loss 0.02 0.08
expect sim/aircraft2/engine/max_power_limited_watts 103000 176000
cmd @monitor
cmd @service
wait 0.1
expect @since_service_h 52 53
expect @wear 0.5 0.51
set sim/time/paused 1
wait 0.1
expect @active 1 1
expect sim/operation/override/override_throttles 1 1
expect sim/operation/override/override_prop_pitch 1 1
expect @bsfc_ratio 0.6 2
expect sim/cockpit2/engine/indicators/CHT_CYL_deg_cel[4] -17.78 -17.77
expect sim/aircraft2/engine/max_power_limited_watts 103000 176000
set sim/time/paused 0
wait 0.1
expect @active 1 1
expect sim/operation/override/override_prop_pitch 1 1
set sim/operation/prefs/replay_mode 1
wait 0.1
expect @active 0 0
expect sim/operation/override/override_throttles 0 0
expect sim/aircraft/overflow/acf_stall_warn_alpha 11 11
expect sim/operation/override/override_ias 0 0
expect @bsfc_ratio 1 1
expect sim/aircraft/overflow/SFC_best_pwr_lo_recip 7.99e-8 8.01e-8
expect sim/operation/override/override_prop_pitch 0 0
expect sim/cockpit2/engine/indicators/CHT_CYL_deg_cel[4] 154 154
expect sim/cockpit2/engine/indicators/EGT_CYL_deg_cel[5] 605 605
expect sim/aircraft2/engine/max_power_limited_watts 160325 160325
set sim/operation/prefs/replay_mode 0
wait 0.1
expect @active 1 1
set @enabled 0
wait 0.1
expect @active 0 0
expect sim/aircraft2/engine/max_power_limited_watts 160325 160325
set @enabled 1
wait 0.1
expect @active 1 1
set sim/flightmodel/engine/ENGN_thro[0] 1
wait 0.1
expect @governor_rpm 2700 2700
expect sim/flightmodel/engine/ENGN_thro_use[0] 1 1
set sim/flightmodel/engine/ENGN_thro[0] 0.80
set sim/flightmodel/engine/ENGN_running[0] 0
set sim/flightmodel/engine/ENGN_tacrad[0] 0
set sim/flightmodel/failures/onground_any 1
set sim/flightmodel/position/groundspeed 0
wait 0.2
expect @parked 1 1
cmd @sample_left
cmd @sample_right
cmd @sample_left_collector
set sim/operation/failures/rel_fuel_water 6
cmd @sample_right_collector
cmd @sample_gascolator
cmd @dipstick
cmd @inspect
wait 1
expect @sample_count 4 4
expect @dipstick_out 1 1
expect @inspected 1 1
wait 2.2
expect @sample_count 5 5
expect @water_samples 2 2
expect sim/operation/failures/rel_fuel_water 6 6
set sim/operation/failures/rel_fuel_water 0
cmd @dipstick
expect @dipstick_out 0 0
set sim/flightmodel/engine/ENGN_tacrad[0] -0.000024
wait 0.2
expect @active 1 1
expect @rpm 0 0
expect @parked 1 1
cmd @top_up
expect @oil_qt 7 7
expect @since_service_h 52 53
cmd @service
expect @since_service_h 0 0
expect @wear 0 0
expect @fouling 0 0
expect @hours 110 111
expect @state_ok 1 1
expect sim/flightmodel/engine/ENGN_thro[0] 0.799 0.801
expect sim/flightmodel/engine/ENGN_mixt[0] 0.799 0.801
""")
run("mixture", """
wait 0.2
set sim/flightmodel/engine/ENGN_mixt[0] 0.50
wait 0.1
expect @bsfc_ratio 0.6 2
expect sim/aircraft/overflow/SFC_best_eco_hi_recip 4.8e-8 1.6e-7
set sim/flightmodel/engine/ENGN_mixt[0] 1
wait 0.1
expect @bsfc_ratio 0.6 2
set sim/aircraft/overflow/SFC_best_eco_hi_recip 7e-8
wait 0.1
expect @bsfc_ratio 1 1
expect sim/aircraft/overflow/SFC_best_eco_hi_recip 6.99e-8 7.01e-8
expect sim/aircraft/overflow/SFC_best_pwr_hi_recip 7.99e-8 8.01e-8
""")
run("reload", """
wait 0.1
expect @hours 110 111
expect @oil_qt 6.99 7
expect @since_service_h 0 0.01
expect @power_loss 0 0
expect sim/aircraft2/engine/max_power_limited_watts 112000 180000
""")
run("priming", """
set sim/flightmodel/engine/ENGN_running[0] 0
set sim/flightmodel/engine/ENGN_tacrad[0] 0
set sim/flightmodel/engine/ENGN_oil_temp_c[0] 60
set sim/flightmodel/engine/ENGN_mixt[0] 1
set sim/flightmodel/engine/ENGN_fuel_press_psi[0] 23
set sim/flightmodel/engine/ENGN_FF_[0] 0.00097
set sim/flightmodel/engine/ENGN_thro[0] 0.1
wait 4
expect @prime_s 3.95 4.05
set sim/flightmodel/engine/ENGN_mixt[0] 0
set sim/cockpit2/engine/actuators/starter_hit[0] 1
wait 1
expect @crank_s 0.98 1.02
expect @parked 0 0
set sim/flightmodel/engine/ENGN_running[0] 1
set sim/flightmodel/engine/ENGN_tacrad[0] 104.72
set sim/cockpit2/engine/actuators/starter_hit[0] 0
wait 0.2
expect @start_roughness 0 0
expect @prime_s 0 0
expect @power_loss 0 0
set sim/flightmodel/engine/ENGN_running[0] 0
set sim/cockpit2/engine/actuators/starter_hit[0] 1
wait 10.2
expect @starter_cooldown_s 29 30
set sim/flightmodel/engine/ENGN_running[0] 1
set sim/cockpit2/engine/actuators/starter_hit[0] 0
wait 0.2
expect @start_roughness 0.9 1
expect @power_loss 0.09 0.14
""")
# Keep the original tail transfer check at its original net thrust.
# The installed combination is tested independently below.
run("wash", """
set @tune/prop_loss 0
wait 0.2
set sim/flightmodel/position/true_airspeed 48
set sim/weather/rho 1
set sim/flightmodel/engine/POINT_thrust[0] 2000
set sim/flightmodel/forces/M_plug_acf -25
set sim/cockpit2/controls/flap_system_deploy_ratio 0
wait 0.3
expect @wash_nm 2100 2120
expect sim/flightmodel/forces/M_plug_acf 2075 2095
set sim/flightmodel/position/alpha 12
wait 0.2
expect @wash_nm 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/flightmodel/position/alpha 6
wait 0.2
expect @wash_nm 2100 2120
set sim/cockpit2/controls/flap_system_deploy_ratio 0.5
wait 0.2
expect @wash_nm 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/cockpit2/controls/flap_system_deploy_ratio 0
wait 0.2
expect @wash_nm 2100 2120
set sim/flightmodel/position/true_airspeed 55
set sim/flightmodel/engine/POINT_thrust[0] 1650
wait 0.2
expect @wash_nm 1510 1512
expect sim/flightmodel/forces/M_plug_acf 1485 1487
set sim/flightmodel/position/true_airspeed 45
set sim/flightmodel/engine/POINT_thrust[0] 710
set sim/cockpit2/controls/flap_system_deploy_ratio 1
wait 0.2
expect @wash_nm 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/cockpit2/controls/flap_system_deploy_ratio 0
wait 0.2
expect @wash_nm 780 782
set sim/time/paused 1
set sim/flightmodel/forces/M_plug_acf -25
wait 0.2
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/time/paused 0
wait 0.2
expect sim/flightmodel/forces/M_plug_acf 755 757
set sim/operation/prefs/replay_mode 1
wait 0.2
expect @wash_nm 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/operation/prefs/replay_mode 0
wait 0.2
expect @wash_nm 780 782
set @enabled 0
wait 0.2
expect @wash_nm 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
""")
# The host supplies 2,500 RPM and rho=1. At 48 m/s the pressure cap
# is active. At 55 m/s J=0.702277, so the 11.530 N loss leaves the
# clean tail at (1650-11.530) * 1.1 / (1+332.5/1650) N m. At 45 m/s
# use the full residual, 710 * 0.985 * 1.1. Keep the foreign -25 N m.
run("wash_installed", """
wait 0.2
expect @tune/prop_loss 0.1699 0.1701
set sim/flightmodel/position/true_airspeed 48
set sim/weather/rho 1
set sim/flightmodel/engine/POINT_thrust[0] 2000
set sim/flightmodel/forces/M_plug_acf -25
set sim/cockpit2/controls/flap_system_deploy_ratio 0
set sim/flightmodel/position/alpha 6
wait 0.3
expect @prop_loss_n 29.99 30.01
expect @wash_nm 2109.6 2109.8
expect sim/flightmodel/forces/M_plug_acf 2084.6 2084.8
set sim/flightmodel/position/true_airspeed 55
set sim/flightmodel/engine/POINT_thrust[0] 1650
wait 0.2
expect @prop_loss_n 11.52 11.54
expect @wash_nm 1499.95 1500.12
expect sim/flightmodel/forces/M_plug_acf 1474.95 1475.12
set sim/flightmodel/position/true_airspeed 45
set sim/flightmodel/engine/POINT_thrust[0] 710
set sim/cockpit2/controls/flap_system_deploy_ratio 1
wait 0.2
expect @wash_nm 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/cockpit2/controls/flap_system_deploy_ratio 0
wait 0.2
expect @prop_loss_n 10.64 10.66
expect @wash_nm 769.20 769.37
set sim/time/paused 1
set sim/flightmodel/forces/M_plug_acf -25
wait 0.2
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/time/paused 0
wait 0.2
expect sim/flightmodel/forces/M_plug_acf 744.2 744.37
set sim/operation/prefs/replay_mode 1
wait 0.2
expect @wash_nm 0 0
expect @prop_loss_n 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
set sim/operation/prefs/replay_mode 0
wait 0.2
expect @wash_nm 769.20 769.37
set @enabled 0
wait 0.2
expect @wash_nm 0 0
expect @prop_loss_n 0 0
expect sim/flightmodel/forces/M_plug_acf -25 -25
""")
label = f"[SR20 G6] Field Edition {VERSION // 100}.{VERSION % 100:02d} loaded"
if label not in (args.out / "wash/Log.txt").read_text(encoding="utf8"):
    raise RuntimeError("Startup log does not identify the tested plugin version")
run("governor_faults", """
wait 0.2
set sim/operation/failures/rel_prpcrs0 6
wait 1
expect @governor_failure 1 1
expect @blade_deg 23.09 23.11
set sim/operation/failures/rel_prpcrs0 0
set sim/operation/failures/rel_prpfin0 6
wait 2
expect @governor_failure -1 -1
expect @blade_deg 6.49 6.51
set sim/operation/failures/rel_prpfin0 0
set sim/operation/failures/rel_oilpmp0 6
wait 0.2
expect @oil_delivery 0.85 0.95
expect @power_loss 0 0
wait 8
expect @oil_delivery 0 0.02
expect @starvation 0.99 1
expect @oil_psi 0 2
expect @power_loss 0 0
expect @oil_damage 0.001 0.03
expect sim/aircraft2/engine/max_power_limited_watts 103000 176000
set @enabled 0
wait 0.1
expect sim/aircraft2/engine/max_power_limited_watts 160325 160325
expect sim/operation/failures/rel_oilpmp0 6 6
expect sim/operation/override/override_prop_pitch 0 0
""")
checks="""wait 0.2
expect @active 1 1
expect @electrics_ready 1 1
expect @accessory_connected 1 1
expect @m1_extra_a 1.27 2.20
cmd @accessory
wait 0.1
expect @accessory_connected 0 0
expect @m1_extra_a 0 0.91
cmd @accessory
wait 0.1
expect @m1_extra_a 1.27 2.20
expect @backup 0 0
expect @source_mask 3 3
expect @bat1_wh 263.9 264
expect @bat2_wh 167.9 168
expect @bat2_minutes -1 -1
expect @alt1_online 1 1
expect @alt2_online 1 1
expect @m1_volts 27.2 27.9
expect @m2_volts 28.2 28.9
expect @ess_volts 27.4 28.2
expect @bus_avionics_volts 28 28.9
expect @breakers_open 0 0
expect @fuel_imbalance 0 0
set sim/flightmodel/weight/m_fuel[0] 20
wait 0.2
expect @fuel_imbalance 3 3
set sim/flightmodel/weight/m_fuel[0] 27
wait 0.2
expect @fuel_imbalance 2 2
set sim/flightmodel/weight/m_fuel[0] 36
wait 0.2
expect @fuel_imbalance 0 0
"""
# Consumers with one feed, then the two component failures that are not breakers.
controls=[
    ("nav", "sim/operation/failures/rel_lites_nav"),
    ("strobe", "sim/operation/failures/rel_lites_strobe"),
    ("pitot", "sim/operation/failures/rel_ice_pitot_heat1"),
    ("flaps", "sim/operation/failures/rel_flap_act"),
    ("pump", "sim/operation/failures/rel_ele_fuepmp0"),
    ("fuel_qty", "sim/operation/failures/rel_g_fuel"),
    ("gea", "sim/operation/failures/rel_g_gea"),
    ("stall", "sim/operation/failures/rel_stall_warn"),
    ("roll_trim", "sim/operation/failures/rel_trim_ail"),
    ("pitch_trim", "sim/operation/failures/rel_trim_elv"),
    ("ap_servos", "sim/operation/failures/rel_auto_servos"),
    ("gia1", "sim/operation/failures/rel_g_gia1"),
    ("gia2", "sim/operation/failures/rel_g_gia2"),
    ("com1", "sim/operation/failures/rel_com1"),
    ("com2", "sim/operation/failures/rel_com2"),
    ("xpndr", "sim/operation/failures/rel_xpndr"),
    ("dme", "sim/operation/failures/rel_dme"),
    ("cabin_lights", "sim/operation/failures/rel_lites_ins"),
    ("cabin_lights", "sim/operation/failures/rel_clights"),
    ("ac_cond", "sim/operation/failures/rel_HVAC"),
    ("cabin_fan", "sim/operation/failures/rel_HVAC"),
    ("keypads", "sim/operation/failures/rel_otto"),
    ("audio", "sim/operation/failures/rel_marker"),
    ("mech_pump", "sim/operation/failures/rel_fuepmp0"),
    ("flow", "sim/operation/failures/rel_FF_ind0"),
]
assert len(re.findall(r'^        cb\("[a-z0-9_]+", "[A-Z0-9 /&]+", [A-Za-z0-9]+, [\d.]+, \d+, \d+\),$',
                      (ROOT/"crates/sr20g6-core/src/elec/mod.rs").read_text(), re.M))==47
for key,path in controls:
    checks+=f"""cmd @cb_{key}
wait 0.1
expect @cb_{key}_open 1 1
expect {path} 6 6
cmd @cb_{key}
wait 0.1
expect {path} 0 0
expect @cb_{key}_open 0 0
"""
# Two feeds: the unit goes dark only when both are out.
checks+="""
cmd @cb_pfd_a
wait 0.1
expect sim/operation/failures/rel_g_pfd 0 0
cmd @cb_pfd_b
wait 0.1
expect sim/operation/failures/rel_g_pfd 6 6
expect @breakers_open 2 2
cmd @cb_reset
wait 0.1
expect sim/operation/failures/rel_g_pfd 0 0
cmd @cb_avionics
wait 0.1
expect @bus_avionics_volts 0 0
expect sim/operation/failures/rel_xpndr 6 6
cmd @cb_avionics
wait 0.1
expect sim/operation/failures/rel_xpndr 0 0
cmd @fault_alt1_volts
wait 0.5
expect @cb_alt1_open 2 2
expect @alt1_online 0 0
expect sim/operation/failures/rel_genera0 6 6
expect @m1_volts 24 26
expect @m2_volts 28.2 28.9
cmd @cb_reset
wait 0.5
expect @alt1_online 1 1
expect sim/operation/failures/rel_genera0 0 0
cmd @short_pitot
wait 1
expect @cb_pitot_open 2 2
expect sim/operation/failures/rel_ice_pitot_heat1 6 6
cmd @cb_reset
wait 0.2
expect @cb_pitot_open 0 0
expect sim/operation/failures/rel_ice_pitot_heat1 0 0
set sim/cockpit2/electrical/generator_on[0] 0
set sim/cockpit2/electrical/generator_on[1] 0
wait 1
expect @backup 1 1
expect @source_mask 24 24
expect @m1_volts 24 26
expect @alt1_alert 0 0
set sim/cockpit2/electrical/battery_on[0] 0
wait 1
expect @backup 2 2
expect @m1_volts 0 0
expect @ess_volts 23 25
expect @bat2_minutes 30 32
set sim/cockpit2/electrical/battery_on[0] 1
set sim/cockpit2/electrical/generator_on[0] 1
set sim/cockpit2/electrical/generator_on[1] 1
wait 1
expect @backup 0 0

cmd @cb_pump
set sim/time/paused 1
wait 0.1
expect sim/operation/failures/rel_ele_fuepmp0 0 0
set sim/time/paused 0
wait 0.1
expect sim/operation/failures/rel_ele_fuepmp0 6 6
set @enabled 0
wait 0.1
expect sim/operation/failures/rel_ele_fuepmp0 0 0
set @enabled 1
wait 0.2
expect @cb_pump_open 0 0
set sim/time/paused 1
wait 0.1
expect sim/cockpit2/electrical/plugin_bus_load_amps[0] 1.27 2.20
set sim/time/paused 0
wait 0.1
expect sim/cockpit2/electrical/plugin_bus_load_amps[0] 1.27 2.20
set sim/operation/failures/rel_ele_fuepmp0 3
cmd @cb_pump
wait 0.1
expect @cb_pump_blocked 1 1
cmd @cb_reset
expect sim/operation/failures/rel_ele_fuepmp0 3 3
"""
run("electric",checks)

state.write_text("1 corrupt\n")
run("bad_state", """
wait 0.1
expect @state_ok 0 0
""")
assert state.read_text() == "1 corrupt\n"
