# SR20 G6 cockpit and indications

This simulator model uses the [Perspective+ SR20 POH, P/N 11934-005,
Reissue A](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=30)
with the optional MD302 standby instrument. It has no flight-planning or training approval.

## What changes in the cockpit

The native X-Plane X1000 drives the PFD, MFD, keyboard, autopilot controls,
display backup, pop-outs and page selection. The plugin draws the
[SR20 engine instruments](eis.md) and handles their softkeys on the MFD.
Press **Engine** to
switch between the compact strip beside the map and the full-page layout.
On the full page, **Assist** enables EGT peak tracking. **Fuel-W&B** opens
the totalizer editor. **W&B** opens the [weight and balance calculator](weight-balance.md).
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
  central grip still drags in pitch and roll. The buttons follow the
  yokes but do not animate individual presses. X-Plane handles servo response.
* **Baggage door.** The round latch at the aft edge of the left baggage
  door toggles door 3. Its click area moves with the door. Use
  `sim/flight_controls/door_toggle_3` if an exterior view does not support
  cockpit clicking. There is no separate lock or key simulation.
* **TO/GA.** Click the left end of the moving power lever for
  `sim/autopilot/take_off_go_around`. X-Plane handles mode transitions.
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
* **Bolster panel** has two fitted blanking plates replacing the donor's
  inspection light and five anti-ice switches. Their manipulators and XLua
  TKS commands are removed. Three inert XLua switch datarefs remain for
  compatibility with the donor sound bank. Pitot heat remains operational.
* **Placards** follow [Figure 2-4](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=53).
  The console shows 28 usable US gallons per side and the five published
  maximum-power fuel flows. Maneuvering and CAPS markings show 133 KIAS.
  The donor's altitude-dependent speed placard is removed. The bolster
  placard prohibits known icing. Text is condensed to fit the donor UVs.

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
