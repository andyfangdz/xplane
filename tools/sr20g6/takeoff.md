# SR20 G6 takeoff calibration

This is a simulator test for the [Field Edition](README.md). It is unsuitable for planning or operating a real flight.

Use a [dedicated hidden session](../flight-test-harness/README.md#sr20-g6-field-edition). Run the test after the session publishes its readiness marker. Each invocation replaces the prior flight. Use a fresh output directory for each repeat.

```powershell
python tools/sr20g6/takeoff.py --port 8097 --out tmp/sr20g6/takeoff1 --version 113
python tools/sr20g6/tests/test_takeoff.py
```

## 1.24 runway fit

### Why the roll was short

The card flies the handbook short-field technique (POH 5-25 conditions and TC 21-01): 50% flaps, brakes held while full power and the placard mixture are set, rotation from 71 KIAS, lift-off near 75 and 81 KIAS at 50 ft (69 and 75 at 2,600 lb). On 1.23 physics (`SR20FE_GA1/to-base`) it lifted off at 75.6 and crossed at 80.0 KIAS, so the shortfall was not technique: roll 1,567 ft against 1,710 (−8.4%), total 2,387 against 2,566 (−7.0%).

A force balance on that trace (thrust minus mass times acceleration, binned by ground speed) left a residual of 0.069 to 0.074 times the weight all the way to rotation, which is the 0.074 rolling coefficient: the propeller produced 4,240 N static at 202 shaft hp, falling to 2,860 N at 36 m/s. With a paved 0.03 the roll shrank to 1,375 ft (−19.6%, `to-rc30`). The handbook distances therefore imply roughly a fifth less thrust at low speed than X-Plane's propeller gives. The fix (see [airframe](airframe.md#rolling-resistance-propeller-installation-loss-and-brakes-124)) is a 0.03 rolling coefficient plus a plugin propeller installation loss that is gone by the climb speeds.

### Fit

All on KCDW runway 22, 178 ft pressure altitude, 3,150 lb, ISA unless noted; diagnostic variants via `--set sr20g6/field/tune/prop_loss...`.

| Card | Rolling | Loss share, fade J | Lift-off KIAS | Roll ft (error) | Total ft (error) |
| --- | ---: | --- | ---: | ---: | ---: |
| GA1 to-base (1.23) | 0.074 | none | 75.6 | 1,567 (−8.4%) | 2,387 (−7.0%) |
| GA1 to-rc30 | 0.03 | none | 75.6 | 1,375 (−19.6%) | 2,181 (−15.0%) |
| GA1 b-to-l10 | 0.03 | 0.10, 0.42–0.55 | 75.5 | 1,562 (−8.7%) | 2,423 (−5.6%) |
| GA1 b-to-base | 0.03 | 0.14, 0.42–0.55 | 74.5 | 1,584 (−7.4%) | 2,533 (−1.3%) |
| GA1 b-to-l18 | 0.03 | 0.18, 0.42–0.55 | 74.2 | 1,663 (−2.8%) | 2,660 (+3.6%) |
| GA1 b-to-l20-f30 | 0.03 | 0.20, 0.30–0.46 | 75.6 | 1,641 (−4.0%) | 2,463 (−4.0%) |
| GA1 b-to-l18-f35 | 0.03 | 0.18, 0.35–0.48 | 75.2 | 1,646 (−3.8%) | 2,493 (−2.9%) |

A late fade (0.42–0.55) also slowed the climb to 50 ft; ending it by J = 0.48 keeps the air segment near the handbook's 856 ft. The chosen 0.21 with 0.35–0.48 was then flown without overrides on a124c (`c-to-base` −2.7% / −0.4%, `c-to-cold` at 0 °C +2.1% / +1.0%) and validated below.

The 2,600 lb card lifted off late (71.8 KIAS against 69) because the scripted pilot's nose lift lags at the forward pilot-only CG; from 1.24 its rotation cue is 61 KIAS, which only moves the pilot, not the aircraft.

### Acceptance

A take-off card passes when both speeds are within 3 kt of the handbook, the run is otherwise valid, the **ground roll is within 5%** and the **total to 50 ft within 7%** of the interpolated handbook value. `takeoff.py` scores this (`LIMITS`); anything flown with `--set`, `--rolling-co` or `--fine-stop` is diagnostic only. Altitude rows of the table are not flown: X-Plane 12.4 ignored both the flight request's altimeter setting and live writes of the regional sea-level pressure (`to-q880-base`, `to-q900-base` stayed at 178 ft pressure altitude), so density is varied with temperature only. `--qnh` is kept but the card refuses to run unless the pressure altitude actually moves.

### Validation (a124d, session SR20FE_SQ1)

Field pressure altitude 178 ft, no wind, flaps 50%, full power, POH technique. Handbook values are interpolated in temperature; the ISA row was in the fit, the others are hold-outs.

| Card | Weight, lb | OAT, °C | Lift-off / 50 ft, KIAS | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|---|---|
| air-to-isa | 3,150 | 15 | 74.5 / 80.0 | 1,667 (1,710), −2.6% | 2,557 (2,566), −0.4% | distances pass; card marked for wheel recontact |
| air-to-isa-r (repeat) | 3,150 | 15 | 74.5 / 80.0 | 1,665, −2.7% | 2,557, −0.4% | as above |
| air-to-20c | 3,150 | 20 | 74.5 / 80.0 | 1,727 (1,778), −2.9% | 2,638 (2,662), −0.9% | as above |
| air-to-40c | 3,150 | 40 | 75.4 / 79.5 | 2,019 (2,044), −1.2% | 2,949 (3,034), −2.8% | pass |
| air-to-2600-isa | 2,600 | 15 | 73.1 / 78.5 | 1,471 (1,038), +41.6% | 2,115 (1,589), +33.1% | invalid: no rotation |
| air-to-2600-30c | 2,600 | 30 | 73.1 / 78.0 | 1,420 (1,159), +22.5% | 2,094 (1,760), +19.0% | invalid: no rotation |
| air-to-2600-0c | 2,600 | 0 | — | — | — | setup failed: brakes crept at full power |

At 3,150 lb every roll is within the 5% and every total within the 7% acceptance; the spread of the roll error over 15 to 40 °C is 1.7 points (−1.2 to −2.9%), and the repeat agrees within 2 ft. The "wheel recontact" mark comes from the scripted pilot's slow rotation (the mains touch once more just after lift-off), not from the distances. The 2,600 lb cards do not measure the aircraft: the scripted pilot holds about 0.35 of back stick with neutral trim from 61 KIAS, and the nose does not rise until 73 KIAS at the forward pilot-only centre of gravity, 4 kt beyond the handbook lift-off speed. Fixing the scripted rotation is left out (pilot tuning); the 2,600 lb rows stay unvalidated. The 0 °C, 2,600 lb run-up crept at 0.55 static brake coefficient, so 1.24 holds at 0.75 (see [airframe](airframe.md)); its re-check follows.

Re-check on the merged 1.24 build (`r124b`, static hold 0.75): `r-air-e-to-0c`, 3,150 lb at 0 °C, held the run-up and rolled 1,561 ft (+2.0% against 1,530) with 2,336 ft total (+1.0%), a pass; `r-air-e-to-isa` repeated the ISA result exactly (−2.7%, −0.4%); `r-air-e-to-2600-0c` now held at full power (the 0.55 failure is gone) but still lifted off late with the old pilot (+22.5% roll), so it does not count.

**Acceleration measured without the rotation.** Because the scripted rotation decides where the wheels leave, the cards also report the ground distance at which the indicated airspeed reaches the handbook lift-off speed, against the handbook roll (`ft_at_book_liftoff_kias`, `accel_error_pct` in `takeoff.py`, not scored). On the merged build (`SR20FE_SQ1/SQ2`, `air-p-to-*`): 3,150 lb to 75 KIAS, 1,696 ft against 1,710 (−0.8%); 2,600 lb to 69 KIAS, 1,099 ft against 1,038 at ISA (+5.9%, repeat +5.8%), +6.5% at 0 °C and +4.5% at 30 °C. **Light-weight acceleration is about 4.5 to 6.5% long, at or just past the 5% limit.** The propeller loss is not retuned for it: the full-weight fit would move. The 3,150 lb repeat on the same build (`air-p-to-isa`) passed cleanly at +0.9% roll and −0.4% total.

The 2,600 lb rotation is a scripted-pilot limit (proportional only: 0.145 of back stick plus 0.045 per degree of pitch error, settling at 0.32 to 0.39 with the nose at −1° for 5 s at the forward pilot-only centre of gravity). The light-weight pilot uses 0.35 instead of 0.145 for the fixed share; the 3,150 lb pilot is unchanged. One retry was flown with it; no further pilot tuning. Results (`SR20FE_SQ3`): `air-q-to-2600-30c` lifted off at 67.2 KIAS, roll 1,124 ft against 1,159 (−3.0%) and total 1,862 against 1,760 (+5.7%), a pass, with 69 KIAS reached at 1,223 ft (+5.5%); `air-q-to-2600-isa` roll 1,002 ft against 1,038 (−3.5%) but total 1,717 against 1,589 (+8.1%, over the 7%) with a wheel recontact, 69 KIAS at 1,111 ft (+7.0%). The early, flat lift-off with the stronger pull shortens the roll and lengthens the air segment; the 2,600 lb rows stay at the limit, as the acceleration figures say.

## 1.26 flap lift

The corrected [flap lift](airframe.md#flap-lift) means the wing needs about 2° more nose-up for the same lift at 50% flaps, and the flaps no longer raise the nose by themselves. The scripted pilot had been set up for the old wing. It held the nose down until 80 KIAS and lifted off at 82 (`SR20FE_FL2/40-to-isa`), although the aircraft reached 75 KIAS within 1% of the handbook roll. Its back stick and climb attitude were raised once for each weight (`SPEEDS` in `takeoff.py`). The climb attitude there is only what the pilot aims at. From 10 to 50 ft the nose averaged 9.8° at full weight, against 7.7° in 1.24 and the [7.5° Cirrus recommends](airframe.md#outside-evidence). The aircraft was not changed for these results (`SR20FE_FL3`):

| Card | Weight, lb | OAT, °C | Lift-off / 50 ft, KIAS | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|---|---|
| 695-to-isa | 3,150 | 15 | 75.0 / 79.5 | 1,723 (1,710), +0.8% | 2,593 (2,566), +1.0% | pass |
| 80-to-isa-r (repeat) | 3,150 | 15 | 75.0 / 79.5 | 1,723, +0.7% | 2,590, +0.9% | pass |
| 696-to-30c | 3,150 | 30 | 75.1 / 79.2 | 1,908 (1,909), 0.0% | 2,825 (2,845), −0.7% | distances pass; card marked for wheel recontact |
| 697-to26-30c | 2,600 | 30 | 67.1 / 72.4 | 1,137 (1,159), −1.9% | 1,857 (1,760), +5.5% | pass |
| 694-to26-isa | 2,600 | 15 | 67.0 / 72.5 | 1,026 (1,038), −1.2% | 1,712 (1,589), **+7.7%** | over the 7% and wheel recontact |

The light ISA total was +8.1% in 1.24 and stays just over the limit. Light-weight acceleration is a little slower than before, 8.2% and 9.6% long to 69 KIAS against 5.5% and 7.0%. Less flap lift leaves more weight on the wheels during the roll, and the nose now comes up sooner.

## 1.27 flap lift

The slightly smaller lift at 50% flaps changes little. Same cards and pilot settings as 1.26:

| Card | Weight, lb | OAT, °C | Lift-off / 50 ft, KIAS | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|---|---|
| `SR20FE_FR3/30-to-isa` | 3,150 | 15 | 74.9 / 78.3 | 1,721 (1,710), +0.6% | 2,502 (2,566), −2.5% | pass |
| `SR20FE_FR3/32-to26-isa` | 2,600 | 15 | 66.5 / 71.1 | 998 (1,038), −3.9% | 1,649 (1,589), +3.8% | distances pass; card rejected for speed |
| `SR20FE_FR4/32-to26-isa` (repeat) | 2,600 | 15 | 66.5 / 71.1 | 998, −3.9% | 1,648, +3.7% | the same |

The light takeoff now meets both distances, but it crosses 50 ft at 71.1 KIAS, 3.9 kt under the handbook's 75. The card allows 3 kt. A shorter distance at a lower speed is not a better match, so this card still counts as a miss. The 30 °C takeoffs were not repeated.

## Version 113 results

Three fresh KCDW runway 22 starts in `SR20FE_113` used the installed 6.5° fine stop and 0.074 rolling coefficient with no temporary settings. At 177.8 ft pressure altitude and 14.65°C the interpolated POH targets were **1,710 ft ground roll** and **2,566 ft to 50 ft**. The measured runway slope was approximately −0.12%.

| Run | Liftoff KIAS | Roll (ft) | Roll error | KIAS at 50 ft | Total (ft) | Total error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| to1 | 75.67 | 1,569 | −8.24% | 80.16 | 2,383 | −7.16% |
| to2 | 75.69 | 1,570 | −8.17% | 80.16 | 2,383 | −7.16% |
| to3 | 75.61 | 1,566 | −8.46% | 80.15 | 2,382 | −7.19% |

All three runs met the speed and distance thresholds. Average ground roll was 8.29% short and average total distance was 7.17% short. Errors use unrounded measurements. This compares one loading, runway and atmosphere.

## Conditions

The request starts a running engine on KCDW runway 22 with dry pavement, standard pressure, calm air and nominal ISA temperature. The 3,150 lb configuration uses 400 lb in front, 230 lb in back, no baggage and 168 lb per tank. The simulated pilot sets takeoff trim, 50% flaps and the boost pump, then holds wheel brakes while applying full throttle. The pilot adjusts mixture against the [full-power ISA reference](poh/max_power.csv) and leaves it fixed during the roll. This is an approximation of the upper green arc. The script records any residual difference.

The driver disconnects the autopilot and acquires only a free joystick override. It uses rudder for direction and begins a gradual pitch input on reaching 71 KIAS. It commands no attitude, speed, position, forces or individual control surfaces. The steering and rotation gains approximate a test pilot. Their effects on the result need to be separated from aircraft performance. Every run finishes by pausing and restoring the initial pilot inputs, boost switch and brake controls, then verifying the override is released. Each trial uses a fresh flight for loading and weather.

## Measurement

The [Cirrus handbook](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=146) and [TC 21-01, pages 13–15](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=161) give an approximate 75 KIAS liftoff and 81 KIAS obstacle crossing. At sea level on a standard day the [table](poh/ground.csv) gives 1,685 ft on the ground and 2,530 ft total. The script uses the local pressure altitude and temperature recorded during setup. It interpolates the fixed temperatures plus each altitude's published ISA point, then interpolates between adjacent altitudes.

* Horizontal distance is the displacement along the initial runway heading from the stopped full-power position. The script also measures lateral displacement.
* Ground roll ends halfway between the final wheel-contact and first airborne samples. Recontact invalidates the result.
* The 50 ft event interpolates between readings of X-Plane's height above local terrain relative to the parked reading. Both event brackets are retained. Web API batches span multiple frames, so the crossing estimates have timing uncertainty.
* The measured slope derives from the elevation change over the ground roll. Comparisons use the level-runway reference and reject slopes exceeding 0.2% in magnitude.

The driver rejects speed errors over 3 kt at either event, more than 6 m track deviation or 5° bank, sampling gaps above 0.35 seconds, configuration or engine errors, weight errors above 1 kg and unsuitable weather. The engine checks require full throttle, 2,700 ±75 rpm, no significant wear penalty and flow within 1 US gal/h of the ISA target. Weather tolerances are 0.3 m/s wind and ±2°C from ISA. From 1.24 the ground roll must be within 5% and the total within 7% of the reference (10% before). These are engineering tolerances for the simulator.

Inspect `takeoff.json` for the setup, runup, full trajectory, signed percentage errors and restored inputs. A rejected run is diagnostic only. Review the shutdown log and recovery record and compare independent repeats before reporting performance. The offline tests use synthetic traces and do not measure aircraft behavior.

For development, `--fine-stop 7 --rolling-co .042` temporarily selects a 7° fine pitch limit and a 0.042 rolling resistance coefficient. The switches are independent. Without either flag, the script leaves both settings untouched. It verifies selected settings during the run, restores the original values on exit and records the readbacks. A trial using either override is ineligible for acceptance. Repeat on a build with the chosen defaults and omit both switches for validation.

## Pilot indication and rotation

Version 112 uses the pilot airspeed indication, calibrated from the [POH airspeed table](poh/airspeed.csv). The previous simulator airspeed signal lagged during acceleration, so its takeoff tests are separate development history. The first version 112 run lifted off at 74.52 KIAS and crossed at 78.10 KIAS with the nose pitched 10° up and airspeed decreasing. The ground roll and total distance of 1,437 and 2,162 ft were both outside the preset tolerance.

The second run reached 80.12 KIAS at 50 ft but wheel contact returned after one airborne sample, causing rejection. The contact signal changed pitch input from 0.29 to 0.16 and back to 0.28 in a quarter second. The revised pilot removes that dependency. Wheel contact still returned on `SR20FE_112/to3`, so its 1,533 ft roll and 2,354 ft total were also **rejected** and excluded from the version 113 results.

The revised pilot starts pulling at the handbook's 71 KIAS short-field cue. It builds back pressure over 0.65 seconds and increases its rotation reference by 1.3° per second. From 1.9 to 3.4 seconds after the cue, it blends smoothly into the climb reference independently of tire contact. The airborne reference is 5.15° with a speed correction of 0.48° per knot above or below 81 KIAS, limited to ±2°. These references feed the simulated stick input, with a rate limit of 0.54 normalized units per second. Actual pitch depends on aircraft response. Any return of wheel contact after liftoff still rejects the run.

Use `--rotate-kias 72.8` to check the effect of later rotation, or `--climb-pitch 6` to check a different airborne reference. A later cue falls within the normal takeoff range but departs from the short-field procedure. Either change makes the run diagnostic only. The 75 KIAS liftoff and 81 KIAS crossing references and the acceptance tolerances do not change.

## Initial diagnostics

The first version 110 trial stopped at the runway because the script required the brake valve to remain open. X-Plane closes the valve to trap pressure during a braked start. The corrected test verifies applied braking during runup, releases the valve before rolling, then restores valve position before brake pressure.

The repeat at 178 ft pressure altitude and 14.65°C recorded 1,550 ft ground roll and 2,190 ft to 50 ft against 1,710 and 2,566 ft. The aircraft left the ground at 75.09 KIAS and crossed at 79.89 KIAS. The trial was **rejected**. Static RPM was 2,393 and stayed below 2,625 through 73.1 KIAS. The measurements prompted investigation of the fine pitch stop.

## Stationary development probe

```powershell
python tools/sr20g6/static.py --port 8097 --out tmp/sr20g6/static1 --version 111
```

Use only with the instrumented build reporting `sr20g6/field/fine_stop_deg` and a disposable installation. The probe holds full throttle and full rich with brakes applied. It varies element 0 of the native `sim/aircraft/prop/acf_min_pitch` array through 10.36417°, 9°, 8°, 7°, 6° and 5°. The original array, pilot inputs and control ownership are restored on exit. Use `--stops` to select specific angles.

For each stop, the script verifies governor readback, allows three simulator seconds for settling and requires at least 12 samples over 1.5 seconds with an RPM range below 12. Inspect `static.json` for the actual blade angle, thrust, torque, shaft power, mass flow and stationary position checks. The probe aborts on movement, lost brakes or overspeed. Its data only inform tuning of the simulator propeller model.

One version 111 sweep at 178 ft pressure altitude and 14.65°C produced these means. The simulator's blade angle uses its own datum. It cannot be substituted for the manufacturer's blade-station measurement.

| Stop (°) | Actual pitch (°) | RPM | Thrust (N) | Torque (N·m) | Shaft hp | US gal/h |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10.364 | 10.36 | 2,394 | 4,070 | 565.9 | 190.3 | 19.45 |
| 9 | 9.00 | 2,497 | 4,188 | 553.2 | 194.0 | 19.86 |
| 8 | 8.00 | 2,583 | 4,261 | 542.1 | 196.7 | 20.15 |
| 7 | 7.00 | 2,679 | 4,318 | 529.3 | 199.1 | 20.43 |
| 6 | 6.80 | 2,700 | 4,328 | 526.4 | 199.6 | 20.48 |
| 5 | 6.80 | 2,700 | 4,328 | 526.4 | 199.6 | 20.48 |

At the last two stops, the governor settled near 6.80°. Reducing the limit increased static thrust, so the takeoff distances require a separate check. Brake application held throughout and the saved stop, pilot controls and joystick ownership matched their original values after the sweep.

## Ground-roll sensitivity

Two version 111 development runs used a 6.5° fine limit and different rolling resistance. The pilot used the same steering law and pitch ramp through rotation in both runs. On the second run the pilot reduced the pitch reference by 1.4° after the wheels left the ground to approach the 81 KIAS crossing more closely.

| Rolling coefficient | Liftoff KIAS | Ground roll, ft | KIAS at 50 ft | Total, ft |
| ---: | ---: | ---: | ---: | ---: |
| 0.042 | 74.97 | 1,563 | 79.96 | 2,202 |
| 0.060 | 74.87 | 1,645 | 80.77 | 2,360 |

At an equal groundspeed of 39.5 m/s the second aircraft had traveled 1,604 ft versus 1,514 ft. The 90 ft difference describes the model response to rolling resistance under these conditions. Only part of the total-distance change came from tire resistance because the pilot also changed the climb attitude. Both runs used temporary settings, so neither qualifies as a validation run.
