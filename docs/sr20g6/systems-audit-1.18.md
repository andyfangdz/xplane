# SR20 G6 Field Edition 1.18 · Systems audit

> Source references in this record point at the C++ plugin of version 1.18, which the Rust crates `crates/sr20g6-core` and `plugins/sr20g6-field` replaced in 1.22. Those files are no longer in the tree.

**12 December 2026 · X-Plane 12.4.5-b1 · Windows x64 · Simulator study only**

**Use this build for normal instrument scans and selected systems demonstrations. Hold off on electrical emergencies and failed-sensor checklist practice.** The strongest evidence is on the flight displays. A simulated loss of one electrical supply can blank a screen that has a second supply in the reference airplane. With the essential supply still live, the model can also lose attitude.

The audit follows the path from a switch or fault through the equipment to what the pilot sees. The reference is the normally aspirated G6 with MD302 standby equipment, [Cirrus POH 11934-005 Reissue A](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=1) and [Garmin Perspective+ 190-02183-03 Rev A](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=1). The simulator uses the legacy X1000 with custom Field Edition pages. The assessment concerns behavior, independent of the chosen graphics.

| Practice area | Decision | What the evidence supports |
| --- | --- | --- |
| Normal displays and controls | **Use selectively** | Recognize the four-cylinder engine display, exercise the ground controls and inspect a verified loading plan. |
| Individual alternator loss | **Demonstration only** | Observe current transfer, the low-output indication and recovery at one cruise condition. |
| Essential-only operation and display reversion | **Hold** | Screen power, attitude and air data respond to the wrong combination of buses. |
| Load shedding and endurance | **Hold** | Short-term draw responds to loads. BAT 2 has two different energy budgets. Several breakers isolate only part of the circuit. |
| Starter limits and cold priming | **Hold** | The cooldown advisory misleads at both ends of the tested range. Cold priming needs validation. |
| Failed sensors, reserve fuel and W&B | **Hold** | Totalizer figures continue to change through a flow indication failure. Other pages suppress some dependent values. |
| Standby, alerts and coupled IFR | **Unverified** | Source independence, alert priorities, audio and full autopilot transitions still need end-to-end tests. |

## 1 · Display and attitude power

**High priority · Confirmed in X-Plane.** Two separate bus faults were applied to the parked aircraft, with both batteries and avionics on. Both screens were healthy first. Each fault was cleared and recovery checked before the next. M1 and M2 below mean the model’s distribution buses. The numbered circuit-breaker buses in the handbook have different names.

| Fault | M1 / M2 / ESS, volts | Observed in the cockpit | Reference expectation |
| --- | --- | --- | --- |
| Essential supply lost | 23.7 / 23.0 / 0 | PFD black. The MFD switched to flight instruments with attitude visible and airspeed, altitude and vertical speed flagged. | The PFD still has its B feed. Loss of ADAHRS 1 can affect its data. |
| Main distribution 1 lost | 0 / 22.9 / 23.9 | MFD black. The PFD showed ATTITUDE FAIL and invalid heading while retaining air data. | The MFD still has its B feed. ADAHRS 1 should retain power on ESS. |
| BAT 2 alone | 0 / 0 / 23.93 | The PFD powered up with ATTITUDE FAIL and invalid heading after 71.7 seconds. | ESS supplies both the PFD A circuit and ADAHRS 1. |

Reversion logic did engage. Both backup flags changed to 1 and eventually returned to 0 with both supplies healthy. The fault is which equipment is lost in the first place. A separate cold start on BAT 2 reproduced the attitude failure beyond the handbook’s typical 60-second alignment period. After adding BAT 1 and avionics, the PFD showed AHRS ALIGN, then restored attitude. The separate M1 fault isolates the power dependency.

The [distribution diagram and bus descriptions](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=273) and [display and ADAHRS sections](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=298) assign PFD A/B to ESS 1 and MAIN 2, MFD A/B to MAIN 3 and MAIN 1. MAIN 1 and 2 share the second distribution bus. MAIN 3 is on the first. The primary air data and attitude unit shares ESS 1. A second unit on MAIN 2 is optional. No conclusion here assumes that option is installed.

**Trace.** `SR20_G6.acf:28355,28393–94,28416` gives EFIS 1 and ADC 1 mask 4, EFIS 2 and AHRS 1 mask 1. `objects/garmins.obj:23,25` and the custom EIS power check (`native/eis.hpp:257`) also depend on one rail per display. An X-Plane bus fault simulates the loss of a distribution feed. It cannot distinguish every downstream fuse or breaker.

**Acceptance test.** Remove each A and B supply independently and then both, including a cold BAT 2 start. Log display power separately from sensor availability. Check the 3-D screens, pop-outs, engine strip, standby display and recovery against the same configuration. The surviving EIS also showed numeric data with ESS at zero. Compare loss of the ENGINE INSTR feed with a direct GEA failure.

## 2 · Alternators, batteries and breakers

**What worked in flight.** During a near-ISA 6,000 ft test at about 130 KIAS, 2,500 RPM and 22.3 inHg, the individual alternator failures produced the direction of current transfer expected from the [isolation diode and distribution arrangement](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=276). The corresponding low-output indication appeared after about 20 seconds in each case and cleared on restoration.

| Condition | ALT 1 / ALT 2, amperes | M1 / M2 / ESS, volts | Observation |
| --- | --- | --- | --- |
| Both operating | 3.60 / 35.61 | 28.00 / 28.75 / 28.05 | Both sources contributing |
| ALT 1 lost | 0 / 35.61 | 23.99 / 28.75 / 28.05 | BAT 1 supplied 3.60 A. M1 fell to battery voltage. |
| ALT 2 lost | 39.04 / 0 | 28.00 / 27.30 / 27.30 | ALT 1 picked up the load after the transient. |

**High priority · Two BAT 2 energy budgets.** The [POH battery ratings](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=272) correspond to nominal energies of 240 Wh for BAT 1 and 168 Wh for BAT 2. The aircraft gives both native batteries 240 Wh. The electrical monitor (`native/electrics.hpp:176`) subtracts the energy already spent from the individual ratings for display. With BAT 1 disconnected the simulator reported **238.38 Wh** for BAT 2 while the monitor reported **166.38 Wh**. That 72 Wh difference is present in the model. A specific error in minutes to blackout has yet to be measured.

Over 2.58 seconds the isolated BAT 2 draw was 148.54 W by the monitor and 148.95 W from the energy change. Opening the NAV circuit removed 3.0 A and added 3.01 minutes to the BAT 1 estimate. These are useful short-term checks. Repeat through discharge, brownout and recharge with a common energy model before relying on the timer.

**Confirmed circuit mismatch.** With FLAPS open, a 50% request left deployment at zero after 3.7 seconds. The UP lamp stayed at full brightness. The [flap circuit description](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=249) puts switch, actuator and lamps on that breaker. The failure mapping (`native/electrics.hpp:51`) interrupts only the actuator. The donor `SR22.systems.lua:662–672` still drives the lamps. Check all three positions, transit and restoration with the selector displaced.

**Partial coverage.** Opening PITOT HEAT removed 7.5 A with the switch on and closing it restored the load. Heating, icing and alert timing were outside this test. COM 2 maps to a combined NAV/COM fault, while [Figure 7-11](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=277) separates COM 2 from GPS NAV GIA 2. Measure the receiver, GPS, radio and guidance consequences independently before using that breaker for practice.

## 3 · Fuel, engine data and W&B

**High priority · Confirmed inconsistency.** Failing the tank senders crossed out the tank bars and left flow-based calculations available. Failing the engine data unit (GEA) crossed out engine, electrical, quantity and totalizer fields. Clearing those faults restored indications. These results narrow the issue to how individual sources feed the calculations.

With the separate flow fault `rel_FF_ind0 = 6`, ENGINE crossed out flow and removed endurance, range and economy. Yet Used and Remaining stayed numeric. A follow-up in the same flight kept the fault active while changing pages.

| Simulator time | Observation |
| --- | --- |
| 142.97 s | Flow failure confirmed. Accumulated use was 1.181 kg and estimated endurance had cleared. |
| 147.60 → 159.36 s | W&B current weight fell from 2,549.31 to 2,549.10 lb. Station moved from 142.6800 to 142.6791 in. The landing estimate was unavailable. |
| 162.26 s | Accumulated use had risen to 1.339 kg. ENGINE showed 0.5 gal used and 27.5 gal remaining with flow still crossed out. |
| 165.04 s | Fault cleared. Estimated endurance returned to 2.49 hours. |

The [POH fuel system](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=269) distinguishes the flow-based totalizer from the floats. The EIS (`native/eis.hpp:299`) keeps reading native fuel used, the calculator (`native/eis_data.hpp:11`) accepts it before testing flow, and the fuel alert logic (`native/electrics.hpp:241`) rejects that totalizer for low-total monitoring. The numeric precision therefore suggests more confidence than the alert logic allows.

**Important distinction.** The X-Plane fault is an indication failure. Exact behavior for a failed transducer versus a failed indicator needs confirmation for this Garmin installation. The run establishes the inconsistency across pages. It does not establish a required Garmin fallback. Define separate validity for each source, propagate it to every consumer and identify any retained or manually entered value. Test with a valid route, known tank quantities, and a fault during fuel entry.

The test setup put **36 gal** into the tanks but left the initial totalizer at **28 gal**. The resulting 48 lb difference explains why the loading plan was lighter than the 2,600 lb test setup. The change during the fault is the relevant measurement. A missing landing estimate in this run alone cannot establish the cause because no destination was entered. The forecast code (`native/eis.hpp:247`) explicitly clears it when flow fails.

### Other data paths

- **Outside air temperature.** With both `rel_g_oat` and `rel_tat_2` reading 6, indicated and ambient data stayed near 3.11°C. PFD and ENGINE still showed 3°C and ENGINE showed 6,002 ft density altitude. The display (`native/eis_display.hpp:137`) uses ambient temperature with a dual ADC-failure check. Establish which native fault actually invalidates the installed sensor before assigning the defect to the aircraft or simulator.
- **Integrated avionics.** On the ground, both GIA failure selectors read 6 and the receiver mask went from 3 to 0. NAV and COM showed crosses and the PFD showed DR and XPDR FAIL. ENGINE continued showing numeric engine, tank and electrical values. The mask returned to 3 on recovery. This exposes a potential data-path mismatch even though exact fallback behavior is unresolved. The [POH avionics architecture](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=302) routes engine and airframe data through the integrated avionics units. [Garmin Appendix A](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=521) also describes alert inhibition when associated sensors become unavailable. Verify the data path, invalid flags and alerts independently.

## 4 · Starting and engine condition

**High priority · Reproduced in the compiled plugin.** In an isolated 60 Hz host, a failed 9-second crank left no cooldown indication. A 31-second crank produced the same timer as a 10-second one. The display is advisory. These tests measured the timer, without attempting to restart an engine.

| Failed crank | Timer 0.1 s after release | At 5 s | At 30.1 s | Reference interval |
| --- | --- | --- | --- | --- |
| 9 s | 0 | 0 | 0 | 30 s |
| 10 s | 29.9 s | 25 s | 0 | 30 s |
| 31 s | 29.9 s | 25 s | 0 | 60 s after prolonged engagement |

The [normal-start reference](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=141) specifies cooling between cranks. The [caution](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=105) and [warning](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=91) distinguish prolonged engagement. The model (`native/engine_health.hpp:58`) sets a fixed 30-second timer only once cranking reaches 10 seconds. Test both sides of 10, 15 and 30 seconds, repeated attempts, successful firing and a simulated stuck relay. Verify the timer separately from any native START ENGAGED alert.

**Cold priming needs calibration.** With air and oil at 14°F, the [cold-weather procedure](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=155) includes a 5–10 second interval. The host gave the same 23 psi fuel pressure, 1.283 GPH, 5% throttle and 0.55-second cutoff crank to each case. A five-second prime produced zero extra penalty. Ten seconds produced a modeled 11.12% initial power loss, falling to 4.09% after three seconds. Wear stayed zero. The prime model (`native/engine_health.hpp:74`) treats the upper part of that interval as excess fuel. The host forced the running flag. This isolates the penalty and cannot predict real ignition success or the correct degree of roughness.

## 5 · Systems still needing evidence

These are code-review findings or untested scenarios. An absent aircraft-specific implementation can sometimes be covered by X-Plane. Verify the native behavior before assigning a failure.

| Area | Current evidence | Next discriminating test |
| --- | --- | --- |
| MD302 standby | The [standby reference](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=247) includes two supplies, baro synchronization and local adjustment. The aircraft uses pilot electric attitude, pilot IAS and pilot baro channels in `SR20_G6.acf:29763–80,30517–63`. A separate control path was not established. | Fail primary attitude and ADC independently. Check standby flags, each supply, local baro changes, and the distinct [alternate-static corrections](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=189). |
| Fuel delivery | The guarded selector blocked OFF from LEFT and RIGHT until released. Alternate air, alternate static, seven inspection commands and the initial fuel prompt responded. Sampling uses a shared water fault. | Trace one tank empty, selector transition, boost loss, mechanical pump loss, pressure decay, restart and quantity alerts. Check left and right separately. |
| W&B confirmation | The confirmation branch (`native/eis.hpp:390`) can mark a plan verified even if fuel writes become unavailable. It does not compare all three values with the requested result. Route matching (`native/wb_route.hpp:76`) has a weaker identity check when the destination reference is unresolved. | Simulate a lost write between edit and confirmation. Change Direct-To off plan while references resolve. Check that a failed edit or stale forecast cannot appear accepted. |
| Oil and propeller | Oil pickup (`native/condition.hpp:57`) scales displayed pressure and drives wear and power loss. At 2.75 qt the factor is 0.25. A forced coarse fault (`native/engine_health.hpp:35`) takes precedence over starvation. Native pressure and custom pressure can differ. | Compare an indication fault with actual modeled pressure loss. Record the [pressure warning](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=77), governor, RPM, power, wear and service state across reload. |
| Crew alerts and cabin | Full aircraft-specific logic for [pitot, flaps and brake alerts](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=114) and [CO](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=85) was not established. The inherited fan selector maps its first two positions to the same native fan command. | Record timed thresholds and inhibits, alert priority, acknowledgement and audio. Check fan, temperature, vents, A/C and defog against the selected equipment. |
| Guidance and autopilot | The [previous 1.18 run](../../tools/sr20g6/study-1.18.md) saw DR on both displays during a short en-route GPS outage with coupling retained. The current dual-GIA test was on the ground. | Follow source and mode changes through a coupled approach, loss and restoration, missed approach and trim or servo failure. Compare each phase with [Garmin §5.11](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292). |
| Preflight and emergency equipment | The inspection inputs operate the simulated check. Physical picking and contamination paths remain approximate. Previous [CAPS trials](../../tools/sr20g6/caps.md) ended airborne. | Check each cockpit and exterior interaction, dedicated indications and persistence. Restrict parachute study to control sequence. |

## 6 · Priorities and evidence

1. **Correct power dependencies first.** Give both displays their alternate feeds, put primary attitude and air data on a common source and validate essential-only startup. Check standby independence in the same matrix.
2. **Unify instrument validity.** Exercise source loss, retained values, alert inhibition, W&B edits and recovery across the cockpit. Start with the fuel totalizer, GEA and both GIAs.
3. **Correct the start timer and circuit effects.** Cover repeated crank intervals, calibration at low temperature, flap lighting and individual receiver power. Reconcile BAT 2 energy before testing sustained backup operation.
4. **Validate full sequences.** Replay normal and abnormal scenarios through shutdown and reload, including alert audio and crew actions. A successful individual test only qualifies the observed behavior.

### Reproduction record

- **Build.** Field Edition 1.18, X-Plane build 124507. The installed native plugin SHA-256 was `2077737E3DAD86E405CE394650E80F401C230FD8F3EE81C790ABA130272CF26A`. A disposable duplicate ran with physical joystick input, sound and preference saving disabled. No hardware profile or simulator aircraft changes were retained.
- **Live evidence.** Session SR20FE_118sys includes the simulator log, per-case JSON, controls, fault readbacks and 39 hash-verified captures from completed cases. The standard systems and electrical cards passed. The four diagnostic cases record observations rather than automatic fidelity verdicts. The airborne setup is a systems fixture, with heading and altitude hold. It provides no new performance validation.
- **Trace index.** Ground controls · Battery draw · Distribution faults · Airborne setup · Sources and alternators · Fuel and W&B · Cold repeat and dual GIA.
- **Excluded run.** The original `battery` capture lost the command connection at 70 seconds. The repeated cold test in `battery-check` kept the connection active, completed its fault and restoration checks and supplied the evidence here.
- **Offline.** Local diagnostics and logs include 96 passing tool tests and 224 existing plugin checks. Five starter and prime cases added 65 observation checks. Those checks reproduce the values including discrepancies. The host has no combustion, flight physics or cockpit rendering.
- **Restoration.** X-Plane exited normally. The harness verification confirmed preferences, scenery and source hashes. All 199 original aircraft files matched their pre-test hashes after restoration. The simulator also logged unrelated SAM and XJet startup messages. No flight-model retuning, audio, physical stick forces, 3-D geometry or new maneuver assessment was part of this pass.

This report evaluates a simulator build for personal familiarization. It supplies no aircraft operating guidance or training credit.
