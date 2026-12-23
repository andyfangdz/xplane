"""Exercise the installed reserve and MCU through the compiled aircraft plugin.

The host does not render the G1000. These check the feed, bus-failure
adapter and standby state. The simulator card also checks display draws.
"""
from headless_breakers import COLD


BAT2 = """wait 4
set sim/cockpit2/electrical/generator_on[0] 0
set sim/cockpit2/electrical/generator_on[1] 0
set sim/cockpit2/electrical/battery_on[0] 0
set sim/cockpit2/switches/avionics_power_on 0
wait 1
expect @source_mask 16 16
expect @backup 2 2
expect @ess_volts 23 25
expect @pfd_powered 1 1
expect @mfd_powered 0 0
expect @bat2_relay 1 1
"""
RESTORE = """set sim/cockpit2/electrical/battery_on[0] 1
wait 1
set sim/cockpit2/electrical/generator_on[0] 1
set sim/cockpit2/electrical/generator_on[1] 1
wait 3
expect @backup 0 0
expect @ess_volts 27 28.5
expect @pfd_powered 1 1
expect sim/operation/failures/rel_esys3 0 0
"""


def scenarios(host):
    host.run("selected_sensor", """wait 3
expect @adc_source 1 1
expect @ahrs_source 1 1
expect @sensor_compare 0 0
cmd @cb_adahrs1
wait 1
expect @sensor_compare 31 31
expect @eis_power_pct -1 -1
cmd sim/GPS/g1000n1_softkey3
cmd sim/GPS/g1000n1_softkey4
wait 1
expect @adc_source 2 2
expect @ahrs_source 1 1
expect @adc_source_mfd 1 1
expect @eis_power_pct 1 100
cmd sim/GPS/g1000n1_softkey7
wait 1
expect @ahrs_source 2 2
cmd @cb_adahrs1
wait 1
expect @sensor_compare 0 0
cmd sim/GPS/g1000n1_softkey3
cmd sim/GPS/g1000n1_softkey6
cmd sim/GPS/g1000n1_softkey11
wait 1
expect @ahrs_source 1 1
expect @adc_source 1 1
""")
    # A blocked pitot returns the gauges to the simulator. Only the test
    # host supplies synthetic readings, never a live flight.
    host.run("sensor_comparison", """wait 3
expect @sensor_compare 0 0
set sim/operation/failures/rel_pitot2 6
wait 0.2
expect @ias_active 0 0
set sim/cockpit2/gauges/indicators/airspeed_kts_pilot 120
set sim/cockpit2/gauges/indicators/airspeed_kts_copilot 112
wait 1
expect @sensor_compare 256 256
set sim/cockpit2/gauges/indicators/airspeed_kts_copilot 113
set sim/cockpit2/gauges/indicators/roll_AHARS_deg_copilot 8
wait 1
expect @sensor_compare 4096 4096
set sim/operation/failures/rel_g_arthorz_2 6
wait 1
expect @sensor_compare 28 28
""")
    host.run("receiver_practice", """wait 3
expect @gps_sources 3 3
expect @gps_solution 3 3
cmd @fault_gps1
wait 1
expect @gps_sources 2 2
expect @gps_solution 2 2
expect @cas_message_active 1 1
expect sim/operation/failures/rel_gps 0 0
cmd @fault_gps2
wait 1
expect @gps_solution 0 0
expect @cas_message_active 11 11
expect sim/operation/failures/rel_gps 6 6
expect sim/operation/failures/rel_gps2 0 0
set sim/time/paused 1
cmd @fault_gps1
wait 1
expect @fault_gps1 1 1
expect sim/operation/failures/rel_gps 6 6
set sim/time/paused 0
wait 1
expect sim/operation/failures/rel_gps 6 6
cmd @fault_gps1
wait 1
expect @gps_sources 1 1
expect @gps_solution 1 1
expect @cas_message_active 2 2
expect sim/operation/failures/rel_gps 0 0
cmd @cb_gia1
wait 1
expect @gps_solution 0 0
expect @cas_message_active 14 14
expect sim/operation/failures/rel_gps 6 6
cmd @cb_reset
wait 1
expect @gps_solution 3 3
expect sim/operation/failures/rel_gps 0 0
expect @cas_message_active 0 0
""")
    host.run("native_position_loss", """wait 3
set sim/operation/failures/rel_gps 6
wait 1
expect @gps_sources 2 2
expect @gps_solution 0 0
expect @cas_message_active 9 9
expect @fuel_range_nm -1 -1
cmd @cb_reset
wait 1
expect sim/operation/failures/rel_gps 6 6
set sim/operation/failures/rel_gps 4
cmd @fault_gps1
cmd @fault_gps2
wait 1
expect @gps_solution 0 0
expect sim/operation/failures/rel_gps 4 4
cmd @cb_reset
wait 1
expect sim/operation/failures/rel_gps 4 4
expect @gps_solution 3 3
""")
    # Pilot selector positions. No PTT, radio tuning or audio commands.
    route = "cockpit2/radios/actuators/audio_"
    panel = {route+k: ("int", v) for k, v in (
        ("com_selection", 7), ("selection_com_auto", 0), ("selection_com1", 0),
        ("selection_com2", 1), ("selection_nav1", 0), ("selection_nav2", 1))}
    selected = "".join(f"expect sim/{k} {v} {v}\n" for k, (_, v) in panel.items())
    backup = f"""expect @audio_powered 0 0
expect @audio_direct 1 1
expect @audio_selection_blocked 0 0
expect sim/{route}com_selection 6 6
expect sim/{route}selection_com1 1 1
expect sim/{route}selection_com2 0 0
expect sim/{route}selection_nav2 0 0
"""
    host.run("audio_panel_com1_bypass", """wait 3
expect @audio_powered 1 1
expect @audio_direct 0 0
""" + selected + """cmd @cb_audio
wait 1
expect sim/operation/failures/rel_marker 6 6
""" + backup + """cmd @cb_com1
wait 1
expect sim/operation/failures/rel_com1 6 6
""" + backup + """cmd @cb_com1
wait 1
expect sim/operation/failures/rel_com1 0 0
""" + backup + """cmd @cb_audio
wait 1
expect @audio_powered 1 1
expect @audio_direct 0 0
""" + selected + BAT2 + backup + RESTORE + """set sim/cockpit2/switches/avionics_power_on 1
wait 1
expect @audio_direct 0 0
expect @audio_powered 1 1
""" + selected, seeds=panel)
    host.run("audio_panel_external_selector", """wait 3
cmd @cb_audio
wait 1
""" + backup + f"""set sim/{route}com_selection 7
wait 1
expect @audio_selection_blocked 1 1
expect @audio_direct 0 0
expect sim/{route}com_selection 7 7
cmd @cb_audio
wait 1
expect @audio_selection_blocked 0 0
expect sim/{route}com_selection 7 7
expect sim/{route}selection_nav2 0 0
""", seeds=panel)
    host.run("trim_motor_no_current_after_stop", """wait 2
expect @cb_pitch_trim_amps 0 0
expect @cb_roll_trim_amps 0 0
set sim/cockpit2/controls/elevator_trim 0.05
set sim/cockpit2/controls/aileron_trim 0.05
wait 0.02
expect @cb_pitch_trim_amps .95 1.05
expect @cb_roll_trim_amps .75 .85
wait 0.02
expect @cb_pitch_trim_amps 0 0
expect @cb_roll_trim_amps 0 0
""", dt=.02)
    # Only the synthetic host writes transmitter status. The installed
    # aircraft passively observes it. Never send a PTT command.
    transmit = {"atc/com1_tx": ("int", 0), "atc/com2_tx": ("int", 0)}
    host.run("dual_transmit_loads", """wait 5
expect @cb_com1_amps .28 .32
expect @cb_com2_amps .28 .32
expect @cb_evs_amps 0 .001
set sim/atc/com2_tx 1
wait 2
expect @cb_com2_amps 4 4.5
expect @cb_com1_amps .28 .32
cmd @cb_com2
wait 1
expect @cb_com2_amps 0 0
expect @cb_gia2_amps .9 1.1
set sim/atc/com2_tx 0
cmd @cb_com2
wait 1
expect @cb_com2_amps .28 .32
""" + BAT2 + """expect @cb_com1_amps .32 .37
expect @cb_com2_amps 0 0
expect @bat2_amps -3.8 -3.5
set sim/atc/com1_tx 1
wait 4
expect @cb_com1_amps 4.6 5.1
expect @cb_com2_amps 0 0
expect @bat2_amps -9 -8
expect @bat2_minutes 8 12
expect @breakers_open 0 0
set sim/atc/com1_tx 0
wait 2
expect @bat2_amps -3.8 -3.5
expect @bat2_minutes 29 31
""", seeds=transmit)
    for name, command, seeds, lo, hi in (
        ("pfd_endurance", "", {}, 1800, 1860),
        ("pfd_cold_load", "", {"weather/aircraft/temperature_ambient_deg_c": ("float", -20)}, 1620, 1680),
        ("pfd_shed_radios", "cmd @cb_com1\ncmd @cb_gia1\n", {}, 3660, 3720),
    ):
        result = host.run(name, BAT2 + command + f"""wait 1
trace reserve.tsv 1 @pfd_powered @bat2_charge_pct @bat2_minutes @ess_volts @bat2_amps @source_mask @bat2_relay
wait {hi}
trace_off
expect @electrics_interruptions 0 0
expect @backup 3 3
expect @bat2_minutes -1 -1
expect @bat2_relay 0 0
expect @bat2_charge_pct 0 0
expect @bat2_available 0 0
expect @bat2_volts 22.7 22.9
expect @ess_volts 0 0.2
expect @pfd_powered 0 0
expect @standby_on_battery 1 1
expect sim/operation/failures/rel_esys3 6 6
""" + RESTORE + """expect @standby_on_battery 0 0
expect @bat2_amps 1 10.5
expect @bat2_charge_pct 0.01 1
expect @bat2_relay 1 1
""", seeds=seeds, dt=.1)
        rows = result.trace("reserve.tsv")
        end = next((i for i, r in enumerate(rows) if r[1] == 0), len(rows))
        result.need(len(rows) >= hi and lo <= end < hi, f"PFD power lost at sample {end}")
        result.need(abs(rows[0][3] - end/60.) < 2., "initial estimate disagrees with actual endurance")
        result.need(all(r[6] == 16 and r[7] == 1 and r[5] < 0 for r in rows[:end]), "unexpected source")
        floor = 18.5
        result.need(all(r[4] >= floor for r in rows[:end]), "unrealistic voltage near depletion")
        result.need(all(r[1] == 0 for r in rows[end:]), "display came back before power restored")
        result.need(all(b[2] <= a[2] for a, b in zip(rows, rows[1:])), "uncommanded recharge")

    host.run("reserve_switches_pause_and_recharge", BAT2 + """expect @bat2_minutes 30 32
wait 899
expect @bat2_minutes 14 17
expect @bat2_charge_pct 49 55
set sim/time/paused 1
wait 120
set sim/time/paused 0
wait 0.5
expect @bat2_minutes 14 17
set sim/cockpit2/electrical/battery_on[1] 0
wait 300
expect @bat2_minutes -1 -1
cmd @cb_reset
set sim/cockpit2/electrical/battery_on[1] 1
wait 2
expect @bat2_minutes 14 17
expect @bat2_charge_pct 49 55
""" + RESTORE + """expect @bat2_amps 1 10.5
expect @bat2_minutes -1 -1
wait 120
expect @bat2_charge_pct 56 85
""", dt=.1)

    host.run("convenience_lights_selector_doors_and_timeout", """wait 2
expect @cabin_light_mode 1 1
expect @dome_lit 0 0
set sim/cockpit2/switches/door_open_ratio[0] 1
wait 1
expect @dome_lit 1 1
expect @steps_lit 1 1
expect @baggage_lit 0 0
set sim/cockpit2/switches/door_open_ratio[1] 1
set sim/cockpit2/switches/door_open_ratio[0] 0
set sim/cockpit2/switches/door_open_ratio[2] 1
wait 1
expect @steps_lit 1 1
expect @baggage_lit 1 1
cmd @cabin_light_off
wait 1
expect @cabin_light_mode 0 0
expect @baggage_lit 0 0
expect @steps_lit 0 0
expect @dome_lit 0 0
set sim/cockpit2/switches/door_open_ratio[1] 0
cmd @cabin_light_on
wait 1
expect @cabin_light_mode 2 2
expect @dome_lit 1 1
expect @steps_lit 0 0
expect @baggage_lit 1 1
cmd @cb_conv_lights
wait 1
expect @cb_conv_lights_amps 0 0
expect @dome_lit 0 0
expect @baggage_lit 0 0
cmd @cb_conv_lights
cmd @cabin_light_auto
wait 1
expect @dome_lit 0 0
expect @baggage_lit 1 1
set sim/cockpit2/electrical/battery_on[0] 0
set sim/cockpit2/electrical/battery_on[1] 0
set sim/cockpit2/electrical/generator_on[0] 0
set sim/cockpit2/electrical/generator_on[1] 0
wait 120
expect @conv_remaining_s 56 62
expect @baggage_lit 1 1
wait 63
expect @conv_remaining_s 0 0
expect @baggage_lit 0 0
set sim/cockpit2/switches/door_open_ratio[0] 1
wait 1
expect @dome_lit 1 1
expect @baggage_lit 1 1
expect @ground_lit 1 1
expect @halo_level 0.19 1
expect @wingtip_remaining_s 58 60
cmd @cb_conv_lights
wait 1
expect @halo_level 0 0
expect @ground_lit 0 0
cmd @cb_conv_lights
wait 56
expect @ground_lit 1 1
expect @halo_level 0.19 1
wait 3
expect @halo_level 0 0
expect @ground_lit 0 0
expect @steps_lit 1 1
expect @dome_lit 1 1
set sim/cockpit2/electrical/battery_on[1] 1
wait 1
expect @halo_level 0 0
set sim/cockpit2/electrical/battery_on[0] 1
wait 1
expect @halo_level 0.19 1
expect @ground_lit 0 0
cmd @cabin_light_off
wait 1
expect @halo_level 0 0
""", dt=.1)

    host.run("mcu_fuse_survives_breaker_reset", """wait 2
cmd @cabin_light_on
wait 1
expect @dome_lit 1 1
cmd @short_conv_lights
wait 2
expect @cb_conv_lights_open 2 2
expect @fuses_open 1 1
expect @fuse_conv_open 1 1
expect @dome_lit 0 0
expect @bus_conv_volts 0 0.1
expect @ess_volts 27 28.5
cmd @short_conv_lights
cmd @cb_conv_lights
wait 1
expect @cb_conv_lights_open 0 0
expect @bus_conv_volts 0 0.1
expect @fuse_conv_open 1 1
expect @fuse_conv_amps -0.01 0.01
expect @dome_lit 0 0
cmd @cb_reset
wait 1
expect @fuses_open 0 0
expect @bus_conv_volts 27 28
expect @dome_lit 1 1
expect @pfd_powered 1 1
""")

    host.run("essential_diode_backfeed", BAT2 + """expect @m2_volts 0 0.1
cmd @fault_diode
wait 2
expect @source_mask 16 16
expect @m1_volts 0 0.1
expect @m2_volts 22 25
expect @bat2_amps -12 -5
expect @bat2_minutes 5 18
cmd @cb_reset
wait 2
expect @m2_volts 0 0.1
expect @bat2_amps -4 -2
expect @bat2_minutes 29 32
""")

    host.run("alt1_trip_and_caution_delay", """wait 5
cmd @fault_alt1_volts
wait 1
expect @cb_alt1_open 2 2
expect @fuses_open 0 0
expect @alt1_online 0 0
expect @m1_volts 23 26.5
expect @m2_volts 28 29
wait 17
expect @alt1_alert 0 0
wait 3
expect @alt1_alert 2 2
cmd @cb_reset
wait 3
expect @alt1_online 1 1
expect @alt1_alert 0 0
""")

    # Isolate the voltage term with ALT 1 at zero output in both states.
    host.run("alt1_inhibited_on_ground_power", """wait 1
cmd @ground_power
wait 25
expect @external_relay 1 1
expect @alt1_amps 0 0
expect @m1_volts 27 28.1
expect @alt1_alert 0 0
""", seeds=COLD)
