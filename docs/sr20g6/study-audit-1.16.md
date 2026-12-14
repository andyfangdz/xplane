# SR20 G6 Field Edition 1.16 • Study readiness

> Source references in this record point at the C++ plugin of version 1.16, which the Rust crates `crates/sr20g6-core` and `plugins/sr20g6-field` replaced in 1.22. Those files are no longer in the tree.

**12 December 2026 · X-Plane 12.4.5-b1, build 124507 · Windows x64**

**Ready for selected familiarization.** Use this build for cockpit orientation, the normal four-cylinder engine display, weight-and-balance exercises with known inputs, and comparisons at specific cruise settings. Full checklist rehearsal should wait. Two repeatable problems occur before taxi. The selector can cut fuel with a single rotation command, and the startup PFD shows six cylinder positions.

The test for each lesson was whether a pilot would see the expected cue, practice the correct action and get the expected result on a similarly equipped G6. This is an engineering review for personal simulator study. It makes no claim about loggable training, operational performance or a specific real aircraft.

| Intended exercise | Decision today | Boundary |
| --- | --- | --- |
| Find controls, scan the normal MFD and interpret W&B | **Use** | Verify the load and fuel independently. The diagram plots a plan. |
| Compare stabilized power and speed, rehearse a familiar route | **Use with limits** | Stay near tested points. Use a reference alongside the simulator for flows and mode changes. |
| Start, run up, shut down or rehearse an entire normal flight by checklist | **Hold** | The fuel control and startup display teach different cues. A complete sequence has yet to pass. |
| Judge runway margins, stall characteristics, landing technique or yoke forces | **Hold** | Distances depend on pilot inputs. CG coverage and independent handling measurements are incomplete. |
| Train Perspective+ IFR, electrical failures, engine abnormalities or CAPS | **Hold** | Key control paths, display transitions and failure effects diverge or lack evidence. |

## What changed the assessment

### Fuel OFF is missing a physical step

The [SR20 POH §7-40](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=266) describes a lift release. With the engine stopped, I sent the commands assigned to the 3-D knob. One step from LEFT changed the native tank selector from 1 to 0. One step from RIGHT changed it from 3 to 0. Both shut off the supply. The return to the original position was verified. This is a confirmed procedural mismatch even though tank selection itself works.

The cockpit uses `SR22_cockpit.obj:6582` and `plugins/xlua/scripts/SR22.systems/SR22.systems.lua:316–338,425–449,545–560`. The Lua selector rewrites X-Plane's tank choice during updates. Check direct bindings as well as the knob when adding the release.

### Startup and backup displays

The [G6 POH §7-72](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=298) and [Garmin system overview](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=31) put engine information on the PFD at startup and on the surviving display in backup. **The displays switch as expected, but the cylinder count changes from four to six.**

- With BAT 2 alone the PFD began booting, the essential bus read 24.0 V and the flap light was out, consistent with [POH §4-5](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=135). With both batteries on, the boost switch and flap lights worked and the flaps reached 0°, 16°, 32°, 16° and 0°.
- During a stationary prime the simulated fuel pressure approached 23 psi, and the PFD showed 1.3 GPH. The PFD also showed cylinder labels 1 through 6. No starter command was sent. The [start sequence](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=140) remains unverified.
- After acknowledging the MFD database page in a separate engine-running flight, the normal MFD showed four cylinders. Manual DISPLAY BACKUP put both displays in reversion and showed six cylinders on each. The backup state cleared when toggled back. The custom renderer (`native/eis.hpp:181`) yields to the native X1000 in this mode.
- I failed each display separately using X-Plane’s MFD and PFD screen failures. Each affected display went black. The surviving display entered backup automatically and showed six cylinders. After clearing the MFD fault, the PFD stayed in backup during the MFD reboot. Acknowledging the database page restored the normal display state. After clearing the PFD fault, the MFD returned to its four-cylinder view.
- With the engine data unit (GEA) failed, the engine and electrical instruments showed yellow crosses and both tank gauges showed red crosses. Used and remaining fuel still displayed 0.1 and 27.9 gallons. The engine page recovered after the fault cleared. Check the validity of retained totalizer values and alert behavior against the selected software version before teaching this failure.

### What the W&B graph is actually showing

The [1.16 diagram](../../tools/sr20g6/weight-balance.md#version-116) keeps each symbol at the correct station, including near-overlap. For the saved KLAX Direct-To case, the takeoff, current and landing stations were 142.65, 142.68 and 142.30 inches. The tiny separation between the first two is real. The airborne test had burned less fuel than the calculator's 9 lb taxi assumption, so the current point was slightly heavier than takeoff.

**The important gap is synchronization.** The same screenshot showed 2,550 lb while X-Plane carried 2,598 lb. The tanks began at 36 gallons and the independent totalizer at 28. Eight gallons at 6 lb/gal accounts for the 48 lb. The plotted current CG was 142.68 in versus roughly 142.91 in in the flight model. This is consistent with the different fuel inputs. The calculator uses pilot entries and does not load the aircraft. The simulator provides combined seating rows, so individual occupants are inferred.

For study, reconcile occupants, baggage, fuel and empty weight before interpreting the diagram. Preserve the independent totalizer. A simulator-only comparison outside the Garmin display could flag mismatches without changing the legacy layout. The project uses sample empty weight data and the 154.9 in fuel arm (`native/wb_model.hpp:10`), supported by the [POH loading moments](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=220). [Garmin §5.9](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=284) is the workflow reference. Route estimates have live Direct-To evidence and offline multi-leg tests. A diversion or approach change has yet to be verified in flight.

## Performance and handling

### Fresh runway measurements on 1.16

KCDW runway 22, nominal 3,150 lb, calm dry pavement, near ISA. Pressure altitude was 175–178 ft and outside air temperature was 14.65°C. The test scripts flew through pilot controls. Each result below is one run with the installed aircraft settings. The comparisons use [POH takeoff](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=161) and [landing tables](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=213) interpolated to the observed conditions.

| Flight | Ground roll vs book | Difference | Distance to or from 50 ft vs book | Difference |
| --- | ---: | ---: | ---: | ---: |
| Takeoff, 50% flaps | 1,570 / 1,710 ft | −8.2% | 2,383 / 2,566 ft | −7.1% |
| Landing, full flaps, 0.13 brake command | 826 / 857 ft | −3.7% | 2,585 / 2,644 ft | −2.2% |
| Landing, full flaps, 0.26 brake command | 538 / 857 ft | −37.3% | 2,307 / 2,644 ft | −12.8% |

The takeoff passed the project's ±10% distance tolerance while remaining 140 ft short on the ground. Liftoff was 75.68 KIAS. The bias agrees with the three earlier 1.13 trials.

**Doubling the brake command shortened the roll by 288 ft, about 35%.** Both flights crossed 50 ft at 78.09 KIAS on a −3.11° path and touched down within 0.05 kt of each other. Contact sampling accounted for about 11–12 ft of resolution. Minor slopes change the reference by about 6 ft. The second landing was a valid measurement outside the project tolerance. Neither flight had measurement rejections or restoration errors.

The [0.13 setting was selected during calibration](../../tools/sr20g6/landing.md#braking-technique). The handbook does not specify a matching simulator axis value. These runs expose sensitivity to technique. They cannot establish that the brakes are 37% too strong. Neither run tested maximum-effort braking. Avoid learning stopping margins from this model.

**Cruise is the best-supported result.** The saved 1.16 run averaged 144.50 KTAS against 144.06 over 15 observations at 6,001 ft, near ISA, at a nominal 2,600 lb, 2,500 rpm and 22.32 inHg. Shaft power was 66.39% against 66.08%. The [pilot set mixture using the target fuel flow](../../tools/sr20g6/trial.py#L373). The 0.44 kt difference is good evidence at that setting. It does not independently validate fuel burn, range or the whole power curve.

**Speed bugs have a weight limitation.** The [aircraft settings](../../tools/sr20g6/avionics.py#L11) give X-Plane one best-glide reference of 100 KIAS. The [POH §3-8](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=64) lists that value at 3,150 lb and 92 KIAS at 2,600 lb. This is a specific reason to withhold weight-dependent glide exercises pending testing.

**Older handling evidence is useful but limited.** The [1.13 trials](../../tools/sr20g6/validation.md) used the same airframe and airfoil hashes with a different plugin binary.

- Two gross-weight climbs returned 732 vs 736 and 415 vs 405 ft/min. Repeat on the current build before extending the claim beyond those conditions.
- Five idle, straight-ahead stall measurements came within 2.42 KCAS. The clean forward-CG case reached full aft input at 72.26 KIAS in a descent without a measured break. The forward condition required an [artificial loading fixture](../../tools/sr20g6/stalls.md). The aft case sits at the limit to display precision. Displayed IAS itself includes a [calibrated correction](../../tools/sr20g6/airspeed.md).
- Brief ±10% control inputs at one cruise condition demonstrate response and direction. The [Rhino profile](../../tools/sr20g6/forces.md) models trim following. No measured force, travel, friction or damping comparison exists. The previous scripted chandelle reached about 179° of heading change and 69–70 KIAS near rollout. That shows the simulator can execute the maneuver. It does not validate the felt cues, stall margin or optional stability protection.

## Remaining gaps by lesson

These findings come from installed files, source review and earlier tests. A missing interaction and an untested behavior have different implications.

| Lesson | Evidence and consequence | What would establish readiness |
| --- | --- | --- |
| Walkaround and cockpit flows | [Mesh checks](../../tools/sr20g6/geometry.md) support span, length and prop diameter. Doors work. The under-cowl engine, physical dipstick and fuel sampling interactions are absent. The parked gear measured 2.213 m wheelbase and 2.774 m track. | Compare pilot sight lines and control reach to the selected panel. Implement or explicitly exclude each inspection item in [POH §4](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=135). |
| Induction and static source failures | The [ALT AIR control](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=258) moves an animation with an empty Lua handler (lines 236, 266). No link to induction was found. The separate [alternate static source](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=293) influences simulated IAS (`native/instruments.hpp:77`) but lacks the cockpit selector. | Independently exercise both controls from the seat with appropriate simulated blockages. Verify the affected indications, engine response and restoration. |
| Power, leaning and maintenance | Oil, hours, wear and deposits (`native/condition.hpp:66`) persist. Even at zero modeled oil, wear alone costs at most 3% power with clean plugs. There is no path from that quantity to loss of oil pressure or governor performance. The full-power flow scale (`native/book.hpp:106`) uses five ISA points. All four EGT peaks occurred in one sample in the 1.14b lean sweep. | Test independent cold, warm, overprimed and failed starts, magneto checks, mixture sweeps and oil-pressure and governor faults. Compare changes over time, including hot and high cases. The checks support ASSIST button practice. Injector balance diagnosis remains unverified. |
| Electrical, fuel and alerts | The ACF has two batteries with a common 240 Wh setting. The [G6 electrical design](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=272) implies nominal 240 and 168 Wh. Breaker controls and the redundant display feeds are incomplete. Local MFD colors do not establish correct CAS timing or aural cues. | Trace which loads and displays survive each alternator, bus and battery fault. Measure discharge under known loads. Test fuel imbalance, low quantity, sender and flow faults separately with CAS and audio enabled. |
| Autopilot and IFR | Native X1000/GFC 700 controls support basic modes. The VNV lamp reads `fms_vnav` instead of geometric `vnav_status` (Lua 116, 778 and installed DataRefs.txt 4040–42). The button itself sends the native VNV command. AP DISC and TO/GA have bindable commands but no corresponding 3-D manipulators were found. | Compare [Garmin controls and annunciations](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=408) through a sequence of mode changes, approach, missed approach, disconnect, failed navigation source and reversion. Specify whether [optional ESP](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=510) is fitted. |
| CAPS | The cockpit sends one native parachute command (OBJ 7252). Pin, cover and handle sequence are missing. Donor parachute settings remain in the ACF. | Verify the staged cockpit interaction and measure deployment, attitude transition and steady descent against [POH §§7-93–95](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=319). Effective drag parameters cannot be equated directly to physical canopy area. |

## Shortest path to dependable study

1. **Make normal flows trustworthy first.** Pick one G6 equipment list and matching documentation. Guard both OFF paths, keep the four-cylinder display through start and backup, correct VNV indication and provide unmistakable fuel reconciliation. Retain the requested legacy visual style. Record a cold-to-shutdown checklist and a warm restart using the actual cockpit controls. For each item capture the pilot action, resulting system state, display cue and timing. Require zero unexplained differences on the agreed checklist before using the full sequence.
2. **Qualify handling separately.** Freeze one build. Use the same test technique across multiple weights, attainable forward and aft loads, temperatures, configurations and winds. Repeat the critical points at least three times. Keep some cases out of tuning. Add power-on and turning stalls, go-arounds, glide, sideslip, crosswind handling and measured pedal response. Compare control travel, breakout, trim and force gradients with independent measurements and a G6 pilot's assessment.
3. **Build out systems and Perspective+ one scenario at a time.** Start with loss of a display, an alternator and a navigation source. Verify trigger, indication, correct action, secondary effects and recovery on each. Then address fuel, lubrication, governor, induction, trim, coupled approaches and CAPS. Keep unverified lessons outside the claimed scope.

The first milestone calls for a focused set of cockpit changes and a complete normal-procedure test cycle. The second needs reference data beyond the POH. The third requires new system behavior and avionics work. A single completion percentage would hide those separate dependencies.

## Evidence and scope

Reference configuration from the [project's source index](../../tools/sr20g6/poh/README.md) and [Cirrus SR20 POH/AFM 11934-005](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf) Reissue A with TC 21-01, plus [Garmin Perspective+ 190-02183-03 Rev A](https://static.garmin.com/pumac/190-02183-03_a.pdf). This is a representative Lycoming G6. The 2,184 lb empty-weight example at FS 141.68 comes from N31DK. The inherited ACF callsign is N550CR. Neither identifies a verified tail-specific installation. The requested legacy X1000 styling is intentional and did not count against the assessment.

I verified the release against its manifest, then ran a disposable copy hidden with sound and joysticks disabled. The checks used simulator commands and datarefs. They establish the tested states and indications. Mouse access, physical force feedback and audible warnings need separate checks. No aircraft or profile changes were made. After a clean simulator exit the harness verified protected state and restored the preferences and scenery. The original aircraft returned to its installation path. All 194 managed aircraft files, 84 source files, 164 donor files and two library files matched their manifest hashes. The log recorded unrelated SAM and XJet messages and no Field Edition load errors.

**Local evidence** under `D:/X-Plane 12/Output/performance-tests/`

| Record | Contents |
| --- | --- |
| `FE116_StudyAudit/switches/parked.json`, `cold/results.json`, `prime/results.json` | Pump and flap transitions, tank-selector steps, battery and priming observations. The [parked test](../../tools/sr20g6/parked.py#L28) requires the engine to remain stopped. |
| `FE116_StudyAudit/takeoff/takeoff.json`, `landing13/landing.json`, `landing26/landing.json` | Unmodified 1.16 aircraft, automated pilot inputs, measured traces, scoring and cleanup. |
| `FE116_StudyAudit/idle/idle.json`, `warm2/results.json`, `warmFaults/results.json`, `warmRecover/results.json` | Engine-running setup and parked display checks. The idle diagnostic restored its inputs. The first warm check stopped at the database prompt. The first MFD failure check stopped while the display rebooted. The follow-up waited for the prompt, confirmed recovery and tested the other screen. |
| `SR20FE_116/normal/trial.json`, `air/evidence.json`, `air/zoom.png` | Archived 1.16 cruise, W&B and plotted Direct-To case. |
| `SR20FE_113`, `SR20FE_113f`, `SR20FE_114b/lean/lean.json`, `FE116_ChandelleB/captureD/trace.csv` | Earlier flights, forward-CG fixture, mixture sweep and the separate instrumented chandelle run. |

Release SHA-256 fingerprints

- Aircraft · `6c38ed3173d5bef8d79b5f01929609bda752a3655e4314b0627f80b75a245038`
- Plugin · `cef43a84c57c20a81a3217c458113b5f9a7e236cf506c3413bbb3e13dbdc60d5`
