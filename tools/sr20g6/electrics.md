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
| PFD on BAT 2 alone | About 30 minutes | No figure | About 80 minutes, see the estimates |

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

Units with two feeds run from either: the PFD (PFD A, PFD B), the MFD
(MFD A, MFD B), the standby attitude module (STDBY ATTD A, B) and the
two ADAHRS.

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
| PFD A + B, MFD A + B, ADAHRS 1 + 2 | The display or attitude and air data, when both feeds are gone |
| STDBY ATTD A + B | The MD302 module goes to its own battery (see [Standby attitude module](#standby-attitude-module)) |
| ALT 1, ALT 2 | The alternator loses its field and drops off line |
| BAT 2, STARTER | The backup battery, the starter |
| ESSENTIAL POWER, AVIONICS | Everything on ESS BUS 1, everything on the AVIONICS bus |
| CABIN LIGHTS | Instrument, panel and cabin lights (`rel_lites_ins`, `rel_clights`). POH 7-56: the displays go to their daytime photocell brightness, they stay on |
| A/C COND, A/C COMPR, CABIN FAN, CABIN AIR CONTROL | The air conditioning and cabin fan (`rel_HVAC`); all four must be in |
| KEYPADS / AP CTRL | The autopilot controller and FMS keyboard (`rel_otto`, POH 7-73) |
| AUDIO PANEL | The marker receiver and audio panel (`rel_marker`, POH 7-76). The fail-safe COM 1 path of POH 3A-23 is not modelled |
| AVIONICS FAN 1, 2 | `mfd_fan_fail`, `pfd_fan_fail` go to 1 while that display is powered: the MFD FAN FAIL and PFD FAN FAIL advisories of POH 3A-15 ([alerts](cas.md)) |

Every breaker, with what its pull does in X-Plane:

| Breaker | Consequence |
| --- | --- |
| CONV LIGHTS | Load only, see below |
| A/C COND, A/C COMPR, CABIN FAN, CABIN AIR CONTROL | Air conditioning and fan fail |
| ALT 1, ALT 2 | That alternator drops off line |
| STARTER | Starter fails |
| AVIONICS FAN 1, 2 | Fan advisory for the MFD, PFD |
| NAV, STROBE, LANDING LIGHTS | That light |
| PITOT HEAT, FLAPS, FUEL PUMP | Heater, flap motor and its indicators, boost pump |
| EVS CAMERA, 12V & USB POWER, ICE LIGHTS, DATA LINK / WX, TRAFFIC | Load only, see below |
| MFD A, MFD B, PFD A, PFD B, ADAHRS 1, 2 | The unit, when both its feeds are out |
| GPS NAV GIA 1, 2, COM 1, 2, XPONDER, DME / ADF | That radio or integrated unit |
| ENGINE INSTR, FUEL QTY, STALL WARNING | Engine instruments, quantity, stall warning |
| ROLL TRIM, PITCH TRIM, AP SERVOS | Trim motors, autopilot servos |
| ESSENTIAL POWER, BAT 2, AVIONICS | ESS BUS 1 feed, the backup battery, the avionics bus |
| STDBY ATTD A, B | MD302 on its own battery when both are out |
| CABIN LIGHTS | Instrument and cabin lighting |
| KEYPADS / AP CTRL | Autopilot controller |
| AUDIO PANEL | Marker receiver, audio panel |

Six stay load-only. Their circuit and current are modelled, and each
publishes `<name>_powered` for anything that wants to show it:

| Breaker | Why it has no further effect |
| --- | --- |
| CONV LIGHTS | Dome, footwell and baggage lights are generic light switches in the donor scripts; X-Plane has no failure flag for them |
| EVS CAMERA | Not fitted to this aircraft |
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
| `source_mask` | ALT 1 (1), ALT 2 (2), ground power (4), BAT 1 (8), BAT 2 (16) |
| `backup` | 0 alternator or ground power, 1 BAT 1 with or without BAT 2, 2 BAT 2 alone, 3 unpowered |
| `ground_power`, `external_relay`, `external_amps`, `starter_amps` | External power and starter |
| `standby_battery_min` | Minutes left in the standby module's own battery |
| `standby_mode`, `standby_showing`, `standby_failed`, `standby_on_battery`, `standby_charge_pct`, `standby_low_battery`, `standby_countdown_s` | The MD302 module: 0 off, 1 starting, 2 aircraft power, 3 own battery, 4 ground auto-off countdown |
| `standby_capacity_min` | Writable. Minutes of a full module battery (60). A test input: tests shorten it to see the battery run flat |
| `pfd_fan_fail`, `mfd_fan_fail` | 1 while that display is powered and its fan breaker is out |
| `<name>_powered` | 1 while the circuit is fed: `conv_lights`, `cabin_fan`, `mfd_fan`, `pfd_fan`, `evs`, `usb`, `ice_light`, `keypads`, `audio`, `datalink`, `traffic` |
| `electrics_interruptions` | Stretches this flight where the plugin sat out frames outside pause |

## Standby attitude module

The MD302-type module on the left bolster is modelled on its own
(`crates/sr20g6-core/src/md302.rs`, adapter `plugins/sr20g6-field/src/standby`):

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
* **What it shows.** While running, X-Plane's standby attitude,
  altimeter and airspeed work. Dark, starting or failed, the plugin holds
  `rel_ss_ahz`, `rel_ss_alt` and `rel_ss_asi` failed, so the instrument
  flags them. Its own failure is `standby_fail`.
* **Independence.** It reads nothing from the Garmin units: ADC, AHRS,
  PFD, GIA and ADAHRS breaker failures leave it running (plugin test
  `standby::tests`). Its barometric setting is X-Plane's separate standby
  setting (`barometer_stby_*`, and STANDBY BARO in the Systems window).
  The POH's automatic sync to the Garmin setting is the window's SYNC
  button, not automatic.

X-Plane's standby instruments also follow X-Plane's own bus power (the
conversion puts them on ESS and MAIN 1). With every aircraft source off
X-Plane is expected to darken them even while the module's battery would
still run it (not tried in the simulator); the battery case is tested
with both STDBY ATTD breakers out and the aircraft batteries on.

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

* **Load currents.** The AMM has no load table. It gives one total: in
  its volt and amp meter test, BAT 1 with the avionics on discharges at
  no more than 10 A and every bus reads 24 to 28 V. The standing loads
  are sized to give about 8.7 A there, for example a display 1.0 A and
  an integrated avionics unit 0.55 A. The larger loads stay estimates:
  pitot heat 5 A, landing lights 4 A, fuel pump 3 A, flap motor 6.5 A
  while moving, strobes 2 A, cabin fan 3.2 A a step, air conditioning
  14 A. Electronics hold their power as the voltage moves. Motors,
  heaters and coils act as resistors.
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
* **BAT 2 endurance.** POH 3-13 (engine fire in flight, ALT 1, ALT 2 and
  BAT 1 off) says BAT 2 keeps the PFD running for about 30 minutes. A
  new 7 Ah battery at the modelled 2.9 A essential load lasts about 80
  minutes. The two cannot both be measurements of the same battery:
  emptying 7 Ah in 30 minutes takes 14 A, or about 10 A allowing for the
  capacity lost at that rate, on ESS BUS 1 alone. That is the AMM's whole-aircraft
  ceiling for BAT 1 with every avionics load on (AMM 24, meter test).
  Even an end-of-life battery (the AMM's serviceable limit for BAT 1 is
  80 to 85 % of rated capacity, 24-30 capacity check) keeps the model
  above 60 minutes. The POH figure reads as the certification minimum of
  30 minutes of essential power after a generating-system failure (the
  old 14 CFR 23.1353(h) wording), not a test result. The model keeps the
  physical estimate. Plan on 30 minutes.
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
* A unit with no X-Plane failure flag keeps working when its breaker is
  out (the six load-only breakers listed above).
* The radio receiver gate and the avionics load estimate from 1.19 still
  read X-Plane's own bus voltages.
* A hitch longer than one second hands X-Plane's failure flags back for
  that frame, so a failed item can flicker on once.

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

Not yet checked in the simulator: a full aircraft battery discharge,
fuse blowing, the ESS diode short, ALT 1 overvoltage, the 27 V
condition on the ALT 1 caution, and behaviour in flight.
