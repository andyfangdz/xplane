# Electrical system

For X-Plane simulation only. **Pulling a breaker or setting a fault can
interrupt a working system, including trim, flaps, fuel delivery and the
flight displays.** Try one item on a parked aircraft before using it in a
flight scenario.

From 1.21 the plugin solves the SR20 G6 28 VDC system as a network on
every frame: two alternators, two batteries, the Master Control Unit
buses, the isolation diodes, 47 panel circuit breakers and 16 MCU fuses.
X-Plane's own three-bus system still runs underneath and is made to
follow the model through its failure flags.

## Sources

| Source | Used for |
| --- | --- |
| [POH 11934-005 section 7](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=272), pages 7-46 to 7-57, Figures 7-10 and 7-11 | Bus layout, alternator and battery ratings, regulator set points, external power |
| POH sections 2, 3, 3A and 4 | Voltage bands, alert rules, the 23 to 25 V BAT 2 preflight check, 30 minutes of PFD on BAT 2 |
| AMM 12137-002, the SR20 G6 manual (IO-390, Perspective+), chapters 24-00, 24-30, 24-40 and 24-50 with 5-30 and 33-40. Pages dated 16 Jan 2020 and 9 Nov 2021 | MCU contents and fuses, Figure 24-30-1 (every breaker, its bus and rating), the 0.7 V diode drop, the 32 V overvoltage trip, functional-test bands, the volt and amp meter test, BAT 1 capacity, the ALT 1 message condition |
| [Maker's flyer](https://seaerospace.com/product_resources/SAM%20Flyer.pdf) for the MD302 standby module | 60 minute minimum on its internal battery |

The AMM is not a public document. This guide states figures from it in
its own words and holds none of its text or drawings.

The AMM confirms the POH on the alternator ratings, the 27.7 and 28.7 V
set points, every breaker's bus, the three distribution buses and their
diodes. Where the two differ the model follows the AMM. It is the later
document, and its drawing agrees with its text.

| Item | POH | AMM | Model |
| --- | --- | --- | --- |
| ALT 2 fuse | 80 A in the text, 60 A in Figure 7-10 | 60 A | 60 A |
| Landing lights | MAIN DIST 1 through a 7.5 A MCU fuse | The 15 A LANDING LIGHTS breaker on MAIN BUS 3, with no MCU fuse or relay | AMM |
| BAT 1 capacity | 10 Ah | 11 Ah | 11 Ah |
| ALT 1 caution | Low output | Below 2 A with Main Bus 1 below 27 V (5-30). Below 2 A for 20 seconds (24-30) | Both conditions together |
| PFD on BAT 2 alone | About 30 minutes | No figure | About 30 minutes at the 1.38 reference load. See [BAT 2 calibration](#bat-2-calibration-in-138) |

An older public AMM for earlier Perspective serials gives 28.0 and
28.75 V set points, a 31.75 V trip and a 60 A bus tie fuse. None of the
three applies to the G6.

## Layout

```
ALT 1 (100 A, 27.7 V) ─┐                         ALT 2 (70 A, 28.7 V) ─┐
BAT 1 ─ relay ─────────┴─ MAIN DIST 1 ──diode──▶ MAIN DIST 2 ──────────┘
   │ (starter,              │  A/C BUS 1            │  MAIN BUS 1 ─ AVIONICS
   │  external power)       │  A/C BUS 2            │  MAIN BUS 2
   │                        │  MAIN BUS 3           │  NON ESS
   └──────diode─────┐       └──diode──┐   ┌──diode──┘
                    ▼                 ▼   ▼
                    ESSENTIAL DISTRIBUTION ── ESS BUS 2
                              └─ ESSENTIAL POWER breaker ── ESS BUS 1 ── BAT 2
```

* Each diode drops 0.7 V and conducts one way. ALT 1 can carry the MAIN
  DIST 2 buses. ALT 2 can never feed MAIN DIST 1.
* The essential buses take the highest of three feeds. With both
  alternators running that is ALT 2, so ESS reads about 0.7 V below M2.
* BAT 2 sits on ESS BUS 1 through its breaker and relay. With BAT 2
  alone, only the two essential buses are alive.
* The AVIONICS bus hangs off MAIN BUS 1 through the AVIONICS breaker and
  the avionics switch.
* CONV LIGHTS is always hot from the BAT 1 terminal.
* External power lands on the BAT 1 terminal and reaches the buses only
  with the BAT 1 switch on. The cart is available on the ground at rest.
* MCU fuses: ALT 1 100 A, ALT 2 60 A, BAT 1 125 A, the bus tie 80 A,
  each of the three essential feeds 50 A, each of the eight panel bus
  feeders 30 A, and CONV 5 A.

## Circuit breakers

Ratings are amps. Bus tags match the breaker window.

| Bus | Breakers |
| --- | --- |
| ESS BUS 1 | ESSENTIAL POWER 20, BAT 2 20, GPS NAV GIA 1 5, COM 1 7.5, ADAHRS 1 5, STDBY ATTD A 5, PFD A 5 |
| ESS BUS 2 | ALT 2 5, ENGINE INSTR 3, STALL WARNING 2, ROLL TRIM 2, PITCH TRIM 2 |
| MAIN BUS 1 | AVIONICS 10, ICE LIGHTS 5, STDBY ATTD B 5, MFD B 5, CABIN LIGHTS 5, FUEL QTY 3, AP SERVOS 5, KEYPADS / AP CTRL 5, CABIN AIR CONTROL 2 |
| AVIONICS | DME / ADF 3, AUDIO PANEL 5, DATA LINK / WX 5, XPONDER 2, TRAFFIC 5 |
| MAIN BUS 2 | AVIONICS FAN 2 5, GPS NAV GIA 2 5, COM 2 7.5, ADAHRS 2 5, FUEL PUMP 5, PFD B 5 |
| MAIN BUS 3 | LANDING LIGHTS 15, EVS CAMERA 5, 12V & USB POWER 5, MFD A 5 |
| NON ESS | STARTER 2, AVIONICS FAN 1 3, NAV LIGHTS 5, STROBE LIGHTS 5, PITOT HEAT 7.5, FLAPS 10 |
| A/C BUS 1 | A/C COND 15, ALT 1 5 |
| A/C BUS 2 | A/C COMPR 5, CABIN FAN 15 |
| CONV | CONV LIGHTS 5 |

The AMM text states 44 of the 47 ratings. ROLL TRIM, FLAPS and CABIN
AIR CONTROL are read from POH Figure 7-11. None is an estimate.

The PFD, MFD and MD302 each have two feeds. Each takes its load from
one live feed. An estimated 75 mV deadband keeps the display's own
current from swapping feeds every frame when both voltages are close.
Opening the active breaker bypasses the deadband. The two ADAHRS are
separate units with one supply each. In 1.39 each unit drives its own
pair of attitude and air data failures. The fitted second GSU 75 has
no power on BAT 2 alone. On the legacy PFD, [SENSOR](eis.md#sensor-selection)
selects the ADC and AHRS independently. An automatic transfer of attitude
does not restore air data. Power and outside temperature on the engine
page follow the selected ADC. Earlier builds used a single pair of
failure flags for both units.

A breaker opens on its own at sustained overload. Twice its rating opens
it in about two seconds. An MCU fuse blows the same way and cannot be
reset in flight. **Reset breakers and faults** replaces it.

## What follows the model in X-Plane

A breaker that removes power from a unit fails that unit in X-Plane, and
restoring power repairs it.

| Breakers | X-Plane effect |
| --- | --- |
| NAV LIGHTS, STROBE LIGHTS, LANDING LIGHTS, PITOT HEAT, FLAPS, FUEL PUMP | The light, heater, motor or pump stops |
| FUEL QTY, ENGINE INSTR, STALL WARNING | Quantity sensing, engine instruments, stall warning |
| ROLL TRIM, PITCH TRIM, AP SERVOS | Electric trim and autopilot servos |
| GPS NAV GIA 1 and 2, COM 1 and 2, XPONDER, DME / ADF | The matching radio or integrated avionics unit |
| PFD A + B, MFD A + B | The corresponding display, when both feeds are gone |
| ADAHRS 1, 2 | In 1.39F, each unit loses its own ADC and AHRS together |
| STDBY ATTD A + B | The MD302 module goes to its own battery (see [Standby attitude module](#standby-attitude-module)) |
| ALT 1, ALT 2 | The alternator loses its field and drops off line |
| BAT 2, STARTER | The backup battery, the starter |
| ESSENTIAL POWER, AVIONICS | Everything on ESS BUS 1, everything on the AVIONICS bus |
| CABIN LIGHTS | Instrument, panel and cabin lights (`rel_lites_ins`, `rel_clights`). POH 7-56: the displays go to their daytime photocell brightness, they stay on |
| A/C COND, A/C COMPR, CABIN FAN, CABIN AIR CONTROL | X-Plane groups these under `rel_HVAC`. T distinguishes their effects on the [cabin panel](#cabin-air-in-138t). |
| KEYPADS / AP CTRL | The autopilot controller and FMS keyboard (`rel_otto`, POH 7-73) |
| AUDIO PANEL | The marker receiver and audio panel (`rel_marker`, POH 7-76). The [pilot's direct COM 1 path](#audio-panel-power-loss) is included on 1.38. |
| AVIONICS FAN 1, 2 | `mfd_fan_fail`, `pfd_fan_fail` go to 1 while that display is powered: the MFD FAN FAIL and PFD FAN FAIL advisories of POH 3A-15 ([alerts](cas.md)) |

Every breaker, with what its pull does in X-Plane:

| Breaker | Consequence |
| --- | --- |
| CONV LIGHTS | Dome, footwells, entry steps and baggage lamps on the 1.38 trial |
| A/C COND or A/C COMPR | Cooling and recirculation off. The Field blower can still run. |
| CABIN FAN | Blower, cooling and recirculation off. The vent selector remains available. |
| CABIN AIR CONTROL | Panel, blower, cooling and recirculation off. The outlet selection is retained. |
| ALT 1, ALT 2 | That alternator drops off line |
| STARTER | Starter fails |
| AVIONICS FAN 1, 2 | Fan advisory for the MFD, PFD |
| NAV, STROBE, LANDING LIGHTS | That light |
| PITOT HEAT, FLAPS, FUEL PUMP | Heater, flap motor and its indicators, boost pump |
| EVS CAMERA, 12V & USB POWER, ICE LIGHTS, DATA LINK / WX, TRAFFIC | Load only, see below |
| MFD A, MFD B, PFD A, PFD B | The display when both its feeds are out |
| ADAHRS 1, 2 | Associated ADC and AHRS in 1.39F. Standby attitude, airspeed and altitude use their own instruments. |
| GPS NAV GIA 1, 2, COM 1, 2, XPONDER, DME / ADF | That radio or integrated unit |
| ENGINE INSTR, FUEL QTY, STALL WARNING | Engine instruments, quantity, stall warning |
| ROLL TRIM, PITCH TRIM, AP SERVOS | Trim motors, autopilot servos |
| ESSENTIAL POWER, BAT 2, AVIONICS | ESS BUS 1 feed, the backup battery, the avionics bus |
| STDBY ATTD A, B | MD302 on its own battery when both are out |
| CABIN LIGHTS | Instrument and cabin lighting |
| KEYPADS / AP CTRL | Autopilot controller |
| AUDIO PANEL | Marker receiver, audio panel lights and pilot routing |

Five breakers model the current and supply status only. Each publishes
`<name>_powered` for other equipment.

| Breaker | Why it has no further effect |
| --- | --- |
| EVS CAMERA | No camera fitted. The breaker has supply and short protection but no camera load |
| 12V & USB POWER | The 36 W accessory load drops; nothing in the simulator uses the socket |
| ICE LIGHTS | The converted cockpit has no ice light switch (the bolster position is blanked) |
| DATA LINK / WX | X-Plane has no failure flag for the datalink weather receiver |
| TRAFFIC | X-Plane has no failure flag for the traffic sensor |

When a whole distribution bus is dead in the model but X-Plane would
still power it, the plugin fails the matching X-Plane bus. X-Plane's
battery charge is held where its own voltage matches the model's resting
battery voltage.

### Ownership of failure flags

The plugin sets a failure flag to 6 only on a healthy component in
state 0. A failure that was scheduled or active before the request is
left alone. If someone repairs a component the plugin failed, for
example from X-Plane's failure menu, the breaker stays out and its rating
turns amber until the breaker or the panel is reset. X-Plane cannot tell
two tools apart when both write 6. Avoid failing the same component from
two places.

### What lasts and what resets

Pulled breakers, blown fuses, practice faults and battery charge last
for the flight. A new flight or a different aircraft starts with a
serviceable system and full batteries. While the simulator is paused, or
for a frame the plugin rejects (a hitch longer than a second, an
implausible reading), the plugin hands every failure flag back and holds
the network as it is. Replay and disabling the plugin start it over.

## Windows and commands

* **Plugins → SR20 G6 → Electrical panel and simulated failures** opens
  the Systems window on its Electrical tab: the three voltages and
  currents the engine page shows, each alternator and battery, relay
  states, minutes of battery left, every panel bus, the practice faults
  and any open breakers or fuses.
* **Circuit breaker panel** opens a drawing of the panel in Figure 7-11
  order. Select a breaker to pull or reset it. Right-click shorts that
  circuit for practice. A green rating means the bus is powered.

The 3-D cockpit has the panel too, on the left side of the centre
console: every cap is clickable (it runs `cb_<key>`) and stands about
6 mm out while its breaker is open (`cb_<key>_open`). Layout, legends and
how they are made are in [geometry.md](geometry.md#breaker-panel).

All commands and datarefs share the prefix `sr20g6/field/`.

| Command | Action |
| --- | --- |
| `cb_<key>` | Pull or reset one breaker. Keys are in the table below |
| `short_<key>` | Short one circuit, or clear the short. Not available on ESSENTIAL POWER, BAT 2 and AVIONICS |
| `fault_alt1_volts`, `fault_alt2_volts` | That regulator runs away high. Above 32 V the protection opens the alternator's breaker |
| `fault_no_trip` | The overvoltage protection does not act |
| `fault_diode` | The MAIN DIST 2 to essential diode conducts both ways |
| `fault_gps1`, `fault_gps2` | Interrupt or restore an individual receiver without pulling the GIA or its radios. Available on Guidance in 1.39 |
| `cb_mech_pump`, `cb_flow` | Engine-driven fuel pump fault, fuel flow sensor fault (kept from 1.19) |
| `ground_power` | Connect or remove a 28 V cart |
| `cb_reset` | Push every breaker in, replace fuses, clear practice faults and shorts. Battery charge stays |
| `electrical`, `breakers` | Show or hide the two windows |
| `standby_keep_on`, `standby_power_off` | The MD302's choices during its ground countdown: stay on, or off now (only while on its own battery) |
| `standby_fail` | Training fault: the MD302 itself fails. `cb_reset` repairs it |

Breaker keys: `conv_lights`, `ac_cond`, `alt1`, `ac_compr`, `cabin_fan`,
`starter`, `fan1`, `nav`, `strobe`, `pitot`, `flaps`, `landing`, `evs`,
`usb`, `mfd_a`, `fan2`, `gia2`, `com2`, `adahrs2`, `pump`, `pfd_b`,
`alt2`, `gea`, `stall`, `roll_trim`, `pitch_trim`, `ess_power`, `bat2`,
`gia1`, `com1`, `adahrs1`, `stby_a`, `pfd_a`, `avionics`, `ice`,
`stby_b`, `mfd_b`, `cabin_lights`, `fuel_qty`, `ap_servos`, `keypads`,
`cabin_air`, `dme`, `audio`, `datalink`, `xpndr`, `traffic`.

Read-only datarefs. Check `electrics_ready` before reading the rest.

| Dataref | Meaning |
| --- | --- |
| `m1_volts`, `m2_volts`, `ess_volts`, with `_amps` and `_alert` | The engine-page readings. M1 and M2 are sensed at the two main distribution buses, ESS at ESS BUS 2 |
| `alt1_amps`, `alt2_amps`, `alt1_online`, `alt2_online`, `alt1_alert`, `alt2_alert` | Alternator output |
| `bat1_` and `bat2_` with `amps`, `volts`, `charge_pct`, `wh`, `minutes`, `relay`, `available`, `discharge_w` | Batteries. Charging is positive. `minutes` is −1 unless discharging |
| `bus_<name>_volts`, `bus_<name>_amps` | Each node: `ess1`, `ess2`, `main1`, `main2`, `main3`, `noness`, `ac1`, `ac2`, `avionics`, `conv`, `mdb1`, `mdb2`, `edb`, `bat1_terminal`, `bat1_relay` |
| `cb_<key>_open`, `_blocked`, `_amps`, and `short_<key>` | 0 in, 1 pulled, 2 tripped. Blocked means X-Plane holds that item failed |
| `breakers_open`, `fuses_open` | Counts |
| `fuse_<key>_amps`, `fuse_<key>_open` | MCU link current and latched state, including `fuse_conv_open`. A breaker reset cannot replace a fuse |
| `pfd_powered`, `mfd_powered` | Power present at either input. A powered unit can still fail or show invalid data |
| `source_mask` | ALT 1 (1), ALT 2 (2), ground power (4), BAT 1 (8), BAT 2 (16) |
| `backup` | 0 alternator or ground power, 1 BAT 1 with or without BAT 2, 2 BAT 2 alone, 3 unpowered |
| `ground_power`, `external_relay`, `external_amps`, `starter_amps` | External power and starter |
| `standby_battery_min` | Minutes left in the standby module's own battery |
| `standby_mode`, `standby_showing`, `standby_failed`, `standby_on_battery`, `standby_charge_pct`, `standby_low_battery`, `standby_countdown_s` | The MD302 module: 0 off, 1 starting, 2 aircraft power, 3 own battery, 4 ground auto-off countdown |
| `standby_capacity_min` | Writable. Minutes of a full module battery (60). A test input: tests shorten it to see the battery run flat |
| `pfd_fan_fail`, `mfd_fan_fail` | 1 while that display is powered and its fan breaker is out |
| `<name>_powered` | 1 while the circuit is fed: `conv_lights`, `cabin_fan`, `mfd_fan`, `pfd_fan`, `evs`, `usb`, `ice_light`, `keypads`, `audio`, `datalink`, `traffic` |
| `electrics_interruptions` | Stretches this flight where the plugin sat out frames outside pause |

## Power continuity with the engine stopped

In 1.37G the engine sample could reject a short reverse shaft movement
as the unfired engine settled. The network retained the breaker's open
state internally but stopped imposing that state on the simulator.
The 1.38 trial treats readings between −100 and −30 RPM as stopped only
while on the ground below 0.25 m/s with engine, starter and ignition off.
This extends the earlier small-negative allowance. The upper bound on
reverse speed is a simulator input guard. The service interlock still
checks actual shaft speed and inhibits service at 1 RPM or more in
either direction.

`parked_card.py` uses BAT 1 with the simulated pitch trim breaker out.
The observer records the shaft, electrical activity, breaker, native
failure and service access together. It never drives the propeller or
the trim motor. A run with no recoil checks continuity but cannot
demonstrate the correction. Check the separate motor and cutout
exercise in [forces.md](forces.md#parked-simulator-check) as well.

## Audio panel power loss

The [POH, 3A-23](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=119)
and [GMA 350/350c guide](https://static.garmin.com/pumac/190-01134-12_L.pdf#page=38)
describe the direct pilot connection to COM 1 with a dead audio panel.
The trial models this through X-Plane's pilot selectors. With a radio bus
live and the panel unpowered, it selects COM 1 for the pilot microphone
and receiver, deselects COM 2 and the two NAV monitors, and extinguishes
the panel indicators. Opening the COM 1 breaker can silence the receiver
even then. The bypass cannot restore a failed radio.

The plugin never operates PTT, changes frequencies or volume, or selects
copilot audio. It waits for an idle transmitter before changing selectors.
It restores the previous selection if it still owns the entire route.
An external change inhibits further writes until the panel recovers.
Missing controls or activity indications disable selector writes.
`audio_direct` reports confirmed selector readback and
`audio_selection_blocked` reports loss of control of the route.
Separate pilot headset, speaker and microphone circuits and actual
intercom sound are outside the test.

For a simulator check run [audio_card.py](audio_card.py) in the cold
trial with COM 2 and NAV 2 selected by the test. It checks the panel
breaker, COM 1 breaker, AVIONICS master and both restorations. Use
`audio_card.py review path/to/audio.json` for offline review. The 1.37G
baseline left COM 2 and NAV 2 selected and the lamps lit at all four
unpowered observations. The recorded PTT and transmit indications were
inactive and neither frequency changed.

## Convenience lighting

The 1.38 trial models the optional installation described on POH 7-57
and 7-58. Use the three detents on the headliner ahead of the dome.
The separate reading lamps still use CABIN LIGHTS.

| Switch | Dome and footwells | Both steps | Baggage compartment |
| --- | --- | --- | --- |
| OFF | Dark | Dark | Dark |
| AUTO (initial) | Either cabin door open | Either cabin door open | Baggage door open |
| ON | Lit | Either cabin door open | Baggage door open |

The five-amp CONV LIGHTS breaker and its upstream fuse must both conduct.
The feed comes directly from BAT 1 even with the master off. With aircraft
power off, an open door or selection starts a three-minute timeout.
The POH specifies several minutes. The exact delay and the assumed draws
of 0.02 A for the controller, 0.55 A for dome and footwells, 0.20 A for
steps and 0.16 A for baggage are estimates. The switch geometry, spill
and colours are estimates. The remote key fob is absent.

The [Spectra supplement 11934-S56, pp. 3–5](https://www.aeroccidente.com/wp-content/uploads/2020/06/POH-Cirrus-SR20.pdf#page=337)
describes two more pairs of lights. With the headliner switch at AUTO or ON,
either cabin door starts **60 seconds** of downward wingtip lighting. Closing
both doors ends it immediately. A baggage door alone has no effect. With
BAT 1 off, the halo lights follow the same door timer. With BAT 1 on,
they remain lit on the ground and below about 300 ft AGL. The OFF detent
disables both pairs. AMM 33-40 for the selected installation places both
on the five-amp CONV LIGHTS breaker. The original supplement disagrees
on the breaker rating and bus. We use its door and height logic where
it agrees with AMM 33-40 pp. 1–2. Five-minute key-fob operation is outside
this configuration.

The trial estimates 0.24 A for both downward lamps and up to 0.40 A for
both halos. The X-Plane photocell controls brightness with an estimated
20% night minimum. The lens material can light on the permanent feed
even with the main buses off. The native halo light emitters still depend
on simulator bus power. Neither beam pattern nor brightness is calibrated.

The **12V & USB POWER** breaker is separate. AMM 24-50 lists two dual
USB outlets plus a power card for the 12 V outlet and noise-cancelling
headsets. With nothing plugged in, 1.37G budgeted 0.20 A. Keeping that
estimate and adding full-brightness halos gave 10.02 A in the BAT 1
meter test, narrowly outside the 0–10 A range. With the headliner
switch OFF the result was 9.66 A.

The trial uses the no-load limit of 25 mA per dual outlet from the
[AeroPower specifications](https://sarasotaavionics.com/avionics/aeropower)
and the 80 mA typical draw of a comparable [28 to 12 V converter](https://www.craneae.com/sites/default/files/2025-09/SMFLHP%252520Series%2525E2%252584%2525A2%252520Datasheet.pdf#page=8),
3.64 W in total at 28 V. Both are estimates from related products.
The headset load is zero. The simulated accessory still adds 36 W
on the input side. Both headliner settings must meet the AMM current
range. This circuit is on MAIN BUS 3 and does not draw on BAT 2.

Under `sr20g6/field/`, the commands are `cabin_light_off`,
`cabin_light_auto` and `cabin_light_on`. Monitor `cabin_light_mode`
(0, 1, 2), `conv_remaining_s`, `dome_lit`, `steps_lit`, `baggage_lit`,
`wingtip_remaining_s`, `ground_lit` and `halo_level`.
`conv_lights_powered` reports the circuit, including when every lamp is dark.
`lighting_card.py --shots ROOT` exercises all three door handles, the
selector, the breaker and a simulated short in a parked disposable trial.

In the fixed 1296 × 759 test view, add `--spill` to capture three
frames each with the door open and selector OFF, during the AUTO
interval, and after expiry. Run `python tools/sr20g6/wing_lights.py
CARD_FOLDER` against the result. It checks both sides of each
exposure, the camera, clock and image hashes. The strip and pavement
each need visible contrast against a nearby background relative to
both dark states. The minimum increases of 30 and 5 on an 8-bit scale
are image regression checks only.

The downward lights use explicit [OBJ8 hide conditions](https://developer.x-plane.com/?article=obj8-file-format-specification)
on loss of electrical control or removal of the ground light request.
The recognition strip has its own material and brightness control.

## Standby attitude module

The MD302-type module on the left bolster has two power feeds and a
separate battery. See [Mid-Continent guide 9017846](https://assets.mcico.com/assets/products/PilotsGuides/MD302_pg.pdf)
and the [knob instructions](avionics.md#using-the-standby-instrument-in-138).
The model is in `crates/sr20g6-core/src/md302.rs` with its simulator
adapter in `plugins/sr20g6-field/src/standby`.

* **Power.** STDBY ATTD A (ESS BUS 1) and STDBY ATTD B (MAIN BUS 1)
  through diodes, POH 7-19 and 7-20. Either feed runs it.
* **Start-up.** About five seconds of power-up test before it shows
  anything (Mid-Continent pilot's guide 9017846, p. 2). The guide gives
  no separate attitude alignment time. A module that was already running
  when the flight loaded comes up at once.
* **Own battery.** It switches to the internal battery at once when both
  feeds go (guide p. 30) and runs at least 60 minutes from a full charge
  (pp. 30 and 39); the model uses 60. The low-battery symbol shows below
  20 % (p. 31). Empty, it goes dark. It recharges on aircraft power
  (p. 37); two hours from empty is an estimate.
* **On the ground.** On its battery with no airspeed (below 20 KIAS, an
  estimate) it counts 60 seconds down and switches off unless the pilot
  keeps it on (p. 32): `standby_keep_on`, or `standby_power_off` to stop
  at once (p. 28).
* **What it shows.** On the 1.38 trial the `SR20_MD302` device draws
  attitude, indicated airspeed, altitude and vertical trend. Its drawing
  follows the module's own power state. The training fault `standby_fail`
  places a red cross over each pane. Dark, starting or failed, the plugin
  holds `rel_ss_ahz`, `rel_ss_alt` and `rel_ss_asi` failed. The simulator
  continues to supply the sensor data. This does not model separate pipe
  dynamics or a real inertial alignment.
* **Pressure.** The live primary setting feeds X-Plane's standby setting
  when the PFD comes online and when primary BARO changes (POH 7-21).
  The standby setting remains adjustable in between. The original
  Systems window controls remain available. Loss of primary power or
  Garmin equipment does not by itself switch the MD302 off.

On the 1.37G reference, switching off all aircraft power left both native
panes black even when the standby model reported that it was running.
The native surfaces remain a fallback if device registration fails in 1.38.
Verify `standby_device`, advancing `standby_draws` and the captured glass
before crediting the powered display. Run `standby_card.py --shots ROOT`
on the ground and `standby_card.py --air --shots ROOT` after a paused
6,000 ft `trial.py --wb-route` cruise. Supply the trial ACF and version,
port and fresh output directory for each card.

## Alerts

* [POH 2-10](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=36)
  gives a 24.5 to 32 V normal band. Low main voltage is a caution, low
  essential voltage a warning, and high voltage a warning on all three.
  With the engine running, ALT 2 current below 2 A for 20 seconds gives
  a caution. ALT 1 needs Main Bus 1 below 27 V as well: the AMM's
  operational check (5-30) states that condition for ALT 1 only, and a
  healthy ALT 1 can carry less than 2 A. AMM 24-30 and the POH give only
  the 2 A rule, so this is a reading of the AMM. [POH 3A-12](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=108)
  describes unexpected BAT 1 discharge with ALT 1 operating normally:
  more than 5 A for 30 seconds with the engine running, ALT 1 supplying
  2 to 100 A and M1 in the normal band.
* [POH 3-24 and 3-25](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=80)
  and [3A-10 and 3A-11](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=106)
  set the fuel imbalance advisory above 5.5 US gal, caution above 7.5
  and warning above 9.5. A tank below 1 gal gives a warning. Sensed or
  totalized fuel at or below 10 gal gives a caution, below 7 a warning.
  [Section 7-43](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=269)
  adds a single-side advisory below 8.2 gal and a caution when both
  sides are below it. Failed quantity sensing suppresses side and
  imbalance estimates. A flow sensor fault excludes the totalizer.

Severity values are 0 none, 1 advisory, 2 caution, 3 warning, on the
bus alerts, `bat1_alert`, `alt1_alert`, `alt2_alert`, `fuel_imbalance`,
`fuel_low_left`, `fuel_low_right` and `fuel_low_total`. These cover a
subset of the Perspective+ alerts. The [CAS window](cas.md) is separate.

## Estimates and known differences

The structure and the set points come from the handbooks. These numbers
do not, because neither source gives them:

* **Load currents.** The AMM 24-30 meter test calls for 0 to 10 A of
  discharge and 24 to 28 V on BAT 1 with avionics on. The trial draws
  about 9.6 A with the headliner lights off in the unit test.
  See the [avionics load assumptions](#avionics-load-assumptions).
  Other estimates include pitot heat 5 A, landing lights 4 A, NAV 1 A, fuel
  pump 3 A, flap motor 6.5 A while moving, strobes 2 A, cabin fan
  3.2 A a step and air conditioning 14 A at 28 V. Electronics hold
  power between 18 and 32 V. Motors, heaters and coils act as resistors.
* **Alternator output against RPM.** Both alternators are belt driven.
  ALT 1 begins output at 450 RPM and ALT 2 at 600 RPM, and they reach
  their ratings near 1,950 and 2,600 RPM. These speeds are estimates.
  An alternator that drops out needs 60 RPM more to return. A running
  alternator carries its own field. Without bus voltage it cannot start
  again.
* **Batteries.** BAT 1 is 24 V 11 Ah (AMM) and BAT 2 is two 12 V 7 Ah
  batteries. Internal resistance, charge acceptance and the loss of
  capacity at high discharge rates are estimates. A charged BAT 1 holds
  25.7 V under a light load, which keeps all three buses above the
  24.5 V caution with the avionics on. AMM 5-30 lists only the two
  alternator cautions in that state. The minutes shown assume the
  present load continues.
* **BAT 2 endurance.** The 1.38 trial uses a [load-dependent fit](#bat-2-calibration-in-138)
  to the POH's approximate PFD time. The installed reserve, electrical
  loads and recharge behavior still need independent measurements.
* **Relay and contactor coils**, the starter's resistance and the ground
  cart's 28 V stiffness.
* **Standby module battery.** 60 minutes is the maker's minimum. The
  recharge rate is assumed.
* **Light ALT 1 load.** With every optional load off and BAT 1 charged,
  ALT 1 carries about 2.3 A in this model. AMM 5-30 expects ALT 2 to
  show the larger load in normal operation. The real aircraft's bare
  ALT 1 load is not published.
* **ESS reading.** POH Figure 7-12 shows the essential voltage equal to
  M2. The AMM's functional test puts it 0.7 V lower, and so does the
  model.
* **The default cockpit.** The card's new flights load with the landing
  light switch on and a 36 W accessory in the 12 V socket. Together they
  add about 6 A to MAIN DIST 1. Switch both off before comparing a
  battery reading with the AMM's meter test.
* **Margin on battery.** With BAT 1 alone and the avionics on, M2 and
  ESS sit 0.15 V above the 24.5 V alert. Adding the landing lights puts
  both below it. The real margin is not published.

Limits of the X-Plane side:

* X-Plane's generator loads the engine. With an alternator held failed
  the idle speed rises by about 100 RPM.
* The five circuits listed above have no simulator equipment failure to
  trigger when pulled.
* The radio receiver gate and the avionics load estimate from 1.19 still
  read X-Plane's own bus voltages.
* A hitch longer than one second hands X-Plane's failure flags back for
  that frame, so a failed item can flicker on once.

### Avionics load assumptions

The trial represents a dual-ADAHRS G6 with GIA 63W navigators and
an external position source for the transponder. Equipment options
vary. See [POH section 7](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=296)
and the [Perspective+ system description](https://static.garmincdn.com/pumac/190-02183-03_a.pdf#page=21).
These budgets combine documented ratings with estimates. The installed
aircraft's currents have not been measured.

| Branch | Modeled power per unit | Basis |
|---|---:|---|
| GPS NAV GIA 1 and 2 | 27.5 W | [GIA 63W §1.4.10](https://static.garmin.com/pumac/GIA63_GIA63W_InstallationManual.pdf#page=16), P605 without superflags |
| COM 1 and 2 | 8.25 W receive, 118.25 W transmit | P601 budget at 27.5 V in the same table, also [Garmin Table 2-1](https://static.garmin.com/pumac/190-00716-N1_01.pdf#page=43) |
| ADAHRS 1 and 2 | 10.45 W | [GSU 75 installation manual](https://www.scribd.com/document/741231810/GSU-75-ADAHRS), including GMU 44 |
| XPONDER | 10.08 W | [GTX 345 Table 2-1](https://static.garmin.com/pumac/190-00734-11_08.pdf#page=28), typical with external GPS |
| AUDIO PANEL | 11.2 W | [GMA 350c Table 1-4](https://fccid.io/m/2614887de054769d8a2404ee41f9fade5f10c7ec28e9e9db72651379cf41b16f.pdf#page=16), typical |
| ENGINE INSTR | 5.6 W | Estimate within [GEA 71](https://static.garmin.com/pumac/GEA71_InstallationManual.pdf#page=10) base and full loads |
| STDBY ATTD | 6 W total | [MD302 guide Rev K](https://assets.mcico.com/assets/products/PilotsGuides/MD302_pg.pdf#page=43), nominal |
| PFD and MFD | 21.84 W each, 28.56 W at or below −15 °C | Estimate for the 12-inch option using other display sizes |

The two modeled display faces measure 12.07–12.10 inches diagonally.
The [G6 equipment list](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=296)
offers the GDU 1250A at this size. The matching electrical load sheet
was unavailable. Garmin's installation data for another aircraft give
0.70 and 0.90 A for the [10-inch GDU 1050A](https://static.garmin.com/pumac/190-00716-N1_01.pdf#page=43)
and 0.90 and 1.20 A for the [15-inch GDU 1550](https://static.garmin.com/pumac/190-00716-N1_01.pdf#page=44)
in warm and cold air. Linear interpolation in nominal diagonal gives
0.78 and 1.02 A at an assumed 28 V. This approximates the electrical
budget, including a cold display load for the entire cold test. There
is no sensor for the temperature of the display itself. Either feed
can carry the entire load, and the two feeds never double it.

The plugin reads `sim/atc/com1_tx` and `com2_tx` when present. Otherwise
it assumes receive. It never keys the radio. The host test supplies
synthetic transmitter states and checks the two breaker currents separately.

### Starter recovery in 1.39 AE

On BAT 1 the [observed charge response](../../docs/sr20g6/systems-1.39.md#bat-1-current-after-starting)
changes the current the battery can accept in the DC network. All
ammeter, bus and caution calculations still use the solved currents.
The same state of charge supplies energy on the next discharge.

* Count starter current up to the discharge actually supplied by BAT 1.
  Normalize 300 A·s to one start. A smaller contribution, including a
  start assisted by an external supply, produces a proportionally smaller
  response. Consecutive starts cannot raise the slow term above 2 A.
* The first positive current assigns the corresponding fraction of recent
  draw to a short recovery term. At 0.14 Ah it contributes 8 A initially.
  It decays with a 24-second time constant. The 2 A term decays with a
  1,400-second time constant. Other recent discharge retains the earlier
  response. On BAT 2 both starter contributions stay zero.
* Each time step scales both decays by the fraction of requested current
  actually delivered. With no current there is no charge recovery.
  The 25 A acceptance limit and 95% charge efficiency still apply. Stored
  charge cannot exceed 100%. The residual float current then supplies no
  additional stored energy. Heat loss and battery aging are unmodeled.

In a hidden trial use [start_card.py](start_card.py) with `--warmup
--measure-charge`. Repeat separately with `--warm-restart` and optionally
`--hot-hold`. The ammeter check integrates simulated current and compares
it with the change in charge. It reports the first two minutes, including
the final idle for short runs. Keep these readings separate from the
cold-start recorder population.

Use [main_battery.py](main_battery.py) only on a fresh disposable 1.39
run. Supply the standard session deadline, aircraft and output arguments.
The `--preview` option exercises the load switches, backup and simulated
cart without waiting for exhaustion. A full run checks the time bracket
of the relay release, the three native buses, both display feeds, the
separate essential supply and a subsequent recharge. This load case is a
simulator stress test. It has no target aircraft endurance.

### BAT 2 calibration in 1.38

The [SR20 G6 POH, 3-13](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=69)
gives approximately 30 minutes for the PFD on BAT 2 in the cabin-fire
discussion. It does not specify the test load, initial temperature or an
installed discharge curve. [Section 7-46](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=272)
describes two series-connected 12 V, 7 Ah batteries. The series pair has
24 V nominal and the same 7 Ah rating.

The [Cirrus replacement part listing](https://www.aircraftspruce.ca/catalog/appages/cirrusacidbattery_08-19186.php)
identifies the NP7 family. The simulator uses the constant-current points in
[EnerSys Table 3](https://www.enersys.com/493c0d/globalassets/documents/product-documentation/genesis/np/emea/us-np-am-003-genesis-np--datasafe-npx-application-manual-us-np-am-003-jan-11.pdf#page=8)
to vary usable capacity with discharge current. A bench curve alone gives
about 70 minutes with the revised essential loads. The earlier 1.37G
model with its own loads sustained the PFD for about 78 minutes.

**Calibration assumption.** For the simulated emergency reserve, 1.38 uses
43.5% of the modeled charge range on both discharge and recharge. The
factor fits the approximate time in the handbook. It is an assumption
about the training scenario, with no measured capacity or aging result
for this airframe. It also affects recovery from partial discharge.
The model integrates current as loads and voltage change. Resistance
rises in the final 10% to give 19.19 V at 4.2 A, near the 12-cell
endpoint in Table 3. At zero service charge the simulation stops
supplying energy. The resting pair still shows 22.8 V within the
range of [Figure 6](https://www.enersys.com/493c0d/globalassets/documents/product-documentation/genesis/np/emea/us-np-am-003-genesis-np--datasafe-npx-application-manual-us-np-am-003-jan-11.pdf#page=9).
An energized essential bus can recharge it. The energy boundary is a
modeling assumption. The manufacturer gives discharge endpoints,
not aircraft relay thresholds. There is no timed cutoff.

`bat2_charge_pct` describes remaining simulated service charge.
`bat2_wh` retains the original nominal scale of 168 Wh at 100% for
compatibility. Multiplying that nominal value by the remaining percentage
does not give usable energy. The displayed minutes project the present
power draw at the midpoint of the remaining charge. Transmitting, a
breaker opening or another supply coming online changes the projection.

The compiled plugin produced these one-second measurement brackets in
the host tests. Timing begins at the first recorded sample after isolation.
These tests measure the electrical feed. Only X-Plane can confirm what
appears on the display.

| Host case | Initial draw | First estimate | Last powered V | PFD feed lost after |
|---|---:|---:|---:|---:|
| Reference essential loads | 3.57 A | 30.29 min | 18.97 | 1,827–1,828 s |
| −20 °C, extra display load | 3.84 A | 27.15 min | 18.57 | 1,638–1,639 s |
| COM 1 and GIA 1 disconnected | 2.11 A | 60.41 min | 20.72 | 3,688–3,689 s |

The cold case changes the electrical load. The model has no independently
calibrated cold battery chemistry. Use these numbers only for simulator
comparisons.

## Checks

Offline, run by `build.ps1` and the Python suite:

* [`elec/tests.rs`](../../crates/sr20g6-core/src/elec/tests.rs) in the
  model crate holds the network to the POH and AMM
  figures: bus assignments, breaker and fuse ratings, the meter test
  (BAT 1 at 5 to 9.5 A, every bus 24 to 28 V), the functional-test bands
  (ALT 1 up to 72 A, ALT 2 2 to 50 A, essential 22 to 26 V on BAT 2),
  alternator loss in each direction, excitation, overvoltage trip,
  shorts, essential feeds, starting and external power. It also runs
  engine spin-up ramps and 60,000 random steps of switch, load, fault
  and RPM changes, and requires every step to settle with physical
  voltages.
* [`electrics/tests.rs`](../../plugins/sr20g6-field/src/electrics/tests.rs)
  in the plugin drives the X-Plane adapter against an in-memory cockpit: every consumer mapping, flag ownership, pause,
  rejected frames, replay, fuses, alerts and fuel thresholds.
* `tests/contract.py` loads the built plugin in a headless host.
* `tests/headless_breakers.py`, `headless_standby.py` and `headless_windows.py`,
  run by `tests/headless.py`, load the built plugin in the same host.
  Every breaker is pulled and reset on its own and compared with the
  table above both ways (what should change does, nothing else does);
  then two-feed units, the AVIONICS bus, a failure the pilot set first
  (kept through pull, reset and disable), several breakers out at once, a
  short that trips again, pause, replay, `enabled`, another aircraft, a new
  flight and the landing-light switch. The standby scenarios cover the
  ground countdown, keep on, power off, flight on its battery, a battery
  run flat and the recharge, the capacity limits, its own failure, G1000
  failures and pause. The windows scenario opens, draws and closes each
  plugin window and checks the test pointer stays inert until written.
* `tests/test_electrical_card.py` checks the simulator card's limits.

In the simulator, `electrical_card.py` flies two stationary cards at
KCDW in still air and compares 32 samples with handbook bands. For the
AMM meter test it switches the landing lights and cabin fan off and
unplugs the accessory, then puts them back. Add `--engine` for the
alternator card and `--shots <X-Plane root>` for pictures of both
windows. `start_card.py` covers the starter and idle.

### Simulator results, 14 December 2026

The build corrected against the G6 AMM flew eight cards in one hidden
session. Both engine cards and the start card passed, and the two engine
cards agreed within 0.01 V and 0.1 A. Five cold cards were flown. The
first stopped on a fault in the card script. The next two failed the
meter-test band: the card had left the landing lights on, and BAT 1
read 13.2 A against the AMM's 10 A. With the card corrected, the last
two passed and their battery samples agreed within 0.01 V and 0.1 A.
The plugin was the same file for all eight.

| Condition | M1 | M2 | ESS | ALT 1 | ALT 2 | BAT 1 | Reference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| BAT 2 only | 0 V | 0 V | 24.87 V | | | | POH 4-6: 23 to 25 V. BAT 2 −2.9 A, 84 min |
| BAT 1 + BAT 2, default cockpit | 25.31 V | 24.60 V | 24.87 V | | | −10.2 A | M2 one diode below M1 |
| The same with avionics and NAV lights | 25.20 V | 24.48 V | 24.86 V | | | −13.1 A | 48 min of BAT 1 |
| AMM meter test: BAT 1 and avionics, landing lights off, nothing plugged in | 25.36 V | 24.64 V | 24.65 V | 0 | 0 | −8.7 A | AMM: no more than 10 A, each bus 24 to 28 V |
| BAT 1 only, same cockpit | 25.42 V | 24.71 V | 24.71 V | | | −7.0 A | Essential through the diodes |
| Ground power | 27.54 V | 26.83 V | 26.84 V | | | +7.2 A | Cart 20.9 A |
| Idle, 724 RPM | 27.66 V | 28.64 V | 27.91 V | 7.8 A | 11.9 A | +0.3 A | Both regulators at their set points |
| Both alternators, 1,781 RPM | 27.66 V | 28.64 V | 27.91 V | 7.8 A | 11.9 A | +0.3 A | POH 27.7 and 28.7 V. AMM: ALT 1 up to 72 A, ALT 2 2 to 50 A |
| ALT 2 off | 27.61 V | 26.87 V | 26.90 V | 19.0 A | 0 | +0.3 A | ALT 1 takes the MAIN DIST 2 loads |
| ALT 1 off | 25.44 V | 28.64 V | 27.91 V | 0 | 11.9 A | −6.7 A | BAT 1 carries MAIN DIST 1 |
| Both off | 25.11 V | 24.38 V | 24.87 V | 0 | 0 | −15.4 A | BAT 2 holds the essential buses |
| ALT 2 overvoltage fault | 27.60 V | 26.87 V | 26.88 V | 21.0 A | 0 | +2.1 A | ALT 2 breaker tripped above 32 V |
| BAT 1 off, ALT 1 running | 27.67 V | 28.64 V | 27.91 V | 6.8 A | 11.9 A | 0 | ALT 1 carries its own field |
| BAT 1 off, ALT 1 cycled | 0 V | 28.64 V | 27.91 V | 0 | 11.9 A | 0 | ALT 1 cannot start without bus voltage |

Also confirmed in the simulator: NAV LIGHTS, AVIONICS and ESSENTIAL
POWER breakers switch their X-Plane equipment off and back on, a shorted
STROBE LIGHTS circuit trips its own breaker only, and the starter
cranks through the model. After the start, idle settled at 733 to
742 RPM against the 700 to 750 band, with magneto drops of 66 and
68 RPM.

Every cold card recorded one rejected frame and the electrical state
survived it. The frame is most likely a hitch as the avionics boot.
That cause was not confirmed. The engine cards recorded none.

Sessions before the G6 AMM was to hand found three defects, each now
covered by an offline test:

* The network solver could fail to settle as ALT 2 came on line during
  engine spin-up. Its unfinished answer blew the ALT 1 fuse, so ALT 1
  never came on line and idle ran 100 RPM high.
* A stopped propeller reading a few RPM backward switched the plugin
  off.
* One rejected frame reset the whole electrical state: a pulled breaker
  went back in and the batteries refilled.

### Simulator results, 15 December 2026

Trial 1.24 build, one shared session, five cards, all passed:

* `breaker_card.py` pulled all 47 breakers cold on KCDW runway 22 with
  both batteries and the avionics on. Every change matched the table
  above and every reset left nothing behind. The headless host gives the
  same 47 results once its landing-light switch is seeded on, as a
  runway start leaves it. CABIN LIGHTS does not darken the G1000
  displays in daylight.
* The same card took the standby module through aircraft power loss,
  the ground countdown, keep on, a one-minute test battery (flat after
  56 s), the power-up test, G1000 air-data and attitude failures (no
  effect) and its own failure.
* `windows_card.py --pointer` switched tabs, resized, scrolled and pulled
  a breaker through the test pointer.
* `breaker_shot.py` pictured the 3-D panel, its 47 click regions, and
  three caps pulled by their commands.

Subsequent simulator sessions covered [a convenience fuse and repair](../../docs/sr20g6/results-1.38.md#electrical-continuity),
[the ALT 1 voltage condition](../../docs/sr20g6/results-1.38.md#alternator-warning-with-and-without-the-engine),
[BAT 2 exhaustion](../../docs/sr20g6/results-1.38.md#bat-2-endurance-in-x-plane)
and [ALT 1 overvoltage, loss of both alternators and a shorted diode in
cruise](../../docs/sr20g6/results-1.38.md#electrical-faults-in-cruise-on-h).
The main-battery relay and the BAT 2 service limit are distinct endpoints.

### Automatic standby shutdown in the simulator

For a separate 1.38 trial, run `breaker_card.py --standby-close`
with the same `--xplane`, `--acf`, `--version`, `--port` and `--out`
arguments as for the 47-breaker exercise. This shorter check skips
the panel sweep. It moves the camera to the standby glass before
removing both feeds, selects KEEP ON and temporarily reduces
internal capacity from 60 minutes to one. It records the countdown,
battery discharge and automatic shutoff. Charge must fall while
both feeds remain disconnected. Both panes must go dark at zero.
After restoring capacity and aircraft power, it checks startup,
failure indications and recovery. It restores the original camera
and click-target setting.

Seven views are required. The [image checks](standby_card.py)
measure the two panes, the battery icon and both failure crosses.
Use the ordinary standby card for a manual OFF through the menu.
The shortened test cannot measure actual endurance.

## Cabin air in 1.38T

The [environmental panel](avionics.md#cabin-panel-in-138t) reads
the controller on Main 1, the blower and compressor clutch on
A/C 2 and the condenser on A/C 1. The Field network budgets
0.1 A for the controller, 3.2 A per blower step, 3 A for the clutch
and 11 A for the condenser at 28 V. The electrical solver treats
these as resistive loads. The values are estimates.

The trial treats the clutch and condenser as a coupled load. Loss
of either feed or a simulator HVAC failure inhibits both cooling
loads. The blower has its own feed and requires a working controller.
The original X-Plane HVAC failure groups all four breakers. Its
common failure indication cannot distinguish the lost circuit.
Use the Field breaker currents and blower indication for this check.
The aircraft continues to use its native fan and A/C actuators.

Under `sr20g6/field/`, inspect `cabin_controller`, `cabin_blower`,
`cabin_ac`, `cabin_recirc_available`, `cabin_recirc`, `hot_air_ratio`,
`cabin_floor_open` and `cabin_defrost_open`. The `cabin_outlet` number runs
from 0 for panel through 1 for panel and feet, 2 for all three and
3 for windshield. The six `vent_*_lamp` values contain the dimmed
lamp levels. All are read-only.
