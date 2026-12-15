# SR20 G6 Field Edition 1.19 · Independent audit and improvement map

> Source references in this record point at the C++ plugin of version 1.19, which the Rust crates `crates/sr20g6-core` and `plugins/sr20g6-field` replaced in 1.22. Those files are no longer in the tree.

**14 December 2026 · source in `tools/sr20g6`, the installed aircraft, and test sessions SR20FE_113 to 119d**

## Verdict

The build is carefully instrumented and its documents are honest about limits, but it is not yet a study sim. Today it is good for cockpit orientation, the four-cylinder engine page, weight-and-balance arithmetic and one cruise point. Three things stand between it and study use:

1. **The flight model is fitted to the same few points it is checked against.** Nothing outside those points has been tested, including what a maneuver depends on: idle-power glide, slips, stall behaviour and control response.
2. **Alerts live in a plugin window.** There is no CAS window and no chime, so a procedure that starts from a CAS message cannot be practised.
3. **Some failure models teach the wrong response**: oil loss, alternate air and braking.

## What was checked

- Three review passes over the source (flight model, engine plugin, avionics and systems). Findings marked *confirmed* were re-read in the code for this audit. *Review finding* means a reviewer cited the lines and they were not re-read. *Inferred* means it follows from the code but was not observed in the simulator.
- Offline checks run now: 96 Python tests pass. `build.ps1` rebuilds the plugin from the current tree and all 14 C++ test programs pass.
- The installed aircraft is exactly this source: all 117 source hashes in `field-build.json` match the working tree and all 199 installed files match the manifest.
- Numbers quoted in the 1.13 to 1.19 documents were spot-checked against raw session files (cruise in 119b, takeoffs and stalls in 113, glide in 118c). All match, and repeats are real re-runs.
- Not done: no new simulator runs. Nothing here was flown.

## What holds up

- Build, packaging and restore discipline. The conversion copies from the stock SR22, changes named fields only, and records hashes.
- Reference transcription. Alert thresholds and delays, W&B arms and envelope, speed-tape markings and placards match the POH text.
- The six-cylinder display from 1.16 is fixed: the PFD start-up and reversion strip now shows four cylinders.
- Dataref ownership. Overrides are released on pause, replay, disable and aircraft change, and restores check that the value is still the plugin's own.
- Codex's two self-audits ([1.16](study-audit-1.16.md), [1.18](systems-audit-1.18.md)) are accurate as far as they go. This audit does not repeat their lists.

## Readiness by study use

| Study use | Today | What blocks it |
| --- | --- | --- |
| Cockpit orientation, switch locations, engine page, W&B page | Usable | Totalizer starts at 28 gal with 36 gal in the tanks |
| Normal checklist, cold start to shutdown | Not yet | No complete flight has been run on any version. Step 27 of Before Takeoff is "CAS Messages CHECK" and there is no CAS |
| Engine management | Partly | Cruise power setting and lean-to-target-flow work. Starts, oil pressure rise, mag checks and the ASSIST peak are cues only |
| Abnormal and emergency procedures | Not yet | No CAS or aural alerts, simplified buses, no breaker panel, wrong oil-loss and alternate-air behaviour |
| Performance numbers | One cruise point, short-field takeoff, one landing | All fitted. No check at any other weight, altitude or power |
| Handling and maneuvers (stalls, slips, power-off 180, chandelle) | Not yet | No evidence at all. Controls were changed and never tested past ±10% |
| Perspective+ IFR | Basic modes only | Legacy X1000: no ESP or underspeed protection, reduced audio panel, no Perspective+ page tree |
| CAPS | Control sequence only | As Codex states |

## Findings

Size: **S** is hours, **M** a day or two, **L** several days.

### Flight model

1. **Calibrated, not validated (confirmed).** About 18 constants were fitted against about 13 test conditions, and nearly every condition was also a fit target. Examples in [`airframe.py`](../../tools/sr20g6/airframe.py#L60): body drag 0.103, lean fuel map 0.954, idle ratio 1.34, rolling coefficient 0.074, flap lift 1.167, blade stops 6.5° and 23.1°. The POH tables for other weights, flap settings, altitudes and banked stalls are already in `poh/*.csv` and unused. **M**
2. **The cruise check is the drag fit point (confirmed).** Body drag was set from one sweep at 6,000 ft and 2,600 lb ([`airframe.py:61`](../../tools/sr20g6/airframe.py#L61)). Every cruise card from 1.13 to 1.19 re-flies that point, so the 0.4 kt agreement shows the fit is stable, not that cruise is right elsewhere. **S** to test other cells.
3. **Idle-power glide was never measured (confirmed).** Only the fuel-cutoff case exists in the evidence (8.86:1 in 118c). A power-off 180 is flown at idle with the engine running, where the plugin's windmilling adjustment does not apply (`native/field.cpp:286`). **S** to measure, clean and with flaps.
4. **The engine-out glide is two artifacts fitted together (review finding).** After cutoff the plugin lets go of the propeller and X-Plane's own governor holds the dead engine at 2,000 rpm. The 0.38 loss coefficient was then picked to give about 9:1, measured over 10 seconds before the descent had settled. **M**
5. **Probable chain of compensating fits (inferred).** Takeoff roll is 8% short on every build even after rolling resistance was tripled. Body drag was doubled to hit cruise, which hurt the glide, which was then recovered with the windmilling coefficient. That pattern fits too much propeller thrust (donor blade twist, shifted stops) hidden by drag. Re-fit in this order: propeller, drag, rolling resistance, brakes. **L**
6. **Brakes are roughly twice too strong (confirmed in Codex's own data).** The landing matches the POH only at 13% pedal. At 26% the roll is 37% short. A student using real pedals will stop far shorter than the book. **M**
7. **Rolling resistance is three times the donor value** and the last step was chosen because the scripted pilot bounced at the higher one ([`airframe.py:133`](../../tools/sr20g6/airframe.py#L133)). Expect distorted taxi power and coast-down. **M**
8. **Stall cards cannot show stall behaviour (review finding).** They are wings-level, idle, 1 kt/s, with the pilot holding wings level and runs rejected past 3° of bank. Wing drop, aileron authority at the stall and power-on or turning stalls were never observed. **M**
9. **Control throws changed and were never tested at full deflection (confirmed).** Aileron travel went from 30/10 to 12.5/12.5, rudder from 15° to 20°, elevator down from 20° to 15°, following the type certificate. Only ±10% pulses at one condition were flown. Roll rate, adverse yaw and slip capability are unknown. **M**
10. **SR22 values left in place (review finding).** Flap drag and pitching moment, gear strut preload and damping sized for 3,600 lb, donor blade twist, trim and flap times. Flap pitch change and go-around trim change are untested. **M**
11. **With the plugin off or blocked, the aircraft changes character (confirmed in code, never flown).** Single-lever governor, rich fuel flow, glide, stall-warning schedule and airspeed calibration all come from the plugin. **S** to fly one regression with it disabled.

### Engine and plugin

12. **Oil-pump failure removes 96% of power on the next frame (confirmed).** Supply goes to zero (`native/condition.hpp:58`), starvation to one (`native/condition.hpp:93`) and the derate is applied with no time element (`native/condition.hpp:119`, `native/field.cpp:174`). The real lesson is minutes of running engine and a decision to land. **M**
13. **Alternate air costs nothing (review finding).** Selecting it restores the full throttle opening, and the only blockage is a menu toggle. No induction icing. **M**
14. **Time acceleration is ignored (confirmed in code, effect inferred).** The step uses wall-clock frame time only (`native/field.cpp:400`). At 2x or 4x the governor, engine hours, oil use and timers run slow against the flight model. **S**
15. **One foreign override switches everything off silently (confirmed).** If anything else holds the throttle or propeller override, the plugin releases the governor, airspeed calibration, condition model, fuel map and electrical loads together (`native/field.cpp:401`). The only sign is a diagnostic dataref. **S**: degrade per subsystem and show a notice.
16. **Conflict latches last the whole session (review finding).** After a livery change or aircraft reload the stall-warning schedule, fuel map or derate can stay off until the plugin is re-enabled. **S**: re-arm on aircraft load.
17. **Starts are cues only (review finding, and Codex says so).** X-Plane decides whether the engine fires. A flooded or under-primed start still starts. Oil pressure is instantaneous, so the "25 psi at 0.22 s" reading is an artifact. **M to L**
18. **Mag check cannot show a fault (review finding).** Drops are symmetric, there is no per-magneto failure, and switching L to R directly records nothing. **S to M**
19. **ASSIST peak detection has no settling time (review finding).** Any 5°F dip marks a peak, and the test sweep leans faster than EGT responds. That probably explains all four peaks landing in one sample. **S**
20. **Unpause glitch (confirmed).** Pause releases every override (`native/field.cpp:390`). The airspeed tape jumps 2 to 3 kt while paused and one frame runs at native power on resume. **S**

### Alerts, electrical and avionics

21. **No CAS window, no aural alerts (confirmed).** The POH lists 37 warning, caution and advisory entries in Sections 3 and 3A. Fuel alerts appear as text on the ENGINE page. Eight more appear only under Plugins → SR20 G6 → Alerts. Bus, alternator and battery alerts are gauge colours. Missing entirely: OIL PRESS and OIL TEMP cautions, AVIONICS OFF, PFD and MFD FAN FAIL, TAKEOFF FLAPS, FLAPS CLIMB, SPIN SPIN SPIN. The existing threshold logic is correct, so this is a display and sound job. **L**, and the biggest single lift.
22. **OIL PRESS never shows with the engine stopped (confirmed).** The alert is fed NaN unless the engine is running above 500 rpm (`native/study.hpp:200`), and `NaN < 25` is false (`native/alerts.hpp:39`). An in-flight engine failure shows no oil warning. The test always feeds 20 psi. **S**
23. **All plugin alerts go dark on an engine-data failure (confirmed).** `online` requires a healthy GEA (`native/study.hpp:193`) and the whole set is zeroed otherwise (`native/alerts.hpp:24`), including pitot heat, flap overspeed and park brake, which do not depend on it. **S**
24. **Three rails stand in for the real bus tree (confirmed).** The breaker-panel buses (MAIN 1 to 3, NON-ESS, ESS 1 and 2, AVIONICS) do not exist, so load shedding and most breaker checklists cannot be practised. The 16 "breakers" are component failures in a plugin window. There is no 3-D breaker panel. **L**. The owner's separate SR20 systems study model already has the full topology and CAS rules and could be ported.
25. **ALT 1 regulates at 28.0 V against the POH's 27.7 V**, and bus voltage above 32 V cannot occur, so the high-voltage warnings are unreachable. **M**
26. **The MD302 is the donor's standby gauges repainted (review finding).** No menu, alignment or battery, and the baro is set only from the plugin window. **M**
27. **Legacy X1000 is the ceiling for avionics study.** No ESP or underspeed protection, no yaw damper, reduced audio panel, no Perspective+ AUX pages. FLC holds X-Plane's own airspeed, 1 to 3 kt off the calibrated tape. The stock six-cylinder strip can still return in replay or under a native overlay. The W&B page uses a hard-coded empty weight and is reached through ENGINE rather than AUX.
28. **Document errors.** `eis.md` describes the display power feeds wrongly (the code is right) and says X-Plane handles PFD alerts and audio, which it does not for these messages. `condition.md` says leaning affects deposits, but only lever position is used. **S**

### Tests and evidence

29. Every simulator check drove datarefs and commands in a hidden session with joystick and sound off. Mouse reach of the 3-D controls, audio and VR were never checked.
30. The ±10% distance tolerance lets a consistent 8% takeoff error pass. Stalls and glide have no numeric acceptance at all.
31. Weak tests: the engine block of `contract.py` and most of `electrics_test.cpp` pin whatever the code produced. Missing: governor stability, fuel flow across altitude, time acceleration, aircraft reload, foreign overrides.

### Project hygiene

32. **Nothing is committed.** About 17,000 lines sit untracked on a drive with 0.3 GB free. The default build output path is on that drive.
33. **Public or private.** `tools/sr20g6` holds about 900 data points transcribed from the Cirrus POH, tail numbers used as data sources, and some 80 references to local session paths and a third-party POH copy. The repository rule keeps session paths out of tracked files, and the standing split puts aircraft-specific data and logic in `xplane-private`.
34. Rebuilds are pinned to one SR22 file hash ([`package.py:13`](../../tools/sr20g6/package.py#L13)), so an X-Plane update that touches the SR22 blocks the build. The installer refuses to upgrade in place. The manifest does not record the revision of the shared `xplane-g1000` crate the plugin links.

## Improvement map

**0 · Protect the work (hours).** Decide where it lives, strip session paths if public, commit. Free space on V:.

**1 · Stop teaching wrong lessons (two or three days).** Items 12, 13, 22, 23, 14, 15, 16, 20, 28, plus brake authority (6) and a fuel prompt that reconciles totalizer and tanks. All are small and none needs new reference data.

**2 · Normal flows you can trust.** Build the CAS window with chimes (21). Then fly one cold-start-to-shutdown checklist through the real cockpit manipulators and record action, system state, cue and timing for each line. Fix what it exposes: start behaviour (17), mag check (18), standby baro knob (26). Exit test: the POH Section 4 checklist runs with no unexplained difference.

**3 · Re-fit and validate the flight model.** Re-fit propeller, then drag, rolling resistance and brakes (5). Then run hold-out cards from the POH tables already transcribed: 2,600 lb takeoff, landing at 0% and 50% flaps, climb at 2,600 lb and with flaps, other cruise cells, banked stalls. Add idle glide by flap setting, slips, power-on and turning stalls, full-throw control response, flap and go-around trim change, and one flight with the plugin disabled. Exit test: hold-out points pass without touching the fit.

**4 · Systems depth for abnormal procedures.** Port the bus tree and breakers (24), fix alternator regulation (25), give the MD302 its own behaviour, then tank-by-tank fuel starvation and sustained governor faults.

**5 · Avionics scope.** Either accept the X1000 for basic IFR and keep Perspective+ study out of scope, or build Perspective+ pages on `crates/xplane-g1000`. The second is a project of its own.

Steps 2 and 3 are independent and can run in parallel. Which goes first depends on whether procedures or maneuvers matter more.

## Open questions

1. Which study use comes first: procedures and systems, maneuvers and performance, or IFR avionics?
2. Public repository or `xplane-private` for `tools/sr20g6`?
3. Is real SR20 G6 data available (Perspective+ data-log files from a flight)? That would give hold-out points the POH cannot: idle descents, trim speeds, roll response.

## Addendum · flight model work on a 1.20 candidate

**14 December 2026.** Step 3 was started first. The detail and every figure are in [the validation matrix](../../tools/sr20g6/matrix.md).

* **Validation set.** 31 handbook points replace the three that 1.19 was tuned and checked on: 17 cruise rows and 14 climb rows across altitude, weight, flap setting and temperature. Ten are fit points. Twenty-one are held out.
* **What 1.19 measured.** Speed and climb were mostly inside tolerance, but four of sixteen cruise cards were outside 1.5 points of power, by up to 5.4. The airframe had been tuned around an engine that made too much power when leaned.
* **What changed.** An engine deck computes handbook power and fuel flow from manifold pressure, RPM, altitude, temperature and mixture, and trims X-Plane's engine to it. Flap drag went from 0.048 to 0.0585. On a warm day the plugin restores full-throttle manifold pressure to the handbook's figure. Body drag, wing and propeller are unchanged.
* **Result.** All 31 cards pass. Held-out cruise speed is within 2.0 kt (RMS 0.7) and held-out climb within 48 fpm (RMS 29). Cruise power is within 0.7 points.
* **New finding.** The condition model's power derate (finding group "Engine and plugin") did nothing in 1.19. It wrote a value X-Plane reads only at load. It works in the candidate.
* **Still open from step 3.** Takeoff is 8% short, as before, and no propeller setting moved it. Rolling resistance and brake authority are untouched. Idle glide by flap setting, slips, banked stalls and control response have no reference flights yet.

1.20 was installed over 1.19 on 14 December 2026.

## Addendum · electrical system in a 1.21 candidate

**14 December 2026.** Step 4 followed. The detail is in [the electrical guide](../../tools/sr20g6/electrics.md).

* **What changed.** The plugin now solves the 28 VDC system as a network: both alternators and batteries, the MCU distribution buses and isolation diodes, 47 panel breakers on ten buses and 16 MCU fuses, from POH section 7 and AMM chapter 24. Breakers trip on overload, the overvoltage protection opens an alternator's breaker above 32 V, and a breaker that removes power fails the matching X-Plane unit. A breaker window stands in for the missing 3-D panel. This replaces the 16 component-failure buttons of finding group "Alerts, electrical and avionics".
* **Sources and their limits.** The first build used an older public AMM. The model was then corrected against the SR20 G6 AMM, 12137-002: a 60 A ALT 2 fuse, landing lights on their own 15 A breaker with no MCU fuse, a 32 V overvoltage trip, three breaker ratings, an 11 Ah BAT 1 and an ALT 1 caution that also needs Main Bus 1 below 27 V. Neither handbook gives a load table, battery curves or alternator output against RPM. The AMM gives one total, no more than 10 A from BAT 1 with the avionics on, and the standing loads are now sized to it. The rest are estimates and are listed as such.
* **Result.** The offline tests pass, including 60,000 random network steps. In the simulator the corrected build passed two engine cards, a start card and two cold cards against handbook bands: 27.66 and 28.64 V on the alternators, essential one diode drop below, 8.7 A from BAT 1 in the AMM meter test, and the alternator-loss, overvoltage and no-field cases. Three earlier cold cards in that session did not pass because of faults in the card script, which left the landing lights on.
* **Found by flying it.** Three defects that the offline tests had missed: a solver that could fail to settle during engine spin-up, the plugin switching off on a slightly negative propeller RPM, and one rejected frame resetting the whole electrical state. All three are fixed and tested.
* **Still open from step 4.** No CAS window, so the alerts are in the plugin window only. Alternator output against RPM, most load currents and battery endurance are estimates. BAT 2 lasts about 80 minutes in the model against the POH's 30. Fifteen breakers have no X-Plane equipment behind them. The standby instrument still has no behaviour of its own beyond its battery timer. Full discharge, fuse blowing and in-flight use have not been flown.

The 1.21 candidate is a trial copy beside the installed 1.20 aircraft.

## Addendum · Rust plugin in a 1.22 candidate

**14 December 2026.** The plugin was rewritten in Rust and moved into the workspace layout. No behaviour change was intended, so the check was agreement with the C++ build rather than with the handbook.

* **What changed.** The models are in [`crates/sr20g6-core`](../../crates/sr20g6-core), which has no simulator dependency. The X-Plane plugin is in [`plugins/sr20g6-field`](../../plugins/sr20g6-field) and reaches the simulator through one trait, so its logic runs in tests against a fake simulator. The C++ sources, their test programs and the old static library are out of the tree. `build.ps1`, `install.ps1`, `package.py` and the contract test now read the Rust sources. The display, weight-and-balance entry, engine-check and lifecycle cards gained `--acf`, so they can run on a trial copy.
* **Offline.** 43 model tests and 74 plugin tests pass, with 116 tool tests. The headless contract test makes 270 checks on the built plugin. Run against the C++ 1.21 build and the Rust build, all 270 pass on both and all 269 measured values are identical.
* **In the simulator, session `SR20FE_R1`.** The cold and engine electrical cards were each flown twice. They agree with the C++ 1.21 runs to 0.03 V and 0.1 A, apart from the battery charging current after ground power, which varies by about 1 A between runs of either build. The start card agrees within run-to-run differences, with the magneto-check speeds within 4 RPM. Six matrix cards are within 0.11 kt and 0.4 fpm of the 1.20 results, and the takeoff roll and total distance are within 1 ft. Two of the six were flown again and passed. The display card was flown on both builds in that session: the same 42 recorded states in the same order, and captures that differ in under 0.4 % of pixels, all of it live digits and scenery. The systems and breaker windows match the C++ session's captures as closely. The menu card captured the lean-assist, declutter, fuel and weight-and-balance pages, and the lifecycle card switched the model off and on through its dataref.
* **Not covered.** The weight-and-balance entry card stopped on both builds at the same point: about ten seconds after it resumes the paused aircraft, the brake request falls below the card's 0.98 limit. The keypad entries before that point gave the same loads on both builds, and the card's undo and confirm steps were not reached. Landing, glide, stall, CAPS, parked and systems cards were not flown on the Rust build, and nobody has flown it by hand.
* **Known differences.** A number that ends exactly on a rounding tie may print one digit differently in the log window and on the display pages. Writing the value a tuning dataref already holds no longer runs its handler again. Out-of-range indices in three internal tables are ignored rather than read.

The 1.22 candidate is a trial copy beside the installed 1.20 aircraft.

## Addendum · shared window and display crates in the 1.22 candidate

**14 December 2026.** The Rust port had kept the C++ drawing code line for line, so the windows and most display pages bypassed the repository's own GUI and G1000 crates. Both now use them. The models, commands and datarefs are unchanged.

* **Windows.** The engine-log, systems and breaker windows are egui views in the new [`crates/sr20g6-ui`](../../crates/sr20g6-ui), drawn through the shared `xplane-egui` renderer. The plugin describes each window as data every frame and applies the actions that come back, checking its guards again as it does. The hand-written text pane and hit-testing are out of the tree. In use, a control now acts when the button is released over it, the wheel only scrolls, unavailable controls are dimmed, and the windows follow the interface scale and can be enlarged.
* **Display pages.** Each page is composed into a list of shapes, text and softkeys and painted with the `xplane-g1000` painter, font, temperature column, scale and pointer into one cached page per display. Static artwork is drawn once and reused until the page changes. The hand-written canvas is out of the tree. `xplane-g1000` gained four additions that other aircraft can use: polygons and polylines on the painter, rotated text and a softkey bar. Its bar gauge and column stack are still unused here because their geometry differs from these pages. The softkey command table stays in the plugin, with a test that holds it to the shared display's names.
* **Offline.** 43 model tests, 6 window-view tests and 77 plugin tests pass, with 119 tool tests, and the contract test's 270 checks pass on the built plugin. The shared G1000 crate's 16 tests pass and the workspace compiles. A `preview` feature draws every window and page to a picture without a simulator and checks texels of three pages.
* **In the simulator, session `SR20FE_U1`.** The cold and engine electrical cards pass and agree with the earlier Rust session to 0.02 V; currents agree to 0.1 A apart from one 1.4 A step on a single sample, which also moves between two runs of the same build. The display card's captures differ from the earlier Rust session in under 0.5 % of pixels, all live digits and scenery, except the one that includes the new log window. The menu card's lean-assist, declutter, fuel and weight-and-balance captures differ in under 0.13 %. The weight-and-balance entry card ran to the end this time and passed, with its three captures within 0.18 %; nothing in it was changed, so its earlier stop looks intermittent. A new windows card pictured all six systems tabs, the engine log and the breaker panel. One climb and one cruise card are within 0.1 fpm and 0.001 kt of the earlier session, and the lifecycle card passed.
* **Sessions `SR20FE_U2` and `SR20FE_U3`.** Two things changed after the first session. A window can no longer be made narrower than its layout, and the engine log opens tall enough to need no scrolling. Drawing helpers added to `xplane-plugin` for the line-for-line port were removed again, since nothing uses them now. The final build was then flown: the cold electrical card passed, the windows card pictured every window within 0.6 % of the previous build's pixels, the cruise card repeated to 0.001 kt, the lifecycle card passed, and the climb card passed at 10.7 fpm under the handbook after its first attempt was rejected for starting outside its altitude window.
* **Not covered.** No card clicks inside a window. Pointer, right-click, wheel, resizing, popped-out and VR windows were not exercised in the simulator; the view tests cover the click logic, and the pointer uses the same window geometry as the drawing. Frame cost was not measured. The compact strip now refreshes about 30 times a second instead of every frame. Only the session's interface scale was seen. The display, menu and weight-and-balance cards were flown on the first build of this change and not repeated on the final one. Nobody has flown this build by hand.

**Installed 14 December 2026.** At the owner's request this build replaced the installed 1.20 aircraft. The installer rebuilt it from this source and produced the same plugin file as the last trial copy flown. The engine condition file and the aircraft's GTN settings file were carried over from the 1.20 folder, which is kept as a backup outside the simulator. A check session on the installed aircraft, `SR20FE_I122`, loaded it as 1.22, passed the cold electrical card and pictured the display pages and every window. Its engine-page captures are within 0.02 % of the trial build's; the captures that include the stock attitude display or the outside view differ more, with the aircraft sitting at a slightly different pitch and another plugin's notice on screen.

## Addendum · percent power on both displays, 1.23 candidate

**14 December 2026.** The owner asked whether the percent power shown on the PFD and the MFD is calibrated. The MFD was. The PFD was not, and 1.23 corrects it.

* **How it is produced.** The engine strip, the engine page dial and the reversion strip show X-Plane's shaft power over 215 hp. The engine deck trims the simulator's power limit until that shaft power equals the handbook's figure for the manifold pressure, RPM, altitude, temperature and mixture.
* **MFD.** The deck's plane matches all 144 cells of the handbook cruise tables within 0.8 points at ISA and 1.6 at ISA ±30 °C. Flown shaft power was within 0.7 points of the handbook on 17 cruise cards on 1.20, five on 1.22 and three on 1.23. A new `power_card.py` pictures both displays after a matrix card; the strip and the dial showed the rounded shaft power on every flight pictured.
* **PFD, the defect.** The field at the top left of the normal PFD was X-Plane's own figure: shaft power over its power limit, which is the value the deck trims. With the simulator running it read 87 against the MFD's 86, 71 against 65, 64 against 69 and 83 against 78 (session `SR20FE_P1`). Paused or at idle the two agreed, because the plugin restores the limit then, so every earlier capture had hidden it.
* **The correction.** The plugin now draws its own reading over that field. On the 1.23 build, session `SR20FE_P3`, four flights passed and the PFD, the strip and the dial showed 65, 69, 78 and 43 together. Session `SR20FE_P2` flew the same drawing code before the version number changed: 86, 69 and 78 on both displays, with the 1.22 build in that session still at 83 against 78. The display card shows the reversion PFD unchanged. Offline, 43 model, 6 window and 78 plugin tests pass with 123 tool tests, and the contract test's 270 checks pass on the built plugin.
* **What percent power is not.** Full rich it reads 2 to 3 points under the handbook's figure for the same manifold pressure and RPM, by design of the deck. Below 2,400 RPM or 14 inHg the deck does nothing and the reading is X-Plane's own engine, with no reference to compare against. Sea-level full throttle is an extrapolation of the cruise tables to roughly 95 to 97% and was not flown as a power check. The reading is true shaft power, where the handbook describes an estimate from five sensed values, so a degraded engine shows its loss.
* **Not covered.** Each condition was pictured once per build. The field goes back to X-Plane's figure when the plugin's engine indications are switched off. One cruise card failed its air start twice in `SR20FE_P2` and then passed three times on the same build and once on 1.22: the log shows the autopilot engaged before the simulator's first frame after the unpause, a weakness of the card that was left as it is.

## Addendum · engine gauges redrawn and shared, 1.23 candidate

**14 December 2026.** The owner found the CHT and EGT bars too thin and asked for the engine indications to be checked against pictures of the real unit, shared with the other aircraft, and tested on both displays.

* **Finding.** The bars were wrong. The strip had been drawn to the stock X1000's proportions. Its cylinder bars were 5 texels wide where the strip figures in Garmin's Cirrus pilot's guides have 14. The percent power arc, fuel tapes, fuel flow scale and oil bars had 3-texel bands where the figures have 6 to 8. On the engine page the bars were 12 texels against about 20.
* **Correction.** The strip and the engine page's temperature graphs now follow the SR20 figures as measured: bar widths and spacing, scale ends and graduations, band thickness, pointer shapes, the fuel tapes' red empty line and five-gallon marks, hairline dividers and text baselines. Bands and bars use the figures' softer greens, and the box behind the hottest cylinder's number uses their pale cyan. The fuel captions read `GAL`. The font is still X-Plane's, so characters are narrower than Garmin's.
* **Shared gauges.** `xplane-g1000` gained an arc gauge, a vertical tape, a bar style, a cylinder-bar group and a scale rail, and its dial takes a band width. The SR20 strip, engine page and electrical tapes are drawn with them. The DA40 page's oil bars and temperature graphs moved onto the same types. The C182 strip keeps its pixel-matched builder, which already used the shared pointer, dial ray and column stack.
* **Other aircraft unchanged.** A new test dumps 8 DA40 and 18 C182 frames. All 26 are byte-identical before and after the change. The private C182 and DA40 crates still compile against the changed crate. Neither aircraft was rebuilt, installed or flown.
* **Offline.** 43 model, 6 window and 79 plugin tests pass, with 22 shared-crate tests and 123 tool tests. The contract test's 270 checks pass on the built plugin. Clippy is clean on the shared crate and the SR20 crates.
* **In the simulator, session `SR20FE_EIS1`.** One cruise card passed 0.6 kt under the handbook, the same as before the change. The strip was pictured on the MFD in cruise and at idle, in manual backup on the MFD and the PFD, on each surviving display after a display failure and with the engine sensors failed. The engine page was pictured in cruise, at idle and with the sensors failed. Every capture shows the new gauges with pointers and bars that agree with their digits. The session quit cleanly and the harness verified the installation.
* **Not covered.** Each state was pictured once. The lean-assist, declutter, exceedance, fuel and weight-and-balance pages were checked in offline renders only. Frame cost was not measured. The Perspective+ figures print gauge frames in gray; white hairlines were kept, as on the earlier Perspective. The DA40 and C182 pages were not restyled or compared with pictures of their own units in this round.

**Installed 14 December 2026.** At the owner's request 1.23 replaced the installed 1.22 aircraft. The installer rebuilt it from this source and produced the same plugin file as the trial copy flown in `SR20FE_EIS1`. The engine condition file and the aircraft's GTN settings file were carried over from the 1.22 folder, which is kept as a backup outside the simulator. A check session on the installed aircraft, `SR20FE_I123`, loaded it as 1.23, passed the cold electrical card and pictured the display pages, both reversionary displays and every window. The session quit cleanly and the harness verified the installation.

## Addendum · alerts, failures, handling and cockpit, 1.24

**15 December 2026.** The owner asked for the improvements on this map except the avionics (27) and anything that needs hand flying. All flying was done by scripted cards in hidden sessions (`SR20FE_SQ1` to `SR20FE_SQ7`) on trial copies.

| Finding | State in 1.24 |
| --- | --- |
| 3 idle glide | Measured. Idle was worse than a dead engine; corrected |
| 4 engine-out glide | Re-flown steady: 8.91:1 at 100 KIAS against about 9:1. The 0.38 ratio is still a fit |
| 5 compensating fits, 7 rolling resistance | Corrected: less propeller thrust at takeoff speeds, rolling coefficient 0.074 to 0.03 |
| 6 brakes | Corrected for maximum braking. The schedule is a fit, not a brake model |
| 8 stalls, 9 control throws | Flown: 13 stall cards, rolls and sideslips |
| 10 donor values | Flap and go-around trim change measured, no reference. Flap travel time, roll and yaw trim times and gear values are still the donor's |
| 12 oil pump, 13 alternate air, 14 time acceleration, 15 and 16 foreign writers, 19 lean assist, 20 unpause | Corrected |
| 17 starts, 18 magnetos | Modelled, within the limits below |
| 21 CAS, 22 OIL PRESS, 23 engine-data loss | Built |
| 24 buses and breakers, 25 ALT 1 voltage | The buses and the 27.7 V setting came in 1.21. 1.24 gives every breaker a consequence where X-Plane has one, and adds the 3-D panel |
| 26 MD302 | Own power, battery, start-up and failure. Its setting knob is still not clickable |
| 30 acceptance limits, 31 weak tests | Takeoff and landing now 5% roll and 7% total. 112 scripted scenarios run on the built plugin without a simulator |
| 1 and 2 hold-out points, 11 plugin off | Cards in 1.20 covered the first two. No flight was made with the plugin off |

**Alerts.** The PFD has a [crew alerting window](../../tools/sr20g6/cas.md): 29 messages, flashing until acknowledged on softkey 12, with a chime, and an Alerts window. Both were redrawn against the figures in the Garmin guides. 40 scenarios check the limits, delays, order and losses offline. A simulator drill (`SR20FE_AL1`) passed and pictured both windows on the normal PFD and the message window on the reversionary one. Opening any of the simulator's own PFD windows used to remove the messages and the percent power field; both now stay.

**Failures** ([condition](../../tools/sr20g6/condition.md)). A failed oil pump now takes seconds to lose pressure and minutes to damage the engine. Alternate air costs power. An engine short of fuel or flooded does not catch. One dead magneto or plug shows on its side of the check. A tank surges before it runs dry. Damage rates and flooding limits are estimates.

* Flooding: a cold engine given 12 s of prime fired weakly, did not catch and stood still about two seconds after the starter was released. The handbook's clearing crank cleared it in about two seconds. It then started with the mixture brought in on the first firing, and in a second run five seconds into the crank. At cutoff the simulator's engine fires without speeding up, so the tachometer gives no cue for the mixture.
* Time acceleration: engine hours and oil use per simulated second were equal at 1x and at 3.2x.
* One tank run dry: the engine stopped after 303 s and ran again 8 s after changing tanks with the boost pump on.
* Oil pump failed in cruise, on an engine an earlier card had worn to three quarters of its power: 44% power before, 41% after seven minutes. With full power then asked for, it could not hold altitude after 10.7 minutes and seized at 15.0, and the propeller stopped within a second.

**Takeoff and landing** ([takeoff](../../tools/sr20g6/takeoff.md), [landing](../../tools/sr20g6/landing.md)). Errors against the handbook, roll and total:

| Card | 1.23 | 1.24 |
| --- | --- | --- |
| Takeoff 3,150 lb, ISA | −8.4%, −7.0% | −2.7% to +0.9%, −0.4% |
| Takeoff 3,150 lb, 0, 20, 40 °C | not flown | +2.0%, −2.9%, −1.2%; total +1.0%, −0.9%, −2.8% |
| Takeoff 2,600 lb, ISA and 30 °C | not flown | −3.5% and −3.0%; total **+8.1%** and +5.7% |
| Landing, maximum braking, ISA | −55.9%, −20.5% | +1.0% to +4.7%, −1.8% to +2.7% |

The light ISA takeoff is over the 7% limit and its card also recorded a wheel touching again after lift-off. Several heavier cards recorded the same from the scripted pilot's slow rotation.

**Glide.** At idle the aircraft glided worse than with the engine dead, 8.22 against 8.91 to 1. The idle ratio now follows engine size, an estimate. Idle at 100 KIAS gives 9.00, at 89 KIAS 9.59 and at 84 KIAS with 50% flaps 8.99. At 78 KIAS with full flaps it gives 8.21. No handbook idle glide exists to compare with.

**Handling** ([stalls](../../tools/sr20g6/stalls.md), [controls](../../tools/sr20g6/controls.md)). Power-off stalls break within 1 KCAS of the handbook clean and at 50% flaps and 2.4 KCAS fast at full flaps. The warning leads by 5.5 to 8.7 kt. One clean card dropped a wing 22° with the controls fixed and its repeat 3°. Rolls take 3.6 to 3.7 s against certification limits of 4 and 5 s. Full rudder holds about 10.5° of sideslip at 5° of bank without reversal. Lowering 50% flaps with the stick fixed pitches up 9.6° and reaches 1.74 g within two seconds. That is a large change, there is nothing to compare it with, and it was not tuned.

**Engine at idle and starting.** The simulator's automatic start ran into the new start rules and took 49 s. It is now exempt and catches in 2 s. Warm idle is 705 RPM with all lights on and 750 with them off, which the electrical load accounts for. The handbook range is 700 to 750. Three faults turned up only in flight. A flooded engine kept turning after the starter was released, a seized one went on windmilling at 2,800 RPM, and X-Plane's own wear-out ended an engine without oil in under five minutes whatever the model said. All three are corrected.

**Cockpit.** All 47 breakers are clickable on the console and each was pulled and reset in the simulator. Every control the handbook checklists use has a working click target except the standby altimeter knob. A checklist card runs cold and dark to shutdown: it passed on the last build.

**Frame cost.** Measured parked with the engine page open: 1.29 ms a frame with the plugin on, against 1.36 ms for 1.23 in the same session. With only the engine strip on the MFD it is 0.35 ms.

**Offline.** 108 model, 113 plugin and 6 window tests pass, with 151 tool tests, the 112 scripted scenarios and the contract test on the built plugin. Clippy is clean.

**Not covered.** Nobody has heard the chime: the sessions run without sound. Mouse reach, VR and how any of it feels by hand were not checked. Takeoff at pressure altitude was not flown, because the simulator ignored the pressure setting. The frame cost was measured before the last engine fixes.

**Installed 15 December 2026.** At the owner's request 1.24 replaced the installed 1.23 aircraft. The installer rebuilt it from this source and produced the same plugin file as the trial copy flown in `SR20FE_AL1`. The engine condition file and the aircraft's GTN settings file were carried over from the 1.23 folder, which is kept as a backup outside the aircraft folder. A check session on the installed aircraft, `SR20FE_I124`, loaded it as 1.24, passed the cold electrical card and the alerts drill, ran the idle card and pictured the display pages, both reversionary displays and every window. During X-Plane's own startup something cleared the throttle and propeller overrides once, in two launches of two. The plugin logged it as another writer, stood the governor down and took the overrides back. Later flight loads did not repeat it. What clears them was not found.

## Addendum · one press on the alert softkey, 1.25

**15 December 2026.** In 1.24 a press on a flashing WARNING, CAUTION or ADVISORY only acknowledged, a second press opened the Alerts window and a third showed the simulator's own messages. The owner expected the first press to open the window and the second to close it. The Perspective+ guide's description of cautions and advisories agrees with that; its overview and the older guides describe 1.24's way, and for warnings it mentions only the acknowledgement. In 1.25 one press acknowledges the flashing level and opens the window, for warnings too. If another level still flashes the next press acknowledges that and the window stays. Otherwise the next press closes it.

The simulator's own messages, such as airspace ahead, are no longer a step of the key while an aircraft message is listed. They show on the same key when none is. No dataref gives them, so they cannot join the aircraft's list.

The alerts drill passed on a trial copy (`SR20FE_AL2`), which also swapped the window with NRST and back. 109 model, 114 plugin and 6 window tests pass, with 151 tool tests, the 112 scripted scenarios and the contract test. 1.25 changes nothing else.

## Addendum · flap lift, 1.26

**15 December 2026.** The owner questioned the 1.74 g pull on lowering 50% flaps, which 1.24 had recorded without an explanation. It was a fault of this model. An early build had raised the flap lift by 18% to reach the handbook's full-flap stall speed. X-Plane puts most of a flap's lift into the first 20° of travel, so at 50% the flaps gave about half as much lift again as this wing can. A calculation from the planform, now in [`flap_lift.py`](../../tools/sr20g6/flap_lift.py) with its own tests, gives the right amount.

| Lowering 50% flaps at 95 KIAS | 1.24 | 1.26 |
| --- | --- | --- |
| Stick still for 2 s | 1.74 g, nose up 9.6° | 1.35 g, nose up 2.9° |
| Stick to hold level | 0.46 of travel forward, not steady after 40 s | 0.20 forward, steady in 17 s |
| Height gained | 326 ft | 73 ft |

The stall speed needed another remedy, because X-Plane also makes a flapped wing stall at too low an angle. The aircraft file now gives part of that angle back, in the form of a slat without drag or moving parts. The real aircraft has none. The plugin keeps it in step with the flaps. [Airframe](../../tools/sr20g6/airframe.md#flap-lift) has the reasoning and the figures.

What it did to the rest:

* **Stalls** still break within 3 kt of the handbook at every flap setting, and no wings-level stall rolled more than 7.4°. The warning was refitted and leads by 6.1 to 8.0 kt.
* **Climbs** with flaps are 20 fpm below and 13 fpm above the tables. **Glides** with flaps changed by 0.2 or less in ratio.
* **Takeoffs** at full weight are within 1% of the handbook. The light ISA takeoff is still over the limit, +7.7% to 50 ft. **Landings** with full flaps are +4.5% to +4.8% on the roll, close to the 5% limit. A first flaps 50% landing with maximum braking rolled 8.3% short. The scripted pilot's stick and attitude had to be set again for the new wing; the aircraft was not adjusted to these cards.
* **Rolls** with flaps take about 0.3 s longer. The approach roll passes the 4 s limit with rudder used against the sideslip, and misses it by 0.1 s in one direction with the rudder free.

No Cirrus figure was found for the pitch change, so 1.35 g is what follows from the flap lift and not a match to the aircraft. The flap travel time, 4 s, is still the donor's and affects it.

Flown on a trial copy built from this source, sessions `SR20FE_FL2` and `FL3`. 109 model, 115 plugin and 6 window tests pass, with 154 tool tests, the 112 scripted scenarios and the contract test. The checklist drill passed on the build before the last stall setting. With the flap motor failed and the handle moved up, the stalling-angle correction stayed with the flaps.

**Outside evidence.** Public sources were checked after the change. A NACA tunnel test of a similar slotted flap, put through the same calculation, gives +0.35 to +0.36 at 50% and +0.56 to +0.62 at full flaps. 1.26 has +0.41 and +0.57, 1.24 had +0.60 and +0.83. Cirrus's operations manual lists ballooning with flaps as a common pilot error. Its recommended climb attitude fits the steady climb better than before and the first 50 ft less well. One flight test found almost no trim change with the first notch, which 1.26 does not reproduce. No source gives the pull in g. [Airframe](../../tools/sr20g6/airframe.md#outside-evidence) has the comparison.

**Installed.** 1.26 replaced 1.24 in the aircraft folder on 15 December 2026, with the aircraft file and plugin identical to the trial copy. Session `SR20FE_I126` then checked the installed copy. The electrical and crew-alert cards passed, the idle card ran to the end, and the trim card repeated the trial at 1.35 g and 2.9° nose up.

## Addendum · flaps by position, 1.27

**15 December 2026.** The owner asked for more research and realistic flaps. Public flight video of an SR20 G6, a 2020 flight test of an early SR20 and the FAA report behind it gave measurements that 1.26 did not have. They show that 1.26 had the first half of the flaps about right and the second half wrong. From 50% to full flaps it added only about half the lift, and with the stick still it raised the nose 10.8° where the real aircraft needs only a slight push.

One number per coefficient cannot fit both settings. The plugin now sets X-Plane's flap lift and flap pitching moment from the position of the flaps. [Airframe](../../tools/sr20g6/airframe.md#flap-lift) has the sources, the values and what stays uncertain.

| Check | Reference | 1.26 | 1.27 |
| --- | --- | --- | --- |
| Lower angle of attack for the same lift, 50% / full | 4.0° / 7.5° (G6 video) | 4.1° to 4.3° / 5.7° to 6.0° | 4.0° / 6.8° |
| Full flaps in one movement, stick still, highest nose-up change | 25° when the pilot took over (flight test) | 24.3° | 22.7° |
| 50% to full flaps, stick still, highest nose-up change | small (G6 video) | 10.8° | 0.0° |
| Full-flap stall, aft CG | 57 KCAS (handbook) | 59.1 to 59.3 | 57.7 to 58.0 |
| 50% stall, aft CG | 61 KCAS (handbook) | 61.8 | 61.8 to 62.4 |

What it did to the rest, on a trial copy built from this source (`SR20FE_FR3`, `FR4` and `FR6`):

* **Stalls** with flaps break 0.7 to 1.0 kt above the handbook with full flaps and 0.8 to 1.4 kt above at 50% (KCAS, wings level, aft CG). In a 30° bank they are within 2.4 KIAS. The warning leads by 6.1 to 7.1 kt with wings level and power off. None ended in a second stall.
* **Climbs** with flaps are 15 fpm below and 17 fpm above the tables. **Glides** with flaps changed by 0.1 or less in ratio.
* **Takeoff** at full weight is +0.6% on the roll and −2.5% to 50 ft. The light takeoff now meets both distances but crosses 50 ft 3.9 kt slow, over the card's 3 kt. **Landing** with full flaps is +2.1% on the roll. With 50% flaps the roll is still 8.5% short.

**Open: the go-around.** With take-off power, full flaps to none in one movement and the stick still, the aircraft called C in the FAA report rises 10° in 10 s. The simulator lowers the nose 12.6°. 1.26 lowered it 16.3°, so this fault is older. Flown separately on the installed copy, power alone raises the nose 10.2° and the flaps alone lower it 18.7°. The handbook's first step, full power and flaps to 50%, raises it 10.9° and climbs normally.

**Open: after the first six seconds.** In the flight test the pilot stepped in at 25° to stop the aircraft from pitching up further and stalling. In the simulator the nose tops out by itself at 22.7° and the wing does not stall. No data was found for what the real aircraft does after that point.

112 model, 118 plugin and 6 window tests pass, with 159 tool tests, the 112 scripted scenarios and the contract test.

**Installed.** 1.27 replaced 1.26 in the aircraft folder on 15 December 2026, with the aircraft file and plugin identical to the trial copy. Session `SR20FE_I127` then checked the installed copy. The electrical and crew-alert cards passed, the idle card ran to the end, and the trim card gave 1.47 g and 5.2° nose up for the first notch, against 1.45 g and 4.8° on the trial copy. The [handoff](handoff.md) lists what is open.
