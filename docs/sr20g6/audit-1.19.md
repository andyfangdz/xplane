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

## Addendum · go-around, flap retraction and governor, 1.28 trial

**15 December 2026.** The default installation remains 1.27. The tested aircraft is a separate trial. The [flight cards](../../tools/sr20g6/controls.md) separate fixed pitch input, a scripted pilot following the two-stage sequence, a change of power with flaps held, and full-power cleanup from half flaps. They record actual path, pitch, control inputs, rates, height, propeller blade angle, RPM and pitching moments.

**Governor.** With the 1.27 airframe the revised governor reduced sampled peak RPM from 2,851 to 2,757 on a step and from 2,731 to 2,709 on a three-second lever advance. Neither change explained the nose drop. The [governor notes](../../tools/sr20g6/airframe.md#governor-response-in-128) distinguish the estimated dynamics from the POH setpoints and warning delays.

**Airframe.** A static flap-coefficient change almost erased the known pitch rise on extension and was dropped. The trial retains the 1.27 coefficients and adds an estimated power-dependent moment below half flaps. It has no direct pitch or trim control. [The comparison](../../tools/sr20g6/airframe.md#power-and-flap-retraction-in-128) records the competing effects on the last notch, simulated obstacle clearance and full extension. The reference aircraft in the FAA report is anonymous. Its free controls, airframe and loading are not established as equivalent to the simulated G6.

**Regression found during testing.** The first 1.10 m fit, r128e, failed to recover from the clean stall in 30 s on the original scripted inputs. The 1.28 trial r128f restricts the fitted moment to attached flow, fading it away at 8–10.5° aircraft angle of attack. The stall pilot and acceptance limits were unchanged.

**Earlier fit checks.** Before the high-angle change, full extension at 100 KIAS repeated the 1.27 pitch rise and peak g. All three trim phases settled. The [full-weight takeoff](../../tools/sr20g6/takeoff.md#128-governor-and-pitch-response) and clean climb passed. Idle stall breaks at half and full flaps were within 1.4 KCAS of the handbook and both recovered. These tests ran on r128e. At or above half flaps the new moment is zero in both builds.

**Final flight checks.** In `SR20FE_128b` all three [clean stall repeats](../../tools/sr20g6/stalls.md#128-clean-stall-recovery-and-flap-checks) passed at 68.4–68.5 KCAS with recovery in 7.3–7.5 s and no secondary stalls. On the go-around, r128f reached +10.6° pitch and +583 fpm at 10 s on the 3° fixed-stick go-around. It was still pitching up at the end. The 85 KIAS cleanup, by itself with the pitch input fixed, improved from 24.9° down to 7.7° down. The 81 KIAS case gave 2.7° down. Both were descending after 10 s. The two-stage pilot test ended climbing at 708 fpm, with 133 ft gained after the last flap command, but the dip during acceleration grew from 2.4 ft on 1.27 to 9.7 ft. [Handoff](handoff.md) covers the unresolved handling checks.

From matched, steady 95.76 KIAS entries, first-notch extension raised pitch 5.97° and 6.06° in two seconds on 1.27 and 1.28 respectively. This resolves the discrepancy in the less stable trim card, while real G6 first-notch calibration remains open.

**Offline.** 117 model tests passed, one ignored. The 119 plugin tests, 6 window tests, 165 tool tests, 112 scripted host scenarios and the simulator dataref contract passed. The contract checks additive load ownership, disable and high-angle release. The package manifest includes the UI crate.

### 1.28 longitudinal follow-up · hold the release

The [clean power and speed tests](../../tools/sr20g6/controls.md#longitudinal-audit-of-128) isolated the estimated propeller-wash pitching moment. The stick position versus speed trend reversed near 100 KIAS at all four tested loads, including with the sweep order reversed at mid load. Turning off the correction on the same plugin reproduced the 1.27 stick trend and kept the smaller governor overshoot. At 100 KIAS a short aft pulse followed by 18 s at the prior pitch input ended at 73.4 KIAS versus 100.2 with the correction off. Halving it flattened the trend but left a 21.9° nose drop in the isolated 85 KIAS half-flap cleanup. A slower acceleration target eliminated the dip in the flown go-around on both builds.

Session `SR20FE_L128a` recorded 22 cards, including 12 observations at default coefficients, 6 diagnostics with temporary settings and 4 rejected for unsettled inputs or speeds. The accepted windows showed no change of control ownership, trim or power linkage. One startup suspension and resumption of the governor preceded the first trial load. X-Plane exited cleanly, the harness verified restoration, and the saved engine condition and original installation files matched their preflight checks. All 172 offline tool tests passed. Only test code and documentation changed in this follow-up. The main installation remains 1.27 and `r128f` is unchanged.

## Addendum · longitudinal response, 1.29 trial

The main installation stays at 1.27. The new trial is `w129d`. Its plugin SHA-256 is `cc1e1c07b6e62340cb4f95d1aa35fc11135ad44af8fa1ac35c2f9d389e3b7aba`. The aircraft file, flap coefficients and 1.28 governor are unchanged. The [revised slipstream estimate](../../tools/sr20g6/airframe.md#slipstream-and-flap-interaction-in-129) bounds how much additional pitching moment each newton of net thrust can contribute. At high incidence the correction still fades to zero.

**Iterations.** Session `SR20FE_W128a` recorded 24 maneuver cards on three builds. Each passed the [clean screening tests](../../tools/sr20g6/controls.md#before-tuning-the-go-around). A changed approach trim so much that the fixed-input go-around lost 227 ft. B demanded a transient 17.7% pilot correction during the three-second power increase. C removed that surge but reduced the full-extension response to +17.1° at six seconds. D modified the pressure limit during actual second-notch travel. No version uses the pilot's target speed or test phase in the force model.

**Clean flight.** [Sweeps on D](../../tools/sr20g6/controls.md#129-clean-flight-regression) restored the expected sign at all four loads. From 95 to 105 KIAS the 3,150 lb mid preset now needs 4.77% more forward travel, compared with 5.01% more aft on 1.28. At 18 s after the forward and aft perturbations, speed was 103.3 and 102.1 KIAS respectively. At 2,600 lb the step still exceeded the values used to screen the heavier mid load. Partial-power level flight also needs more forward input than on 1.28. Keep the candidate separate until these changes and flapped handling have been checked further.

**Go-around.** D needed up to 2.3% of one-way pitch travel during the power increase, with peak RPM 2,703 on the staged cards. The faster acceleration target still produced a 9.8 ft dip starting about seven seconds after flap travel ended. At the slower target vertical speed stayed positive after that command. Both lost about 29 ft before the initial climb. In a separate fixed-input 85 KIAS retraction from half flaps, pitch fell 6.1° in ten seconds and the aircraft ended descending at 722 fpm. An abrupt power step from full flaps to clean peaked at 2,757 RPM. An independent G6 trace is still needed for governor overshoot, trim and pitch response.

**Flap extension and trim.** With input held, full extension raised pitch by 18.2° and 19.0° at six seconds. The first notch alone at 95 KIAS raised pitch by 5.2° at two seconds and 14.2° at seven. During a separate mid-load test starting with half flaps at 95.77 KIAS, the level pilot needed 40.3% forward pitch input at +0.16 trim before full extension. Measure the half-flap trim curve and the effect of the pressure limit at partial power next. Stick travel cannot establish grip force.

**Other checks.** The [reference data](../../tools/sr20g6/poh/README.md) are from 11934-005 Reissue A with TC 21-01. Climb at 3,150 lb was 21 fpm above the interpolated value. Cruise at 2,600 lb was 0.96 KTAS below it. Both passed. The [five idle stalls](../../tools/sr20g6/stalls.md#129-stall-regression) broke within 1.24 KCAS of the applicable row. All six stall runs recovered without a secondary stall. The 0.75 lever case has no matching POH speed reference. The reporting correction was verified by replay on the original traces.

**Test record.** Session `SR20FE_W128b` recorded 22 completed maneuvers and two performance checks on D. A further aft-load setup on 15 timed out before the step. From 17 onward the stability driver allowed 160 s for entry instead of 100. The repeat at 18b qualified under the original thresholds. No temporary model settings were used. Some slow setups (05, 06, 08, 09) triggered the warning before settling, with no measured wing separation. No warning occurred in the measured non-stall portions. The manual-flight traces retained control ownership, trim and active engine linkage. The autopilot was engaged on 13 and 14.

**Logs and restoration.** Both sessions exited cleanly. The governor suspended and resumed once on the initial 1.27 load in each session, before any trial aircraft loaded. The logs also recorded SAM and XJet startup messages and unavailable FMOD audio in the silent harness. Audio and physical controls were outside the tests. Restoration and protected-state verification passed in both sessions. The saved main engine condition, aircraft and plugin hashes, previous trial files and donor aircraft checks matched after exit.

**Offline.** 119 model tests passed with one ignored, plus 119 plugin tests, 6 window tests, 175 tool tests, 112 scripted host scenarios and the plugin contract. The [pitch check](../../tools/sr20g6/pitch_gate.py) rejects the archived 1.28 sweep and both pulses and passes D including the intermediate sweep. See the [handoff](handoff.md) for release concerns.

## Addendum · power, trim and flap response, 1.30 trial

The candidate is `t130c` with plugin SHA-256 `898ed4c5ac4415b69212ac94644f4e5a9421d715f98758a0709ea7185a5fb995`. The aircraft file and governor match 1.29. Main stays at 1.27. All reported pilot inputs are simulated axis travel. The hidden sessions used no joystick or sound.

**Revisions.** Trial A reduced the light-load response to power but fell short of the minimum pitch-input gradient on the reverse sweep. B retained more of the estimated propeller wash at moderate pressure. The two fixed-input 85 KIAS flap retractions then lost about 42 ft each. A diagnostic change to half-flap pitching moment reduced the loss to 7.4 ft. C compiled that coefficient into the [flap schedule](../../tools/sr20g6/airframe.md#half-flap-moment-and-retraction-in-130) and repeated the checks.

**Clean flight.** All four CG and weight combinations showed increasing forward input with speed. Mid-load reverse and intermediate sweeps also passed. At 2,600 lb the four-second pitch rise after adding power dropped from 8.88° to 7.12–7.30° and peak load from 1.23 to 1.187–1.188 g. [Both pairs of pulse releases](../../tools/sr20g6/controls.md#130-trial-c-handling) stayed within 95–105 KIAS. Speed was still increasing at 104.64 KIAS after 18 s on the light forward test. There is little margin for further tuning.

**Trim and flaps.** At 3,150 lb mid and nominal 95 KIAS, half flaps and +0.16 trim, level flight required 27.6% forward input on C versus 40.2% on the 1.29 repeat. The [centered trim](../../tools/sr20g6/controls.md#130-trial-c-trim) shifted from −0.485 to −0.268. At 85 KIAS, with pitch input fixed during retraction from half flaps, C lost 6.5 ft in ten seconds and ended descending at 528 fpm. At 81 KIAS the same maneuver ended climbing at 95 fpm. Full extension from clean raised pitch 17.10° in six seconds, less than either 1.29 run. No matched G6 trace establishes the correct response.

**Go-around.** All three staged runs on C lost 29.1 ft initially, reached 2,703 RPM and climbed throughout retraction. The original pilot lost another 11.2 ft starting 6.73 s after flap travel ended, up from 9.8 ft on 1.29. With the same 0.8 kt/s target and more feedback from airspeed rate in the scripted pilot, two runs stayed at or above +92 fpm after the clean command and finished at 96.3 KIAS. Both settings remain available. No control assistance was added to the aircraft.

**Performance.** Six climbs passed with mean absolute error 31 fpm. At 2,600 lb near 6,000 ft the half-flap error was −49 fpm and full-flap error +52 fpm. Cruise was 143.75 versus 144.08 KTAS. The [reference](../../tools/sr20g6/poh/README.md) is 11934-005 Reissue A with TC 21-01. Runway performance, physical control forces and governor calibration against an independent RPM trace remain open.

**Stalls and release decision.** All fourteen idle breaks across the [original and extended tests](../../tools/sr20g6/stalls.md#130-stall-regression) were within 1.81 KCAS of their table values. The warning was still active at first climb on all 17 runs. Seven longer tests confirmed two continuous seconds climbing with the warning clear and separation below 3% at 9.61–12.24 s. Separation returned during the pullout on b / 25 and c / 27. In three clean trials at 0.75 lever the hold roll excursions were 1.75°, 27.06° and 1.73°. Card c / 27 exceeded the 15° limit before the extended check began. Keep C separate pending investigation.

**Test record.** Session `SR20FE_T130a` had 26 completed maneuvers, four on an isolated copy of 1.29, seven on A and fifteen on B. Session `SR20FE_T130b` had 28 completed maneuvers, two diagnostics with temporary flap coefficients and three performance checks. Session `SR20FE_T130c` had 26 completed maneuvers and four performance checks. Completion records usable data even for a failed handling limit. The original C maneuver driver ran through card 22. Card 23 used the updated driver with the same stability routine. Cards 24 onward enabled continued recovery. The only subsequent change to that driver was the separation report, verified by replay.

**Logs and restoration.** A few setups in sessions a and b triggered a warning before settling, with no separation at the time. No measured non-stall maneuver showed a warning. Controls, trim and power linkage remained under the expected ownership in measured windows. The governor briefly suspended and resumed on initial load of 1.27 before loading a trial. Other startup messages involved SAM, XJet and unavailable audio in the silent harness. All three sessions exited cleanly with restoration and protected-state verification. The saved main engine condition, aircraft files, previous trials and donor checks matched after exit.

**Offline.** 120 model tests passed with one ignored, plus 119 plugin tests, 6 window tests, 180 tool tests, 112 host scenarios and the plugin contract. The [handoff](handoff.md) records the powered stall issue, missing G6 data and runway checks. The runway analysis reuses the archived 1.27 traces. There are no new runway measurements on C.

## Addendum · powered stall and wing separation, 1.31 trial

The candidate is `s131f`. The aircraft SHA-256 is `21ade225bb2ae9cbdccec2893ed9e5440238e7ad87168190d772716b2032c1f6` and the plugin SHA-256 is `9f179de62e6b43f938ecbdc90d324befdd9c94dc025491ccc7e86e7229f27c00`. The main aircraft stays at 1.27. No global airfoil changed.

**Diagnosis.** The old logger grouped the element list by array half. The actual paired panels alternate left and right. The [updated stall measurements](../../tools/sr20g6/stalls.md#131-powered-stall-investigation) reproduced the 1.30 failure on a separate copy. The right wing lost flow across four aileron elements ahead of the left. Roll reached 29.29° during the fixed-input hold. Total separated area and the original roll measurements remain valid. The old left/right breakdown does not.

**Change.** The [new wing](../../tools/sr20g6/airframe.md#stall-and-warning-calibration) removes the abrupt post-peak lift step, delays the aileron section peak while keeping its original maximum lift, and staggers separation on the inner wing through symmetric twist at constant area-weighted incidence. Only 14 incidence values and two airfoil references changed in the aircraft file relative to 1.30. The engine, governor, controls, warning logic and force plugin are unchanged. The plugin reports 1.31. The final coefficients are empirical. No active roll damping or intervention was added.

**Results on F.** [Nine nominal clean powered stalls](../../tools/sr20g6/stalls.md#powered-repeats-on-trial-f) across two sessions rolled 0.47–3.36° in the 1.5 s hold and stayed within 1.51° before the break. No separated aileron element was reported through any hold. Card A27 recorded renewed inboard separation on the original pullout. The revised scripted pilot starts easing off sooner when the break lags first separation. All six runs with that pilot passed the full check with no renewed separation and confirmed in 11.79–12.51 s. The pilot logic acts only after the hold and initial unload. Both techniques are available in the harness.

**Other flight checks.** All nine [idle stalls](../../tools/sr20g6/stalls.md#idle-regression-on-trial-f) passed with a maximum absolute error of 1.29 KCAS. At 3,150 lb clean climb was 754 fpm versus 731 expected. At 2,600 lb cruise was 143.60 KTAS versus 144.07. The previous handling, go-around, roll response and runway matrix needs repeating before any promotion. No pilot assessed the grip forces or sound.

**Test record.** Hidden, silent, joystick-disabled X-Plane 12.4.5-b1. Session `SR20FE_S131a` completed 32 stall maneuvers on seven aircraft configurations and two performance checks. Session `SR20FE_S131b` completed 12 stall maneuvers on a fresh F copy. Retained all departures, including failed limits. The [test guide](../../tools/sr20g6/stalls.md#131-powered-stall-investigation) separates prototype and final results. Measurements used no temporary tuning. The governor briefly relinquished control and resumed on startup in the original 1.27 aircraft. SAM and XJet startup messages were also present. Both sessions closed cleanly, restored protected installation state and matched all 26 saved checks including the original engine condition, donor, shared airfoils and earlier trials.

**Offline checks.** 120 core tests passed with one ignored, plus 119 plugin tests, 6 window tests, 189 tool tests, 112 host scenarios and the compiled plugin contract. The [powered stall checker](../../tools/sr20g6/stall_gate.py) fails the 1.30 outlier and reports the original pullout failure on F independently of successful roll checks.

## 1.31 handling and runway follow-up · 16 December 2026

The [94-run review](validation-1.31.md) used the unchanged trial F with the revised stall recovery pilot. All 54 coordinated stall runs passed across the tested configurations. Maximum roll change in the hold was 4.64° and maximum absolute bank in recovery was 7.86°. No renewed separation occurred. The forward CG limit, turning stalls and crossed controls remain outside this result.

The fixed-input 85 KIAS retraction ended descending at every tested load. Both standard staged go-arounds dipped about 11 ft during acceleration after retraction. Neither higher-damping run did. All four lost 29 ft initially. The clean pitch sweeps and pulses passed at both weights. Full-flap roll reversal reached 3.956 s against 4 s.

**Release decision.** Retain 1.31 as a separate trial. Three light takeoffs missed 50 ft speed. Both hot heavy takeoffs showed wheel recontact. All three half-flap landing rolls were about 9% short. Full-flap landings and the ISA heavy takeoff passed. The landing recorder now logs per-tire and aggregate force channels. The 190 tool tests passed. There were no aircraft, pilot or controller changes during this validation.

## Addendum · takeoff, flare and handling, 1.32 trial

The [runway investigation](runway-1.32.md) recorded 123 simulator runs on 1.31 and 1.32 including diagnostic settings and rejections. Trial 1.32 starts reducing propeller installation loss at J = 0.33. The original wing, brakes and loading remain as in 1.31. The takeoff and landing pilots default to the previous technique. Their revised settings and the airspeed-controlled retraction are optional test inputs.

With the same revised pilot, 1.31 passed 21 of 22 runway checks and 1.32 passed 21 of 24. The cold light takeoff cleared the distance limit on 1.32 but all three heavy ISA runs had wheel recontact. The six 71.5 KIAS timing diagnostics avoided it. The original 1.32 pilot passed only three of nine runway checks. Retain all results and the 71 KIAS cue. The revised flare improved half-flap roll without a change in brake effectiveness.

Six clean aft powered stalls, three climbs and one cruise point passed. The 1.32 staged go-around lost 29 ft initially with no subsequent dip under higher damping. The active pitch controller kept the last-notch retraction climbing, with no evidence yet for matching control forces. Offline checks passed for 245 Rust tests, 200 tool tests, 112 host scenarios and the compiled contract. One Rust test was ignored. Installed guides now identify source-only references by repository path.

**Keep 1.32 in the trials folder.** The primary installation remains 1.27. Resolve the repeated heavy takeoff contact and verify rotation timing on another runway before considering promotion.

## Addendum · strut loads and flap drag, 1.33 trial

The [1.33 report](validation-1.33.md) covers 165 completed simulator runs and one interrupted diagnostic. Trial S retains the 1.31 wing, 1.32 propeller loss and existing brake authority. The new flap drag scales, rolling resistance and passive gear settings are empirical. The revised pilot passed all 24 KCDW cases and five of six KMMU takeoffs. Heavy ISA KMMU S27 still put 165 N back on the right main after initial liftoff. With the original pilot at KCDW the score was 3/8, including wheel recontact on E05. Keep both profiles and the strict contact rejection.

The clean aft powered-stall regression passed three times. Six idle stalls with flaps confirmed recovery. All nine climb checks were high within tolerance. Cruise, shaft power and six simulated control responses passed. On the go-around, the secondary dip persisted with the original pitch gain. Fixed-stick last-notch retraction ended descending. Grip force and independent strut and trim measurements remain outstanding.

Offline checks passed for 247 Rust tests, 207 tool tests, 10 response tests, 113 host scenarios and the compiled contract. One Rust test was ignored. All simulator sessions verified state restoration, including the harness timeout on the first cold rotation diagnostic. That run was retained and repeated. **Hold general release.** The main installation remains on 1.27.

## Addendum · flap retraction and runway response, 1.34 trial

**Hold release.** The [1.34 report](validation-1.34.md) covers 131 simulator runs, including diagnostics and rejected flights. The final plugin changes half-flap moment, the propeller loss taper and brake friction versus speed. It retains the 1.33 aircraft file. The original pilot improved from 3/8 to 5/8, the revised pilot regressed from 29/30 to 26/30. Five more matched repeats produced two passes. Keep the first contact criterion even when the last departure closely matches a clean run. The new report exposes both events and identifies landing rolls where the touchdown sampling interval spans a limit.

The fixed-input retraction at 3,150 lb mid CG ended climbing at 102 fpm. The original staged go-around still dipped 19.6 ft after the clean command and the higher-gain script avoided that dip. Keeping the original gain with a slower acceleration target reduced the dip to 2.3 ft. Across the two compiled builds, all twelve stalls confirmed recovery, six performance checks passed and the final trial passed the simulated control check. No real control forces were measured.

Offline checks passed for 248 Rust tests, 210 tool tests, ten response tests, 113 host scenarios and the compiled contract. One Rust test was ignored. All four sessions exited cleanly and passed the restoration checks. The separate `r134a` package matched all 202 manifest entries. The main installation remains at 1.27.

## Addendum · wheel contact, braking and handling, 1.35 trial

**Hold release.** The [1.35 comparison](validation-1.35.md) improved from 31 to 36 passes on the same 38 runway cases. Of 54 measured flights in the last two sessions, all met the applicable distance and speed tolerances. All 15 landings passed both roll measurements without losing main contact. Four departures produced five brief returns. The recorded peaks were 0.45–19.82 N. Preserve every return, including those missed between network samples. The new recorder and combined pilot review retain the failures.

The original scripted go-around lost 20.1 ft during acceleration. Higher pitch damping and three cases using a smoother speed target avoided the second dip. The initial loss remained 25.7–29.9 ft. Heavy and light fixed-input 85 KIAS flap retractions ended climbing at 101 and 610 fpm. All three nominal power-on stalls recovered and the control-surface check passed. Clean climb was 22.1 fpm high and cruise 0.47 kt low. Both spot checks passed. No real flight or hardware validation was performed.

The offline suites passed 252 regular Rust tests, the separate long electrical test, 232 Python tests across both suites, 114 host scenarios and the contract. An [earlier host memory failure](validation-1.35.md#session-integrity) interrupted session B. The manual restoration and subsequent sessions passed protected-state checks. All 202 files in the installed `r135a` package checked against the manifest. Only two guides changed after the flights. Keep the 1.27 installation and the prior trials separate.

**Follow-up on the installed 1.35 aircraft.** The [first-liftoff fix](validation-1.35.md#timing-correction-after-the-initial-review) corrected three measured rolls across 108 saved cases. All nine failures were retained. The [new pilot comparison](validation-1.35.md#pilot-response-and-departure-follow-up) reduced the initial loss by 56.8% at 3,150 lb aft and avoided the later dip across all five early-pitch flights. The original pilot reproduced both losses. Three of four departure repeats passed. The light Newark return remains open. The simulator exited cleanly, all 54 saved-state checks passed and the unchanged aircraft matched all 202 manifest entries. Both Python suites now pass 238 tests combined.

## Addendum · departures and touchdown loads in 1.36 and 1.37

The [first 1.36 comparison](validation-1.36.md) and [Caldwell investigation](caldwell-1.36.md) led to 1.36K. K passed its departure checks but showed high impact loads in the recorded frames. The [1.37 comparison](touchdown-1.37.md) distinguishes complete frame histories from slower network measurements. G passed 54 normal flights and five separate screens without a return of a wheel after liftoff. The three hot full-flap frame peaks averaged 1.675 g on G and 2.189 g on K. Keep G as the runway reference. These results do not determine real gear forces.

## Addendum · study-model validation in 1.38

See the [study audit](audit-1.38.md) for the current decision, [validation record](validation-1.38.md) for the tests on the unchanged 1.37G reference and the candidate, and [recording comparison](recorded-1.38.md) for the independent engine evidence. The existing 1.27 installation remains separate. Retain every original miss or rejected setup when changing the scripted pilot.
