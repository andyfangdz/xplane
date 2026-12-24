# SR20 G6 cockpit and indications

This simulator model uses the [Perspective+ SR20 POH, P/N 11934-005,
Reissue A](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=30)
with the optional MD302 standby instrument. It has no flight-planning or training approval.

## What changes in the cockpit

The native X-Plane X1000 drives the PFD, MFD, keyboard, autopilot controls,
display backup, pop-outs and page selection. The plugin draws the
[SR20 engine instruments](eis.md) and handles their softkeys. With both
displays in normal operation, press **Engine** on the MFD to
switch between the compact strip beside the map and the full-page layout.
On the full page, **Assist** enables EGT peak tracking. **Fuel-W&B** opens
the totalizer editor. **W&B** opens the [weight and balance calculator](weight-balance.md).

In the 1.39 trial, **DISPLAY BACKUP** puts the narrow engine strip on
each combined display. Use **Engine → System** on either screen to see
fuel calculations, bus voltages, currents and hours. **Back** leaves
System and the Engine submenu. The two screens have separate menus.
The native [SENSOR keys](eis.md#sensor-selection) select attitude and
air data separately. Key 12 opens the [alert list](cas.md#system-messages-in-139).

To compare with the
original X1000, choose **Plugins → SR20 G6 → Toggle four-cylinder MFD
engine instruments**.

The MFD gauges and the plugin window read cylinders 1–4 and convert measured
fuel mass at 6 lb/US gal. The SR20 fuel calculations use the simulator's
totalizer registers independently of the tank senders. The engine log shows measured shaft power
relative to 215 hp alongside the interpolated POH cruise percentage.
Those percentages can differ.

### Cockpit controls

The following controls are part of the aircraft's OBJ8 and XLua files.
They remain available when the custom MFD gauges are hidden.

* **Circuit breakers.** All 47 breakers sit on the left side of the
  centre console in the SR20 layout. Click a cap to pull or reset it; a
  pulled cap stands out. See [the breaker panel](geometry.md#breaker-panel)
  and [electrics.md](electrics.md).
* **MD302 standby.** Trial 1.38 adds a two-pane display with its own
  power supply and a rotary control with a centre push. Both panes
  share the module's feeds and backup battery. See the
  [Standby attitude module](electrics.md#standby-attitude-module).

* **Fuel selector.** Turn the selector between LEFT and RIGHT using its
  outer handle. Before selecting either OFF position, click the small
  raised release on the selector or bind `sr20g6/field/fuel_release`.
  This lifts the release for one selector movement or five seconds of
  simulator time, whichever comes first. The time window is a mouse
  accommodation. The two dedicated OFF commands also require the release.
  Check `sr20g6/field/fuel_guard_open` for the latch state. See
  [POH 7-40](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=266).
* **Alternate induction air.** Drag the upper ALT AIR knob on the pilot's
  side of the center console. Crossing half travel commands the simulator's
  alternate air on or off for engine 1. The standard
  `sim/altair/alternate_air_on_1` and `sim/altair/alternate_air_off_1`
  commands also move the knob. The separate push-to-unlock action in
  [POH 7-32](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=258)
  is simplified to a drag. For an optional exercise select **Engine start
  and run-up observations → Simulate restricted intake** with the simulator
  active. The exercise scales the engine-side opening to 75% of the normal
  command until ALT AIR is selected. X-Plane computes pressure, fuel flow
  and power. This imposed restriction demonstrates the direction of change.
  Its magnitude is an exercise setting with no claim of POH calibration.
  Use **Clear intake restriction** or **Reset local faults** to end it.
  The corresponding toggle is `sr20g6/field/intake_blockage`.
* **Alternate static source.** Click the lower light-faced pull knob below
  the ELT panel or use `sim/ice/alternate_static_port`. Its position
  follows the simulator's alternate static air ratio. The
  [airspeed model](airspeed.md) uses that ratio independently of induction
  air. The added knob is a visual approximation of the control described
  in [POH 7-67](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=293).
* **Yoke switches.** Either red button commands AP disconnect and pitch
  trim interrupt (`sim/autopilot/ap_disc_trim_interrupt`). Hold a sector of either trim hat
  for electric pitch down or up and aileron trim left or right. The
  central grip still drags in pitch and roll. The [yoke animation](geometry.md#side-yokes-in-138)
  shows the red cap moving in and the trim hat tilting. Both sides show
  the same switch state because the native command contains no information
  about which hand operated it. The estimated button stroke is 1.25 mm.
  The trim hat moves 8° on each axis. These indicate a **request**. A
  pulled breaker can prevent the motor turning while the switch is pressed.
  [XLua command wrappers](https://github.com/X-Plane/XLua/blob/master/README.md#commands)
  observe presses and releases. X-Plane handles the servo response.
* **Baggage door.** The round latch at the aft edge of the left baggage
  door toggles door 3. Its click area moves with the door. Use
  `sim/flight_controls/door_toggle_3` if an exterior view does not support
  cockpit clicking. There is no separate lock or key simulation.
* **TO/GA.** Click the left end of the moving power lever for
  `sim/autopilot/take_off_go_around`. X-Plane handles mode transitions.
  See the [1.38V pitch and arming changes](#takeoff-and-go-around-in-138v).
* **VNV.** The panel lamp follows geometric VNAV path status. Armed and
  captured both light the lamp at the instrument dimmer setting.

### Switches and markings

* **Boost pump** uses one ON/OFF rocker. Both the visible and clickable meshes
  travel between the two outer stops. Repeated OFF selections keep the pump
  off. There is no separate prime position. The donor's up/down and dedicated
  boost/off bindings remain usable. The animation follows the native electric
  pump switch, including hardware input. See POH 7-40.
* **INSTRUMENT** fully counterclockwise selects day mode. Both screens use
  rheostat 1 with automatic sunlight compensation and retain their original
  electrical buses. The day setting varies between 80% at −6° sun elevation
  and 100% at +6°. Turning the knob clockwise enters the dimmer night range.
  For knob fraction `k`, screen setting is `0.12 + 0.50 k` and indicator setting
  is `0.10 + 0.90 k`. These are estimates of the behavior in POH 7-56.
* **Flap lights** read actuator position, with a tolerance of 0.001 of travel
  at the UP, 50% and 100% detents. The lights stay dark in transit.
* **Bolster panel** has two [blank panels](cabin_details.md) replacing the
  donor's inspection light and five anti-ice switches. Their manipulators and XLua
  TKS commands are removed. Three inert XLua switch datarefs remain for
  compatibility with the donor sound bank. Pitot heat remains operational.
* **Placards** follow [Figure 2-4](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=53).
  The console shows 28 usable US gallons per side and the five published
  maximum-power fuel flows. Maneuvering and CAPS markings show 133 KIAS.
  The donor's altitude-dependent speed placard is removed. The bolster
  placard prohibits known icing. Text is condensed to fit the donor UVs.
* **Left panel** carries the registration plate below the category placard and
  the SR20 badge beside the ignition key. The registration is `acf/_tailnum`
  of the aircraft being converted, the number painted on the donor's fuselage.
  It is part of the texture. It does not follow a change made in X-Plane.

### Cockpit control audit

`tools/sr20g6/cockpit_audit.py <package>` reads the cockpit object the
ACF flags for clicks, lists every manipulator (type, command or dataref,
centre after static animation offsets) and checks that each target is a
command or writable dataref that X-Plane, the converted XLua scripts or
the plugin provides. It then maps every control the POH normal and
emergency checklists use to a manipulator, and exits 1 on a gap.
`tests/test_cockpit_audit.py` pins the checklist and runs the audit
with `SR20_AIRCRAFT` set to a built package. The S build has 272
manipulators and 36 checklist entries. The T conversion adds five
manipulators and requires eight individual ventilation checks.

| Control | POH | Manipulator | Target | Centre (m) |
| --- | --- | --- | --- | --- |
| BAT 1 switch | 4 Before Starting Engine | command_switch_up_down ×1 | `sim/electrical/battery_1_on` | -0.425 1.475 -0.859 |
| BAT 2 switch | 4 Before Starting Engine | command_switch_up_down ×1 | `sim/electrical/battery_2_on` | -0.439 1.475 -0.859 |
| ALT 1 switch | 4 Before Starting Engine; 3A ALT 1 caution | command_switch_up_down ×1 | `sim/electrical/generator_1_on` | -0.410 1.475 -0.859 |
| ALT 2 switch | 4 Before Starting Engine; 3A ALT 2 caution | command_switch_up_down ×1 | `sim/electrical/generator_2_on` | -0.395 1.475 -0.859 |
| AVIONICS switch | 4 Before Taxiing; 3 smoke and fume | command_switch_up_down ×1 | `sim/systems/avionics_on` | -0.380 1.475 -0.859 |
| Ignition / starter key | 4 Starting Engine; 3 engine failure | command_knob ×1 | `sim/ignition/ignition_up_1` | -0.515 1.528 -0.884 |
| Throttle | 4 throughout | drag_axis ×1 | `sim/cockpit2/engine/actuators/throttle_beta_rev_ratio[0]` | 0.016 1.285 -0.425 |
| Mixture | 4 throughout; 3 engine fire | drag_axis ×1 | `sim/cockpit2/engine/actuators/mixture_ratio[0]` | 0.040 1.237 -0.434 |
| Fuel selector | 4 Before Starting Engine; 3 engine failure | command_knob ×1 | `laminar/sr22/fuel_sel_right` | -0.002 1.232 -0.354 |
| Fuel selector OFF release | 7-40; 3 engine fire | command ×1 | `sr20g6/field/fuel_release` | -0.010 1.240 -0.363 |
| Boost pump | 4 Before Takeoff; 3 engine partial power loss | command_switch_up_down ×1 | `laminar/sr22/switch/boost_pump_up` | -0.033 1.220 -0.454 |
| Flaps | 4 Before Takeoff, Landing | command_knob ×1 | `sim/flight_controls/flaps_down` | 0.035 1.261 -0.640 |
| Pitot heat | 4 Before Takeoff; 3 unintentional icing | command_switch_up_down ×1 | `sim/ice/pitot_heat0_on` | -0.299 1.475 -0.859 |
| Alternate induction air | 3 engine partial power loss; 7-32 | drag_axis ×1 | `laminar/sr22/alt_air_pull` | -0.105 1.159 -0.962 |
| Alternate static source | 3A static source blocked; 7-67 | command ×1 | `sim/ice/alternate_static_port` | -0.105 1.013 -0.927 |
| Parking brake | 4 Before Starting Engine, Shutdown | command ×1 | `sim/flight_controls/park_brake_valve_toggle` | -0.329 1.314 -0.826 |
| CAPS handle | 3 CAPS deployment | command ×1 | `sr20g6/caps/pull_handle` | 0.000 2.026 -0.169 |
| CAPS cover and pin | 4 Preflight; 3 CAPS deployment | command ×2 | `sr20g6/caps/toggle_pin` | -0.085 1.955 -0.169 |
| Autopilot engage | 4 Climb; 3A autopilot | command ×1 | `sim/GPS/g1000n1_ap` | -0.018 1.355 -0.689 |
| Autopilot lateral modes | 4 Climb | command ×2 | `sim/GPS/g1000n1_nav` | -0.035 1.338 -0.679 |
| Autopilot vertical modes | 4 Climb | command ×2 | `sim/GPS/g1000n1_flc` | 0.034 1.360 -0.693 |
| Autopilot LVL | 3 spatial disorientation | command ×1 | `sim/autopilot/return_to_level` | -0.001 1.355 -0.689 |
| AP disconnect / trim interrupt | 3A autopilot or trim failure | command ×2 | `sim/autopilot/ap_disc_trim_interrupt` | 0.495 1.570 -0.656 |
| Electric pitch trim | 4 Before Takeoff; 3A trim failure | command ×2 | `sim/flight_controls/pitch_trim_up_elec` | 0.493 1.550 -0.616 |
| Electric roll trim | 3A trim failure | command ×2 | `sim/flight_controls/aileron_trim_left` | 0.483 1.560 -0.621 |
| NAV lights | 4 Before Taxiing | command_switch_up_down ×1 | `sim/lights/nav_lights_on` | -0.362 1.475 -0.859 |
| Strobe lights | 4 Before Takeoff | command_switch_up_down ×1 | `sim/lights/strobe_lights_on` | -0.347 1.475 -0.859 |
| Landing lights | 4 Before Takeoff | command_switch_up_down ×1 | `sim/lights/landing_01_light_on` | -0.332 1.475 -0.859 |
| INSTRUMENT dimmer | 3A flight displays too dim | axis_knob ×1 | `sim/cockpit2/switches/instrument_brightness_ratio[0]` | -0.200 1.481 -0.847 |
| Display backup | 3A display failure | command ×1 | `sim/GPS/G1000_display_reversion` | -0.100 1.697 -0.936 |
| Cabin doors | 4 Before Starting Engine | command_switch_up_down ×1 | `sim/flight_controls/door_open_1` | -0.509 1.595 0.001 |
| Cabin fan / air conditioning | 3 smoke and fume elimination | command_knob ×2 | `laminar/sr22/fan_speed_right` | 0.295 1.565 -0.850 |
| Audio panel COM select | 3A communications failure | command ×1 | `sim/audio_panel/transmit_audio_com1` | -0.044 1.312 -0.664 |
| Standby altimeter setting | 4 Before Takeoff and 7-21 | command_knob ×1 | `sr20g6/field/standby_right` | -0.290 1.381 -0.757 |
| Standby control push | 7-21 and MD302 guide | command ×1 | `sr20g6/field/standby_push` | -0.290 1.381 -0.757 |
| Circuit breakers | 3 and 3A, many | command ×47 | `sr20g6/field/cb_conv_lights` | -0.068 0.903 -0.869 |

### Cabin panel in 1.38T

Use the four buttons left of the fan and temperature knobs on the
right side of the instrument panel. The **Alerts** tab shows the
same selected mode, the floor and windshield valves, the hot-air
demand and the intake selection. The buttons below appear in their
physical order from top to bottom. The software uses the existing
button mouldings and six indicator lenses.

| Button | Floor valve | Windshield valve | Command after `sr20g6/field/` |
| --- | --- | --- | --- |
| Defrost | Closed | Open | `vent_defrost` |
| All three | Open | Open | `vent_split` |
| Panel + feet | Open | Closed | `vent_feet` |
| Panel | Closed | Closed | `vent_panel` |

The panel and armrest outlets have a direct supply. With the
temperature selector in the cool zone these outlets can still pass
air in the other modes. The two valves do not specify the flow
through individual nozzles. The simulation leaves the nozzle
openings and actual airflow unmeasured.

* Set the upper knob to OFF for ram air or select blower speed 1–3.
  Turn the lower knob clockwise for warmer air. **Heat** shows the
  modeled hot valve command as a fraction of full travel.
* With the engine running and the blower on, press the snowflake
  to request A/C. Cooling closes the hot side. Move the temperature
  knob to full cool to enable the return-arrow button
  (`vent_recirc`). Press it to recirculate and again for fresh air.
  Leaving full cool or losing cooling cancels recirculation.
* Check the lamp under the selected mode and the two lamps between
  the snowflake and return arrow. They use the aircraft's annunciator
  brightness. Loss of controller power darkens all six. The model
  retains the prior outlet selection on loss of power.

The [G6 environmental system description, 7-62 through 7-65](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=256)
is the reference for routing and operating interlocks. See the
[breaker model](electrics.md#cabin-air-in-138t) for load assumptions.
The simulation does not calculate the time required to clear glass,
remove smoke, change cabin temperature or change cabin pressure.

For a local test, `climate_view.py` records the front, click overlay
and left views in a parked, unpowered trial. `climate_card.py`
exercises the powered controls, compares the indicators and currents,
and restores the cabin settings, camera and breaker selections.
Use a dedicated simulator session. The parked check ends paused
at idle with the parking brake applied.

### Using the standby instrument in 1.38

Turn the rim of the lower knob to set the standby pressure. One step changes
the setting by 0.01 inHg or 1 mbar. The next change on the working PFD
resynchronises the two settings. A local adjustment leaves the PFD alone.
STANDBY BARO in the Systems window remains available.

Press the centre briefly to adjust brightness. Hold it for two simulator
seconds for the menu. Turn to select, press to accept. Options cover
altitude units, pressure units, aircraft symbol, attitude mask and altitude
trend. INFO shows the battery status. POWER OFF appears on internal
battery power. In the parked shutdown prompt, select ON and press to
continue, or select OFF to turn the unit off.

The corresponding command names under `sr20g6/field/` are `standby_left`,
`standby_right` and `standby_push`. The audit checks geometry and command
targets. Mouse reach, wheel direction on the user's device and VR still
need a person in the cockpit. The normal PFD and MFD keep the X1000 layout.

## Instrument configuration

| Field | Configured value | Printed pages |
| --- | --- | --- |
| Standby tape and ACF speed bands | White 62–110, green 71–164, yellow 164–201, red above 201 KIAS | 2-4 to 2-5, 7-19 to 7-20 |
| Maximum flap speeds | 150 KIAS at 50%, 110 at 100% | 2-4 |
| Single-value reference bugs | 133 maneuvering and 100 glide at 3,150 lb, 96 clean best rate at sea level, 81 obstacle clearance at 50% flaps | 3-8, 4-3 |
| RPM and rated power | 500–2,700 RPM normal, 215 hp full scale | 2-6, 2-9 |
| CHT and EGT | CHT normal 240–435 °F, caution to 465 °F. EGT normal 1,000–1,600 °F | 2-9 |
| Oil | Normal 55–95 psi with 25 and 115 psi limits. Normal 100–235 °F | 2-9 |
| MAP and fuel flow | Normal 15–29.5 inHg, nominal 0–21 US gal/h with dynamic MFD upper endpoint | 2-9 to 2-10, TPOH 21-01 p. 5 |
| Generator voltage | 24.5–32 V normal | 2-10 |

The ACF supplies fixed ranges to X-Plane. The MFD replacement draws a
green arc from the [maximum-power ISA schedule](book.md) and a cyan cruise
leaning pointer where the handbook provides a suitable fuel-flow entry.
The 35 inHg and 25 US gal/h endpoints define the scales. The MFD uses
the POH delays for RPM, alternator and battery indications. The full
electrical diagram, Garmin CAS logic and Perspective+ firmware remain
outside this simulation.

## Checks

Run `python -m unittest discover -s tools/sr20g6/tests -p test_avionics.py`
from the repository root. Set `SR20_STOCK_ACF` to the Laminar donor ACF for
the temporary package test. Set `SR20_LUA51` to a Lua 5.1 interpreter to
exercise the converted script and installed XLua namespace with mock inputs.
The tests cover both guarded OFF directions, dedicated selector commands,
release timeout, VNV status and alternate induction control synchronization.
Mock command dispatch does not verify the resulting engine response or
the accessibility of mouse and VR targets in X-Plane.
The builder requires Pillow and the Windows Arial Bold font. The procedural
inserts follow [Laminar's OBJ8 specification](https://developer.x-plane.com/article/obj8-file-format-specification/).

X-Plane 12.4.5 beta 1 cockpit captures confirmed four CHT and four EGT
bars in both MFD layouts with the map visible in compact mode. See
[the EIS checks](eis.md#simulator-checks) for conditions and limitations.
Check pop-outs, screen power, day and night lighting, display backup,
autopilot modes and rocker travel separately.

## Takeoff and go-around in 1.38V

Pressing the power-lever switch selects the native flight director.
The [Perspective+ mode table](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=422)
specifies wings level and 7° of pitch on either side of liftoff.
The [arming description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431)
uses the difference between selected and indicated altitude at
selection. The [transition after takeoff](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=432)
uses height above the ground. These are two distinct 400 ft checks.

On the first live selection with both axes in TO/GA and servos off,
V recognizes X-Plane's 13° ground or 10° airborne reference and
sets the native pitch target to 7° once. If on the ground with at least
400 ft to climb, a healthy pilot altimeter and no active or armed
altitude or approach capture, it also presses the native altitude-arm
command once. In flight X-Plane already arms altitude capture. It can
show ALTS even with just 200 ft to climb. The plugin leaves that alone.

The pilot can still change pitch using the NOSE keys. The simulator
computes and draws the bars and retains control of all flight modes.
The stock G1000 can display GA on the ground where Perspective+
shows TO. Do not infer an automatic climb-mode change, navigation
sequencing or a coupled missed approach from a matching pitch cue.

The pitch change requires a powered director, available attitude and
air data, no autopilot or flight-path override, and a writable target.
The plugin skips a mode already active at load. When the mode ends,
or the plugin releases control, it restores the saved native target
only if it still owns the value. Another writer changing the target
ends that intervention until re-enabled. The module does not write
a flight control, a servo, an annunciation or a mode bit.

## GPS and Roll Hold in the 1.39 trial

Use **Systems → Guidance** to [interrupt a receiver](eis.md#gps-failures).
With GPS navigation coupled, watch the lateral mode after the *last*
available solution is lost. In the tested en route case, GPS flashes
amber for up to ten seconds and the underlying mode changes to ROL.
The existing altitude mode and autopilot stay engaged. Restoring
reception leaves ROL selected. Check the native PFD before selecting
another mode.

The [Garmin mode description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=412)
and [Roll Hold section](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=418)
distinguish reversion from choosing roll hold while banked. The trial
requires half a second of coupled GPS navigation on the pilot side,
a working primary ADC and AHRS, and a stock shared GPS failure.
It requests the native wing leveler once. If ROL is confirmed on the
next frame and its reference matches the entry bank, it zeros that
reference once. A new lateral mode ends the flashing indication.

This intervention is inhibited during approach, vertical path,
glideslope, separate GPSS, TO/GA or suspended sequencing, at banks
over 25°, under external control overrides or when the custom
instruments are disabled. Use `gps_reversions`, `gps_revert_blocked`
and `gps_flash_s` to review a run. The two turn tests covered en route
sensitivity and altitude hold.

## AP disconnect indications in the 1.39 trial

X-Plane controls the servos and the flight director. On a normal
disconnect using the grip switch or panel AP key, the PFD shows amber
**AP**. With the
director still operating the same cell then shows green **FD**. Read
the lateral and vertical guidance on either side of that cell.

A detected automatic disconnect flashes **AP** in red and white until
the pilot acknowledges it with **AP DISC** or the electric pitch trim
switch. The warning initially uses the simulator's disconnect sound.
If the warning is still active when the native sound request ends, the
plugin repeats a short group of tones through the powered audio panel.
The waveform and cadence are estimates. The [Garmin guide, figures
7-29 and 7-30](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=435)
describes the distinction and acknowledgement.

The plugin requires the servos to have been engaged for at least
0.25 s in the same ground or airborne state, a transition to off and a corresponding failure or
roll trim input within 0.35 s. It also requires the simulator's
disconnect signal or a confirmed release following an AP equipment
failure or powered roll trim input. The selector change can cancel
X-Plane's own sound request. These times
allow for different simulator update cycles. They are implementation
choices. An unrelated power interruption or missing switch listener
can leave only the native indication.

In the `sr20g6/field/` datarefs, `ap_disc_cause` combines air data (1),
attitude (2), AP or servo failure (4), stall warning (8) and roll trim
input (16). A zero means no automatic warning is pending. Inspect
`ap_disc_age_s`, `ap_disc_events` and `ap_disc_ack` for timing and
acknowledgements. The continuation pulse counter `ap_disc_pulses`
includes muted tests. Only `ap_disc_played` counts play requests
accepted by the simulator. Neither verifies sound in a headset.

## AFCS status in the 1.39 systems trial

The status above the airspeed tape identifies a failed component. The
flashing AP cell identifies an automatic disconnect. The two can be
present together. **AP DISC** acknowledges the disconnect. It leaves
the equipment label in place until the underlying fault clears. A repair
can clear the equipment label before the pilot has acknowledged the AP
warning.

On the ground, only a matching system failure can trigger this
warning. With AP SERVOS and both GIA breakers open, equipment
status is unavailable. The label clears but the fault mask remains
and the AP warning still requires acknowledgement.

The pilot display and the combined display use the priority in
[Perspective+ table 7-6](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=437).
The mask `afcs_faults` retains every active fault. Only the highest
priority label appears. These are simulator input mappings.

| Priority, highest first | Input in this model | Label | Bit value |
| --- | --- | --- | ---: |
| System | KEYPADS / AP CTRL, AP SERVOS, native AP computer or servo group failure | AFCS | 8 |
| Pitch trim | PITCH TRIM or pitch trim failure | PTRM | 4 |
| Roll | Aileron servo failure | ROLL | 2 |
| Pitch | Elevator servo failure | PTCH | 1 |

On a powered pilot unit, an inoperative AP may still have a
servo demand stored in the X1000. The plugin asks the native pilot
selector to move from AP to FD once when a system, pitch or roll failure
coincides with that demand. It checks that the servos are off and the
demand has cleared. A trim-only fault does not issue this request.
A new powered roll trim command while the pilot AP is flying also
requests a release to FD. Electric pitch trim uses X-Plane's native
manual disconnect.
The simulator retains control of the servos and axes. The plugin
never commands engagement. An external control override prevents
the request. A refused request is counted once. A new demand is
required for another attempt while the fault persists.

Inspect `afcs_releases` for confirmed release requests and
`afcs_release_blocked` for unavailable or unconfirmed ones. A normal
native disengagement needs no plugin request. The controller may
shut the director down entirely. These indications cover the named
failures only. A stuck trim switch, physical force measurement and yaw
damper faults remain outside this model. The separate
[ELE indication](#elevator-trim-and-course-selection-on-139y) uses
X-Plane's own request.

## AFCS power-up in the 1.39 trial

The [SR20 supplement 11934-S57, section 4](https://www.manualzz.com/doc/24576729/cirrus-sr20-g6-airplane-pilot-s-operating-handbook)
describes the AFCS self-test and the two-second lamp test.
[Perspective+ table 7-6](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=437)
shows both PFT colors and the effect of interrupting servo power-up.
The model also uses SR20 AMM 22-10 (16 Jan 2020), pp. 7–8 and 28.

On the ground a power-up proceeds as follows.

| Status | Indication | Condition |
| --- | --- | --- |
| 0 | Off or equipment fault | No controller or servo supply |
| 1 | White AFCS on red | Waiting for a complete, aligned ADAHRS solution, a GIA path and functioning servos |
| 2 | Black PFT on white | Self-test in progress |
| 3 | Ten controller lamps on | Test passed. The existing instrument dimmer controls the lamps for two seconds. |
| 4 | Ordinary mode indications | The lamp test is complete. |
| 5 | White PFT on red | Failed. Restoring a display or releasing AP DISC alone cannot clear it. |

The simulator uses 0.75 seconds of valid input before starting the
white PFT. Its test requires 12 consecutive seconds of valid data.
The duration is an estimate within the maintenance manual's 10–15
second interval. Loss of solution restarts the continuous check.
A two-minute timeout, a servo fault during the check or AP DISC
during startup will fail it. The AP DISC behavior models one of the
possible outcomes described by Garmin. A new servo power cycle
is required to retry. The audio panel must be powered for the
synthesized completion or failure tone.

For a ground start with the engine already running and power present,
the aircraft assumes this check is complete. An in-flight start or
in-flight restoration of power does not start a ground test. There is
no servo motion as part of this simulation. On the pilot side while
checking or failed, the plugin can block the panel AP key and native
servos on/toggle requests on the ground. It leaves an engaged AP's
disconnect path, the electric trim switches and external controller
overrides alone. Direct mode writes and third-party engagement
commands can bypass this protection.

Read `afcs_pft_state`, `afcs_pft_age`, `afcs_pft_passes`,
`afcs_pft_failures`, `afcs_pft_alerts`, `afcs_pft_played` and
`afcs_pft_inhibits` in the Field datarefs. The [ground observer](pft_card.py)
checks the captured display and each lamp output independently of
the reported phase. The [switch test](afcs_ground.py) checks both
directions of electric pitch trim during an AP DISC hold.

## Coupled go-around and reference checks in 1.39N

This trial models an SR20 with the options described in SR20
supplement 11934-S57, section 7, pages 27–29. It changes two
autopilot settings in the trial aircraft. TO/GA can retain an already
engaged AP in flight, and X-Plane is configured to use a discrete
stall input. Neither setting establishes that the simulator implements
the complete Garmin protection logic. The plugin never engages the AP.

On a new airborne TO/GA selection, the 7° reference described above
also applies with the pilot AP already engaged. The plugin leaves
the native director, servo response and missed approach sequencing
to the simulator. The [go-around check](afcs_goaround.py) observes
the mode, actual coupling, pitch response and subsequent NOSE key
selection separately.

The [Perspective+ mode table](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=413)
and SR20 AMM 22-10 page 29 supply the following reference checks.

| Mode | Range | NOSE UP |
| --- | --- | --- |
| PIT | −15° to +20° | +0.5° |
| VS | −3,000 to +1,500 ft/min | +100 ft/min |
| FLC | 80 to 185 kt | −1 kt |

The trial observes native FLC selection and NOSE commands. It corrects
a matching out-of-range change. In 1.39O an unchanged reference can
wait up to 0.2 s for a delayed key input. A conflicting
mode, failed input, external override or unrelated change cancels the
request. A direct dial write can still go beyond these limits.
`afcs_reference_limits` counts confirmed corrections.

With the pilot AP coupled, the following cues apply to the modeled
installation without ice protection.

| Deployed flap setting | Airspeed call | Yellow MINSPD |
| --- | --- | --- |
| Up | 85 kt | 80 kt |
| 50% | 80 kt | 76 kt |
| 100% | 80 kt | 70 kt |

The call uses simulator speech when available. It requires a downward
crossing with a working audio panel. The nearest flap setting and
the one-second rearm at 2 kt above the call are implementation choices.
The [speed check](afcs_minimum.py) measures crossings and the yellow
cell above the airspeed tape. The call and the label alone do not
indicate automatic pitch protection.

Field datarefs include `afcs_minspd`, `afcs_minspd_kias`,
`afcs_airspeed_kias`, `afcs_airspeed_calls` and
`afcs_airspeed_submitted`. A speech request cannot establish what
the pilot actually hears.

In 1.39O, a confirmed ground selection displays TO in each active
takeoff field. Each axis returns its field to the simulator on changing
mode. Starting in the air with both go-around modes already active
does not identify a takeoff. The trial retains the native GA legends
in that case.

The N idle-power check measured a contradiction between a nose-down
servo response and a nose-up command bar. The trial is unsuitable
for studying underspeed recovery. A 7° cue and an AP that stays
connected are insufficient to establish that capability.

## Underspeed display and guidance in the 1.39 trial

The non-ice reference is [SR20 11934-S57, pp. 27–29](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=28). The [record of simulator trials](../../docs/sr20g6/systems-1.39.md#first-underspeed-recoveries-on-p-and-q) includes unsuccessful runs. This is a simulator-specific model. It does not establish suitability for learning actual aircraft recovery technique.

With the pilot AP already coupled, valid airspeed, attitude, electrical and control inputs are required. The model must observe airspeed above the threshold before it can intervene. The director changes only while the relevant independent X-Plane pitch and roll channels are available.

* ALT, glidepath, glideslope, TO and GA depend on a working stall warning system. At the warning the flight director commands wings level and gives up the vertical reference. The target rises by 1 kt per second during the warning, then uses 2 kt above the speed at which the warning cleared.
* VS, PIT, FLC and vertical navigation use the detent MINSPD in the table above. The selected lateral mode stays active. These modes can intervene even when the stall warning is unavailable. The SR20 supplement places FLC in this group.
* During protection the affected modes appear white and a two-line red legend appears close to the crew alert list. The AP field is still the simulator's. During ALT or VS recapture the supporting pitch command can continue after the original reference becomes active. A fresh stall warning during ALT recapture restarts protection.
* The plugin leaves the simulator responsible for servo and trim response. A disconnect, new vertical mode, invalid flight data or conflicting override cancels the command. The plugin never reselects a previous AP mode.
* The guidance schedule, damping and rate limits are model choices. In 1.39S the VS calculation anticipates the rate of change of climb during power recovery. The GA command is limited to the installation's 7° reference.

| Field dataref under the aircraft prefix | Meaning |
| --- | --- |
| `afcs_usp` | 0 inactive, 1 critical, 2 speed, 3 ALT recapture, 4 VS recapture |
| `afcs_usp_kias` and `afcs_usp_pitch` | Current speed target and director command in degrees |
| `afcs_usp_events` and `afcs_usp_repeats` | Interventions and additional Airspeed calls requested with the audio panel powered |
| `afcs_usp_conflicts` | Loss of director authority during an intervention |

Use [afcs_usp.py](afcs_usp.py) for coupled ALT and VS, [afcs_coast.py](afcs_coast.py) for the actual elevator after a disconnect, [afcs_approach.py](afcs_approach.py) for configured go-arounds and [afcs_limited.py](afcs_limited.py) for delayed power. All require isolated trials. A passed simulator test cannot verify actual servo forces, the audible sequence through a headset or the behavior of every approach or VNAV mode.

## Blue LVL button in 1.39T

Use the existing blue key or `sim/autopilot/return_to_level` in the separate trial. See [Garmin figure 7-32](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=436) and [SR20 11934-S57 p. 18](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=18). The desired response is wings level and zero vertical speed. The pilot's previous altitude selection stays on the tape. Altitude capture is canceled.

On the tested X1000, the button starts ROL at zero and PIT at one degree. Only after confirming that selection and native AP engagement, the aircraft requests VS once, allows its normal synchronization, selects zero once and cancels armed altitude capture if present. It then watches the readbacks. Both LVL cells and the lamp depend on confirmed references. From 1.39 AA onward a new active mode takes over just its own axis. There is no automatic retry, continuous dial write or plugin servo engagement. A stall warning inhibits a fresh LVL selection. A stall warning during pitch LVL requests a native release. With roll LVL alone, the newly selected vertical mode sets the protection response.

| Dataref under `sr20g6/field/` | Meaning |
| --- | --- |
| `afcs_level` | 1 while both references are confirmed |
| `afcs_level_roll` | 1 while the roll reference remains active after a confirmed entry |
| `afcs_level_pitch` | 1 while the zero-rate reference remains active after a confirmed entry |
| `afcs_level_entries` | Number of successful entries this flight |
| `afcs_level_blocked` | Inhibited LVL entries or unconfirmed VS dial writes |
| `afcs_level_vs` | Confirmed pitch LVL to VS transfers since reset, starting with 1.39 AD |

Run [afcs_level.py](afcs_level.py) after a fresh [systems_entry.py](systems_entry.py). Each case uses the actual LVL command, verifies the starting bank direction, checks zero VS and the controller lamps and returns control to HDG. Starting at 1.39U the verification includes a screenshot check of both labels and the surrounding rules.

In the second series of trials (`u139a` = 1.39 AA), use `--change heading`, `alt`, `flc` or `vs`. The first selection changes one axis. The second replaces the remaining indication. Returning to ordinary ROL at zero bank or VS at zero rate cannot bring either LVL label back. A newly armed mode waits for capture. Only confirmed pitch LVL conceals the VS reference and VS lamp. The LVL controller lamp follows the coupled pair. This last choice is a simulator convention. The recordings contain the two mode fields and no lamp field. See [the recorder comparison](../../docs/sr20g6/systems-1.39.md) for coverage.

On 1.39 AD a pilot VS press during confirmed pitch LVL reuses the
native zero-rate channel. The first press synchronizes once to current
vertical speed in 100 ft/min steps, limited to −3,000 through +1,500
ft/min. A confirmed setting requests ALTS once if it is disarmed.
The plugin leaves the lateral reference in place until another mode
becomes active. It does not command servo engagement or hold the dial.
Another press goes to X-Plane. Loss of a required sensor, a conflicting
override or an inconsistent mode readback prevents this transfer.

To exercise the timing, use `--change vs --vs-test early` for an
immediate selection in the turning descent and `--change vs --vs-test
repeat` for the return to PIT. Use `--change heading --vs-test heading`
to select VS with only pitch LVL remaining. Each needs its own entry.
Read the [test record](../../docs/sr20g6/systems-1.39.md#separate-lvl-axes-on-139-aa)
for differences between the trial revisions.

## Attitude and altitude checks in 1.39U

The [alert reference](cas.md#messages) describes the two new CAS entries. A valid pitch or bank disagreement on both aligned sources can request the native pilot AP and flight director off. The model checks that both have actually released. It retains the automatic disconnect warning until a normal acknowledgement. An FD-only release does not generate a servo disconnect warning. Heading, altitude or airspeed miscompare alone cannot trigger this action. Existing overrides, lost aircraft identity, pause and replay inhibit command issuance. Acknowledging the caution does not clear the sensor disagreement.

The training case uses the pilot guidance source. It cannot independently validate native manual ESP forces or all mismatched AP and PFD source combinations. [Compiled tests](tests/headless_comparison.py) supply independent indications, check inhibit versus release, examine amber and white marks on both backup displays and distinguish practice entries from real readings. The [live indication probe](afcs_comparator.py) records when X-Plane immediately replaces an instrument reading.

For ALTITUDE SEL, [afcs_altitude.py](afcs_altitude.py) uses the pilot's VS control. It moves the bug from ahead of the climb or descent to behind it, opens the pilot Alerts window, then restores the bug. The measured climb or descent and the selected VS must still agree on direction. The advisory must be silent and clear after correction. This exercise covers a coupled VS with altitude capture armed.

## AP and PFD sources in 1.39V

Selecting the secondary sensor in the native SENSOR row changes the pilot display. The coupled pilot AP still depends on the first instrument pair. The [source test](afcs_sources.py) compares both sets of readings, the highlighted keys and the actual heading and altitude hold. The [single AHRS test](afcs_preselected.py) leaves both air data computers powered.

- **USING ADC2** and **USING AHRS2** identify the selected inputs. The amber **IAS**, **ALT**, **HDG**, **PIT** and **ROL** flags compare readings. White flags indicate missing information.
- The [Perspective+ cautions](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=523) **AP/PFD DIF ADC** and **AP/PFD DIF AHRS** compare the identities of live sources even when their readings agree. Only the pilot PFD counts. Selecting the same sources again or disconnecting the AP clears the source cautions. This models the native pilot coupling tested here.
- **NO ADC MODES** requires loss of the AP air data path, intact attitude and an engaged pilot AP in PIT. Selecting ADC 2 can restore the tapes while the AP remains in PIT. Repairing ADC 1 clears this caution. The AP can then capture a previously armed altitude while crossing it. [Separate key tests](afcs_adc.py) keep that altitude out of reach. This annunciation does not press a mode key, force a mode change or reset the selector.

Read [the comparison record](../../docs/sr20g6/systems-1.39.md#separating-recovery-from-loss-of-adc-1-on-139u) for the setup and observations. The plugin cannot identify an independent alternate path inside other third-party autopilots.

## ESP roll indications in 1.39V

The [SR20 supplement](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=23) and [Garmin roll diagrams](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=511) describe two white double marks at 45°. As the indicated bank exceeds that angle, the mark on that side moves to 30° and stays there until release. There is no extra pitch annunciation. The plugin rotates the marks with the selected AHRS and keeps them behind the yellow wings. It uses the pilot AP's primary attitude to determine engagement status.

The marks require a healthy, powered pilot controller after self-test, hand flight and a valid horizon. They disappear while AP DISC is held, during a confirmed attitude disagreement and when another plugin owns the guidance overrides. The [in-flight checks](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=510) use over 30 kt GPS groundspeed or over 50 kt TAS and, with a position solution, above 200 ft AGL. Simulator height above terrain approximates GPS height. The [SR20-specific limits](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=2) are ±30° pitch and ±75° bank. Outside these angles the trial inhibits new pilot AP and LVL selections when the instrument reference and command ownership are known. It never inhibits disengagement.

The two read-only values `esp_roll_left_deg` and `esp_roll_right_deg` give positive angle magnitudes or zero while hidden. These are indications from the aircraft model. X-Plane provides the native servo response. Neither the marks nor a servo-ratio sample measures force at the physical stick. See the [isolated entry test](afcs_esp.py) and [pixel checks](afcs_scale.py).

## Timed flight director messages in 1.39W

The [roll hold reminder](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=418) appears after 30 continuous seconds in ROL. The [heading reminder](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=419) appears after ten minutes in HDG without moving the heading bug. The [advisory table](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=524) identifies both as white messages. The key opens Alerts. Acknowledging a reminder leaves the mode and bug alone. Another mode clears the message. Changing the bug starts a new HDG interval. The bug has no effect on the ROL interval.

Both reminders use the powered pilot flight director, with or without coupled servos. They require agreement between the active lateral mode and its own captured status. This excludes a course that is only armed and the native wing-leveling command under the blue LVL indication. The [observer](afcs_lateral.py) compares the reported `afcs_lateral_time_s` with elapsed simulator time and checks the actual modes, lamps, CAS, acknowledgement and restoration. The timer stops at its threshold and holds during pause.

After a confirmed loss of AP air data in PIT, an unsuccessful ALT, VS or FLC selection leaves the existing NO ADC MODES acknowledgement intact. A brief response to a mode key cannot restore an ADC. Power, connection and source changes are evaluated on every frame. Use [the ADC exercise](afcs_adc.py) with `--ack-first` to check the acknowledgement through a key press.

## Annunciator test in 1.39X

On the MFD, use the FMS knobs to select **AUX → System Status**. Press
**ANN TEST** on key 9. The key reverses color, the ten autopilot panel
lights and four keypad indicators illuminate at panel brightness, and
the system requests a repeating double chime. Press the same key again
to cancel. This follows [Garmin's System Status description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=34).
The simulated SR20 keeps the older G1000 graphics, device list and
software fields. The displayed airframe identifies the local conversion.

The test does not engage the servos, tune a radio or acknowledge a
message. It shares the one-second sound interval with real alerts.
A queued alert takes priority at the next interval. An unacknowledged
warning also blocks new test chimes. The last double chime can finish
after cancellation. Leaving System Status, covering it with a menu,
display failure, backup mode and replay cancel the test in this
implementation. Use the softkey. The optional [menu route](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=520)
is outside the modeled controls.

The [parked check](annunciators.py) reads the panel lights, radio settings,
AP state and screenshots with the simulator muted. Under `sr20g6/field/`,
`ann_test` indicates the selection, `ann_test_chimes` counts test requests
and `ann_test_played` counts sound submissions accepted by X-Plane.
The regular CAS counters exclude the test. An accepted submission cannot
confirm audible playback.

## Elevator trim and course selection on 1.39Y

An amber **ELE** with an arrow indicates sustained pitch servo demand.
The signed `afcs_mistrim` indication follows
[X-Plane's pitch trim request](https://developer.x-plane.com/article/preconfigured-autopilots-and-other-autopilot-changes-in-11-30/#Electric_trim)
on the powered, coupled pilot AP. Values +1 and −1 show up and down
respectively. Zero clears it. The status area above the speed tape gives
self-test precedence, followed by ELE and then equipment status
([Garmin table 7-6](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=437)).
A visible request does not establish the cause. This indication cannot
measure physical stick force and never commands trim.

In ROL with NAV armed the [COURSE SEL advisory](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=10)
appears if the ground track misses the selected course. The model uses
the displayed pilot CDI and the magnetic track and course. With a valid
VLOC or supported GPS course, compare the component of track to the
right of the course with the direction of the needle. Expect no
advisory when the track is closing on it. A parallel track or one
opening away qualifies. The central 0.12 dot deadband and half-second
confirmation are estimates. The check excludes an approach, invalid
signal, suspended GPS sequencing or an external needle override.
A source or deflection sign change restarts the check. Leaving ROL or
capturing NAV clears it. The message cannot change the heading, course
or active mode.

Use [the VOR exercise](afcs_vor.py) after a fresh
`systems_entry.py --vor` for each geometry. It uses X-Plane's SXC station
on 114.15 MHz and restores the receiver, pilot OBS and CDI source.
Use [the deceleration exercise](afcs_usp.py) with `--mistrim read` to
compare each paused frame with its native and aircraft signals, or
`--mistrim require` to require a visible event as well. The separate
`--follow` option records at least 20 seconds after recovery power and
eight after the director returns to native control. Recheck saved VS
observations by passing their individual JSON files to
[afcs_recovery.py](afcs_recovery.py). Its peak error is the maximum of
actual vertical speed minus selected vertical speed over the whole
recovery, including any late rebound.

## Recovery and approach tests in 1.39Z

In VS, the [pitch logic](../../crates/sr20g6-core/src/afcs/underspeed.rs)
looks at the preceding loss of speed as well as the filtered current
rate when crossing the minimum. A single sample can start protection.
An additional pitch correction on a fast crossing requires a sustained
downward trend. The correction fades as airspeed stabilizes. The
director limits are still 9°/s down and 3.5°/s up.

As the selected rate comes back into reach, the controller waits for
vertical speed, pitch rate and the error between pitch and the command
bar to settle. Previously a rise to 13 kt above the minimum could
return control with a large pitch demand and nearly stationary trim.
The additional interval while recapturing VS has bounds of eight
seconds above that speed and 22 kt above minimum. The accumulated
correction fades out near either bound. The ordinary release
conditions, including the 0.35 s confirmation and the deceleration
check, still apply. This is a simulator control law. It cannot move the
trim itself and makes no change to the selected vertical speed.

* [The descent test](afcs_usp.py) normally waits seven seconds
  after protection starts before the pilot adds power. `--wait-s 4`
  is a separate early-power observation. Use it with a descending VS,
  `--follow` and power recovery. Report the two timings separately.
* For the long −300 ft/min descent, `systems_entry.py --headroom`
  and `afcs_usp.py --mode vs --rate -300 --follow --headroom` use
  6,200 ft at the ordinary 6,000 ft power setting. This leaves 200 ft
  more height above the same test floor. No cruise comparison is made.
* For a fresh raw radio approach use `systems_entry.py --ils`
  immediately followed by [afcs_ils.py](afcs_ils.py). It selects NAV1,
  uses APR and checks the simulator's station. The normal exit is
  TO/GA. `--capture` continues to 3,000 ft. `--verify` checks both
  sides of each photograph, the mode cells and the full flight trace.
* In a separate flight use `--interrupt` with `switch`, `slope`,
  `locator` or `receiver` to observe a change to GPS or a simulated
  glideslope, localizer or NAV1 interruption during descent. These
  tests omit TO/GA. The observer requires healthy selectors before the
  test and restores only its own failure. Check [mode reversion](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=412)
  separately from a [manual CDI change](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431).
  Use only a hidden test session with a separate Field trial and no
  controller inputs. The geometry checks a simulated beam. No procedure
  is loaded or flown.

### Comparing slower go-arounds

For a fresh raw approach on a 1.39 A-series systems trial, run
`systems_entry.py --ils` followed by `afcs_ils.py --profile clean` or
`afcs_ils.py --profile half`. The profile adjusts power at intervals
during level flight and makes one reduction at capture. The half-flap
case waits for the speed check before extending flaps. A two-second
power advance starts with TO/GA. Leave the configuration fixed through
the observation. The two cases bracket an unknown flap setting in the
reference recordings. Each is separate from `--capture`, navigation-only
and interruption tests. Record the aircraft's pressure altitude loss,
pitch attitude, pilot VSI, geometric rate, indicated power, shaft power
and engine response separately. See [the comparison](../../docs/sr20g6/systems-1.39.md).

### Separating lateral and vertical approach guidance

On another fresh ILS setup, pass `--nav-only` to [afcs_ils.py](afcs_ils.py)
to test [localizer tracking without glideslope capture](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=429).
The test needs a valid glideslope above and below center, continuous
ALT and no GS arm. It stops on an unexpected capture. With `--nav-apr`,
check the same two modes in the intercept. APR should add the vertical
arm to the existing lateral capture. The two cases are separate from
`--interrupt` and the prolonged `--capture` case.

[The VS report](afcs_recovery.py) measures two different trim intervals.
`still_start_s` and `still_end_s` are the endpoints of the contiguous
set of samples including the original speed crossing with trim unchanged
to 0.000001. A gap over 0.45 s breaks the sequence. `trim_lower_s` is the
first sample after adding power where trim is more than 0.003 below its
value at power application. A movement up can precede that decrease.
Times use the simulator's flight clock with power application at zero.
`sim_running_s` is the difference on X-Plane’s running clock. In the
first Z test its reading stayed fixed across each screen capture.
The separate `wall_s` uses the observer’s monotonic clock including
screen pauses and network sampling. It is blank on older logs. In
these tests the electric trim switch,
[requested direction](https://developer.x-plane.com/article/preconfigured-autopilots-and-other-autopilot-changes-in-11-30/#Electric_trim),
annunciator states, pitch servo ratio and trim position are all recorded
separately. None of these readbacks is a measurement of stick force.

## Approach reversion in 1.39 AC

When the pilot AP is tracking both NAV1 LOC and GS, the trial distinguishes
failure of just the glideslope from loss of the localizer, NAV1 receiver
or a manual change to GPS. See the [guide](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=412)
and the [simulator comparison](../../docs/sr20g6/systems-1.39.md).
An isolated glideslope failure previously cost both axes. In this case
the trial can send one native NAV command to retain the usable localizer
after a confirmed ROL PIT reversion. It requires the same identifier,
frequency and front course, both lateral indications within 0.6 dot and
agreement of the two GS flags. Two continuous seconds of LOC GS must
precede the failure. A pause clears the qualifying time.

A receiver or station failure leaves native ROL PIT in charge. With
[altitude preselection](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=413)
at least 400 ft away, the trial can request one native altitude arm
in PIT if both status indications are off. The same check follows
a manual source change to GPS. A manual switch keeps the simulator's
mode highlight. Confirmed signal failures flash the affected LOC or GS
cell for up to ten seconds, with a separate timer for each axis.

These are deliberately narrow simulator corrections. They require an
engaged pilot AP, near-level bank, valid instrumentation and unobstructed
native control. They exclude a frequency change, loss of an unmonitored
signal, an ambiguous or mixed fault, a manual mode change at the time
of the failure, and other approaches. No heading, pitch, trim, selector
or radio reference is written. A failed request has no delayed retry.

The [compiled tests](tests/headless_ils.py) inspect both reversionary
displays, the observed commands and pilot cancellation. The airborne
test adds the option `--resume-vs` to a signal interruption. Use that
option to select VS during the yellow GS annunciation. A lost LOC
annunciation should then continue independently. Read `ils_tracking`
for continuous qualification, `ils_loc_retained`, `ils_arms` and
`ils_blocked` for request outcomes and `ils_loc_flash_s` and
`ils_gs_flash_s` for remaining time.

## Takeoff arming in 1.39 AG

This systems trial represents the 2647.N1 or later option in
[11934-S57 p. 22](https://static1.squarespace.com/static/61e8689eb4140c0b7f6bdf89/t/68fba6e7a1b1472faa340d81/1761322727855/GFC%2B700%2BPerspective%2B%2BAFMS.pdf#page=22).
See [Garmin pp. 431–433](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431)
and [navigation mode validity](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=420).
The ground exercise uses the pilot director and normal GDU controls.
Select TO with the power lever button. The green TO indications identify
each active axis. White HDG or a navigation source appears to the left
of lateral TO. White FLC appears to the right of ALTS. The mode lamps
keep the X1000 controller convention. The confirmation of an armed
mode is on the flight mode annunciator.

- The [ground TO selector](../../plugins/sr20g6-field/src/instruments/toga.rs)
  handles the 7° reference and the selected altitude arm at TO entry.
- The [departure monitor](../../plugins/sr20g6-field/src/instruments/departure.rs)
  holds one lateral selection (HDG or a valid NAV course) and a
  separate FLC selection. A second press cancels that selection.
  A valid lateral change replaces the earlier choice, even before
  liftoff. An invalid NAV press leaves a pending HDG intact. At
  the first climb through 400 ft AGL, the monitor calls the native
  control once for each remaining selection. X-Plane decides whether
  it captures. With FLC, the current IAS
  at the crossing is subject to the same 80–185 kt reference limits
  as an ordinary selection. The monitor never engages a servo.
- The [course check](../../plugins/sr20g6-field/src/instruments/departure/course.rs)
  requires the same normal GPS leg or the same selected radio,
  station, tuning and course throughout. A NAV press without a valid
  source during confirmed ground TO leaves TO active. OBS, suspended
  sequencing, incomplete identifiers and loss or replacement of the
  armed course cannot select a later leg automatically. A waypoint
  change includes normal sequencing before reaching the trigger.
- Use a complete power-up test, a healthy pilot display and an
  uninterrupted climb for the exercise. A pause, replay, conflicting
  owner, lost director, AFCS fault, long sample gap or ground return
  after a confirmed climb cancels pending requests. There is no retry.
  The simulation uses instantaneous terrain height and checks for a
  positive vertical rate and plausible speed at the crossing. These
  are implementation limits. The published maneuver does not specify
  all simulator guard behavior.

| Read-only value under `sr20g6/field/` | Meaning |
| --- | --- |
| `afcs_to_flc` | FLC armed on the ground or during the initial climb |
| `afcs_to_requests`, `afcs_to_aborted` | FLC requests sent and interruptions |
| `afcs_to_agl_ft`, `afcs_to_kias` | AGL and pilot IAS at the last FLC request |
| `afcs_to_hdg` | HDG armed on the ground or during the initial climb |
| `afcs_to_hdg_requests`, `afcs_to_hdg_aborted` | HDG requests sent and interruptions |
| `afcs_to_hdg_agl_ft` | AGL at the last HDG request |
| `afcs_to_nav` | 0 off, 1 GPS, 2 VOR, 3 LOC, 4 BC |
| `afcs_to_nav_requests`, `afcs_to_nav_aborted`, `afcs_to_nav_invalid` | NAV requests sent, interruptions and invalid selections |
| `afcs_to_nav_agl_ft` | AGL at the last NAV request |

The [compiled tests](tests/headless_departure.py) can supply the
simulated course, check both displays and count commands. The
[parked test](afcs_director.py) takes `--departure pair`, `speed`,
`heading`, `cancel`, `release` and the navigation cases. The
[flight observer](afcs_departure.py) takes `--mode pair`, `reverse`,
`speed`, `heading`, `plain`, `cancel`, `direct`, `gps`, `nav`, `swap`,
`instead` or `unarm`. Use `nav` before any Direct-To. It flies a
fixed test profile independent of the bars with the autopilot off
and the three simulated pilot axes acquired separately. It checks
both native modes and selector readbacks. For a course test use a
disposable trial with an empty flight plan. Start a fresh session
after the temporary Direct-To. A reload may retain the destination.
The `--light-entry` variant changes only the 2,600 lb test pilot to
clear the climb entry guard. These exercises provide no distance or
landing scores.

## HDG with no active GPS course in 1.39 AH

In the [navigation mode description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=420),
entering GPS Navigation requires an active course. The installed
trainer kept HDG when pressing NAV with the GPS selected and no
leg. The simulator can revert to ROL in this situation.

With stable pilot HDG and no navigation arm or approach, the
[receiver check](../../plugins/sr20g6-field/src/instruments/departure/course.rs)
looks for a healthy GPS selected on the pilot HSI, no destination
index, a blank identifier, no course flags and normal sequencing.
A DME availability flag by itself does not identify a leg. The
[mode control](../../plugins/sr20g6-field/src/instruments/departure.rs)
then consumes the NAV button through release and increments
`sr20g6/field/afcs_empty_nav` once. It sends no HDG command and
makes no changes to either selector or to the flight plan. A
partial identifier, a flagged real leg, manual OBS, a receiver
failure or another owner of the controls leaves the key with the
simulator. The independent loss-of-guidance checks still apply
to an active course.

- Use [the pilot FD check](afcs_director.py) with
  `--probe empty --verify` on a new parked entry. Expect HDG and PIT.
- Use [the coupled check](afcs_card.py) with
  `--probe-empty --gps-only --capture --require-heading` after
  a new [offshore entry](systems_entry.py). Expect HDG and ALT,
  unchanged bugs and one recorded empty NAV press. The same
  flight then enters a simulator Direct-To and exercises valid
  capture, receiver loss and recovery.
- Use an empty flight plan for both checks. The probe does not
  clear an existing flight plan. Follow the [session isolation
  instructions](trial.md) for all airborne tests.
